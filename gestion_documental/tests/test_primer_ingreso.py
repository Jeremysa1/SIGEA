"""La contraseña entregada por la facultad solo permite completar el primer ingreso."""
from django.contrib.auth.models import AnonymousUser
from django.core import mail
from django.test import Client, TestCase, override_settings

from apps.auditoria.models import RegistroAuditoria
from apps.usuarios.models import Usuario
from apps.usuarios.services import UsuarioService
from core.utils.helpers import ReglaNegocioError
from tests.factories import crear_usuario

RUTA = '/login/primer-ingreso/'
INICIAL = 'Clave-Segura-123!'
NUEVA = 'Mi-Nueva-Clave-2026!'


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PrimerIngresoTest(TestCase):
    def setUp(self):
        self.usuario = crear_usuario(debe_cambiar_contrasena=True)
        self.client.force_login(self.usuario)

    def cambiar(self, clave=NUEVA, confirmacion=None, cliente=None):
        return (cliente or self.client).post(RUTA, {
            'nueva_contrasena': clave,
            'confirmar_contrasena': clave if confirmacion is None else confirmacion,
        })

    def test_login_y_enlaces_directos_exigen_cambio(self):
        for ruta in ('/login/', '/documentos/dashboard/', '/usuarios/perfil/',
                     '/admin/', '/login/recuperar/'):
            with self.subTest(ruta=ruta):
                self.assertRedirects(self.client.get(ruta), RUTA, fetch_redirect_response=False)
        self.assertContains(self.client.get(RUTA), 'Cambia tu contraseña inicial')

    def test_post_a_otra_vista_no_ejecuta_operacion(self):
        decana = crear_usuario('DECANA', debe_cambiar_contrasena=True)
        self.client.force_login(decana)
        resp = self.client.post('/usuarios/gestion/agregar/', {
            'nombre': 'Sin', 'apellido': 'Permiso', 'email': 'sin@test.co',
            'rol': 'DOCENTE_PLANTA', 'password': NUEVA,
        })
        self.assertRedirects(resp, RUTA, fetch_redirect_response=False)
        self.assertFalse(Usuario.objects.filter(email='sin@test.co').exists())

    def test_no_admite_inicial_debil_vacia_o_confirmacion_distinta(self):
        for clave, confirmacion in ((INICIAL, INICIAL), ('', ''), ('abc', 'abc'), (NUEVA, 'Otra')):
            with self.subTest(clave=clave):
                resp = self.cambiar(clave, confirmacion)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'role="alert"')
                self.usuario.refresh_from_db()
                self.assertTrue(self.usuario.debe_cambiar_contrasena)
                self.assertTrue(self.usuario.check_password(INICIAL))

    def test_cambio_habilita_panel_conserva_sesion_y_no_se_repite(self):
        self.assertRedirects(self.cambiar(), '/documentos/dashboard/', fetch_redirect_response=False)
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.debe_cambiar_contrasena)
        self.assertTrue(self.usuario.check_password(NUEVA))
        self.assertFalse(self.usuario.check_password(INICIAL))
        self.assertEqual(self.client.get('/documentos/dashboard/').status_code, 200)
        self.assertRedirects(self.client.get(RUTA), '/documentos/dashboard/', fetch_redirect_response=False)
        self.client.logout()
        self.assertRedirects(self.client.post('/login/', {'email': self.usuario.email, 'password': NUEVA}),
                             '/documentos/dashboard/', fetch_redirect_response=False)
        registro = RegistroAuditoria.objects.get(accion='ACTUALIZO_USUARIO', usuario=self.usuario)
        self.assertNotIn(INICIAL, registro.detalle)
        self.assertNotIn(NUEVA, registro.detalle)

    def test_invalida_otras_sesiones_y_autorizaciones_de_recuperacion(self):
        otra = Client()
        otra.force_login(self.usuario)
        Usuario.objects.filter(pk=self.usuario.pk).update(token_recuperacion='123456', token_intentos=2)
        self.cambiar()
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.token_recuperacion)
        self.assertIsNone(self.usuario.token_expiracion)
        self.assertEqual(self.usuario.token_intentos, 0)
        otra.get('/documentos/dashboard/')
        self.assertNotIn('_auth_user_id', otra.session)

    def test_puede_cerrar_sesion_sin_cambiar(self):
        self.client.post('/login/logout/')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.debe_cambiar_contrasena)

    def test_no_admite_cambio_sin_sesion_ni_sin_csrf(self):
        anonimo = Client()
        self.assertEqual(self.cambiar(cliente=anonimo).status_code, 302)
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.usuario)
        protegido.get(RUTA)
        self.assertEqual(self.cambiar(cliente=protegido).status_code, 403)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(INICIAL))

    def test_servicio_rechaza_cuenta_inactiva_o_cambio_ya_completado(self):
        for cambios in ({'is_active': False}, {'esta_habilitado': False},
                        {'debe_cambiar_contrasena': False}):
            with self.subTest(cambios=cambios):
                Usuario.objects.filter(pk=self.usuario.pk).update(
                    is_active=True, esta_habilitado=True, debe_cambiar_contrasena=True)
                Usuario.objects.filter(pk=self.usuario.pk).update(**cambios)
                with self.assertRaises(ReglaNegocioError):
                    UsuarioService.cambiar_contrasena_inicial(self.usuario, NUEVA)
        with self.assertRaises(ReglaNegocioError):
            UsuarioService.cambiar_contrasena_inicial(AnonymousUser(), NUEVA)

    def test_recuperacion_antes_del_ingreso_define_clave_personal(self):
        self.client.logout()
        self.client.post('/login/recuperar/', {'email': self.usuario.email})
        self.usuario.refresh_from_db()
        self.assertEqual(len(mail.outbox), 1)
        self.client.post('/login/recuperar/token/', {'token': self.usuario.token_recuperacion})
        datos = {'nueva_contrasena': INICIAL, 'confirmar_contrasena': INICIAL}
        self.assertContains(self.client.post('/login/recuperar/nueva-contrasena/', datos),
                            'distinta de la inicial')
        datos = {'nueva_contrasena': NUEVA, 'confirmar_contrasena': NUEVA}
        self.client.post('/login/recuperar/nueva-contrasena/', datos)
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.debe_cambiar_contrasena)
        self.assertTrue(self.usuario.check_password(NUEVA))
