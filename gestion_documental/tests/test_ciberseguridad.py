"""Regresiones adversarias de seguridad. Se ejecutan en la suite automática de Django.

No ejecutar con manage.py shell: Django TestCase debe crear su base temporal.
Cubren controles de seguridad y los hallazgos CS-01 y CS-02 de la auditoría.
"""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings
from django.utils import timezone

from apps.documentos.models import Documento
from apps.notificaciones.models import Notificacion
from apps.permisos.models import PermisoDocumento, SolicitudAcceso
from apps.permisos.services import PermisoService
from apps.usuarios.models import Usuario
from apps.usuarios.services import UsuarioService
from apps.versiones.models import Version
from core.utils.helpers import validar_archivo_subido
from tests.factories import MediaTestCase, archivo, cerrar_archivo, crear_documento, crear_programa, crear_usuario


@override_settings(DEBUG=False, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   SECURE_SSL_REDIRECT=False)
class AuditoriaCiberseguridadTest(MediaTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.programa = crear_programa()
        cls.otro_programa = crear_programa()
        cls.autor = crear_usuario(programa=cls.programa)
        cls.intruso = crear_usuario(programa=cls.otro_programa)
        cls.decana = crear_usuario('DECANA')
        cls.coordinadora = crear_usuario('COORDINADOR')
        cls.documento = crear_documento(cls.autor, programa=cls.programa,
                                        titulo='EVIDENCIA_PRIVADA_PROGRAMA_31', es_sensible=True)
        cls.version = Version.objects.create(documento=cls.documento, autor=cls.autor,
                                             archivo=archivo(), numero_version=1)

    def preparar_recuperacion(self, cliente, email):
        return cliente.post('/login/recuperar/', {'email': email})

    def test_01_acceso_anonimo_a_documentos_exportaciones_y_gestion(self):
        rutas = ['/documentos/dashboard/', f'/documentos/{self.documento.pk}/descargar/',
                 f'/documentos/{self.documento.pk}/vista-previa/',
                 f'/documentos/version/{self.version.pk}/descargar/',
                 '/auditoria/', '/auditoria/exportar/excel/', '/auditoria/exportar/pdf/',
                 '/documentos/factores-cna/exportar/excel/', '/usuarios/gestion/']
        for ruta in rutas:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 302)

    def test_02_docente_no_accede_a_gestion_o_exportacion_de_auditoria(self):
        self.login(self.intruso)
        for ruta in ['/usuarios/gestion/', '/auditoria/', '/auditoria/exportar/excel/',
                     '/auditoria/exportar/pdf/', '/documentos/factores-cna/exportar/excel/']:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(ruta).status_code, 403)

    def test_03_no_modifica_ni_elimina_documentos_ajenos(self):
        self.login(self.intruso)
        self.client.post(f'/documentos/{self.documento.pk}/eliminar/')
        self.assertIn(self.client.get(f'/documentos/{self.documento.pk}/editar/').status_code, (302, 403))
        self.assertEqual(self.client.post(f'/documentos/{self.documento.pk}/aprobar/').status_code, 403)
        self.documento.refresh_from_db()
        self.assertFalse(self.documento.is_deleted)
        self.assertEqual(self.documento.estado, 'PENDIENTE')

    def test_04_no_descarga_archivos_o_versiones_ajenas(self):
        self.login(self.intruso)
        for ruta in [f'/documentos/{self.documento.pk}/descargar/',
                     f'/documentos/{self.documento.pk}/vista-previa/',
                     f'/documentos/version/{self.version.pk}/descargar/']:
            with self.subTest(ruta=ruta):
                respuesta = self.client.get(ruta)
                cerrar_archivo(respuesta)
                self.assertNotEqual(respuesta.status_code, 200)
        self.assertEqual(self.client.get('/media/' + self.documento.archivo.name).status_code, 404)

    def test_05_csrf_y_origen_externo_bloqueados(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.decana)
        ruta = f'/documentos/{self.documento.pk}/aprobar/'
        self.assertEqual(cliente.post(ruta).status_code, 403)
        cliente.get('/documentos/dashboard/')
        token = cliente.cookies['csrftoken'].value
        self.assertEqual(cliente.post(ruta, {'csrfmiddlewaretoken': token},
                                      HTTP_ORIGIN='https://atacante.invalid').status_code, 403)
        self.documento.refresh_from_db()
        self.assertEqual(self.documento.estado, 'PENDIENTE')

    def test_06_notificacion_ajena_y_redireccion_externa_bloqueadas(self):
        nota = Notificacion.objects.create(usuario=self.autor, mensaje='Solo del autor')
        self.login(self.intruso)
        respuesta = self.client.post(f'/notificaciones/{nota.pk}/leida/?next=https://atacante.invalid')
        nota.refresh_from_db()
        self.assertFalse(nota.leida)
        self.assertTrue(respuesta['Location'].startswith('/'))

    def test_07_entrada_sql_no_amplia_resultados(self):
        self.login(self.intruso)
        respuesta = self.client.get('/documentos/api/buscar/', {'q': "' OR 1=1 --"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['results'], [])
        self.assertEqual(Documento.objects.count(), 1)

    def test_08_xss_almacenado_se_renderiza_escapado(self):
        carga = '<img src=x onerror="alert(31)">'
        Documento.objects.filter(pk=self.documento.pk).update(titulo=carga)
        Notificacion.objects.create(usuario=self.autor, mensaje=carga)
        self.login(self.autor)
        for ruta in [f'/documentos/{self.documento.pk}/', '/notificaciones/']:
            with self.subTest(ruta=ruta):
                respuesta = self.client.get(ruta)
                self.assertNotContains(respuesta, carga)
                self.assertContains(respuesta, '&lt;img')

    def test_09_archivos_disfrazados_y_exceso_de_tamano_rechazados(self):
        for nombre, contenido in [('ataque.pdf', b'<script>alert(1)</script>'),
                                  ('ataque.docx', b'PK' + b'zip-invalido'),
                                  ('ataque.svg', b'<svg onload="alert(1)"></svg>')]:
            with self.subTest(nombre=nombre), self.assertRaises(ValidationError):
                validar_archivo_subido(SimpleUploadedFile(nombre, contenido))
        with self.assertRaises(ValidationError):
            validar_archivo_subido(archivo(), max_size=4)

    def test_10_permiso_de_lectura_no_concede_descarga(self):
        PermisoDocumento.objects.create(documento=self.documento, usuario=self.intruso,
                                        puede_ver=True, puede_descargar=False)
        self.login(self.intruso)
        respuesta = self.client.get(f'/documentos/{self.documento.pk}/vista-previa/')
        self.assertEqual(respuesta.status_code, 200)
        cerrar_archivo(respuesta)
        self.assertNotEqual(self.client.get(f'/documentos/{self.documento.pk}/descargar/').status_code, 200)

    def test_11_dos_votos_y_revocacion_sensible(self):
        solicitud = SolicitudAcceso.objects.create(documento=self.documento,
                          solicitante=self.intruso, motivo='Prueba aislada')
        PermisoService.votar_acceso_sensible(solicitud.pk, self.autor, 'APROBADO')
        self.assertFalse(PermisoService.usuario_tiene_acceso(self.intruso, self.documento))
        PermisoService.votar_acceso_sensible(solicitud.pk, self.coordinadora, 'APROBADO')
        self.assertTrue(PermisoService.usuario_tiene_acceso(self.intruso, self.documento))
        PermisoService.revocar_acceso(self.documento.pk, self.intruso.pk, self.autor)
        self.assertFalse(PermisoService.usuario_tiene_acceso(self.intruso, self.documento))

    def test_12_recuperacion_limita_intentos_y_no_reinicia_al_reenviar(self):
        self.preparar_recuperacion(self.client, self.autor.email)
        self.autor.refresh_from_db()
        token = self.autor.token_recuperacion
        incorrecto = '999999' if token != '999999' else '888888'
        for _ in range(3):
            self.client.post('/login/recuperar/token/', {'token': incorrecto})
        self.client.post('/login/recuperar/reenviar/')
        respuesta = self.client.post('/login/recuperar/token/', {'token': token})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('recovery_autorizacion', self.client.session)
        self.autor.refresh_from_db()
        self.assertEqual(self.autor.token_intentos, 3)

    def test_13_autorizacion_falsificada_no_cambia_clave(self):
        UsuarioService.solicitar_recuperacion(self.autor.email)
        resultado = UsuarioService.cambiar_contrasena(self.autor.email, 'Clave-Nueva-2026!',
                                                     autorizacion='firma-falsa')
        self.assertFalse(resultado['exito'])
        self.autor.refresh_from_db()
        self.assertTrue(self.autor.check_password('Clave-Segura-123!'))

    def test_14_primer_ingreso_no_se_puede_omitir(self):
        Usuario.objects.filter(pk=self.intruso.pk).update(debe_cambiar_contrasena=True)
        self.login(self.intruso)
        for ruta in ['/admin/', f'/documentos/{self.documento.pk}/descargar/', '/usuarios/perfil/']:
            self.assertRedirects(self.client.get(ruta), '/login/primer-ingreso/', fetch_redirect_response=False)

    @override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True)
    def test_15_cookies_y_cabeceras_de_seguridad(self):
        respuesta = self.client.post('/login/', {'email': self.autor.email,
                                                 'password': 'Clave-Segura-123!'}, secure=True)
        cookie = respuesta.cookies['sessionid']
        self.assertTrue(cookie['secure'])
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        respuesta = self.client.get('/documentos/dashboard/', secure=True)
        self.assertEqual(respuesta['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(respuesta['X-Frame-Options'], 'SAMEORIGIN')
        self.assertIn("object-src 'none'", respuesta['Content-Security-Policy'])
        self.assertNotIn("'unsafe-inline'", respuesta['Content-Security-Policy'].split('script-src')[1].split(';')[0])

    def test_16_otp_unicode_no_debe_revelar_si_existe_la_cuenta(self):
        real = Client(raise_request_exception=False)
        inexistente = Client(raise_request_exception=False)
        self.preparar_recuperacion(real, self.autor.email)
        self.preparar_recuperacion(inexistente, 'inexistente@prueba.invalid')
        respuesta_real = real.post('/login/recuperar/token/', {'token': 'áááááá'})
        respuesta_inexistente = inexistente.post('/login/recuperar/token/', {'token': 'áááááá'})
        self.assertEqual((respuesta_real.status_code, respuesta_inexistente.status_code), (200, 200),
                         'El estado HTTP permite distinguir una cuenta real de una inexistente.')

    def test_17_detalle_no_debe_exponer_titulo_de_otro_programa(self):
        self.login(self.intruso)
        for sensible in (False, True):
            with self.subTest(sensible=sensible):
                Documento.objects.filter(pk=self.documento.pk).update(es_sensible=sensible)
                busqueda = self.client.get('/documentos/api/buscar/', {'q': 'EVIDENCIA_PRIVADA_PROGRAMA_31'})
                self.assertEqual(busqueda.json()['results'], [])
                respuesta = self.client.get(f'/documentos/{self.documento.pk}/')
                self.assertEqual(respuesta.status_code, 404)
                self.assertFalse('EVIDENCIA_PRIVADA_PROGRAMA_31' in respuesta.content.decode(),
                                 'El ID directo revela metadatos que la búsqueda oculta por programa.')

    def test_18_codigos_malformados_responden_igual_y_consumen_intentos(self):
        real = Client(raise_request_exception=False)
        inexistente = Client(raise_request_exception=False)
        self.preparar_recuperacion(real, self.autor.email)
        self.preparar_recuperacion(inexistente, 'inexistente@prueba.invalid')
        for codigo in ('áááááá', '١٢٣٤٥٦', '１２３４５６', '12345\n', ' 12345',
                       '12345x', '', '1234567'):
            with self.subTest(codigo=codigo):
                Usuario.objects.filter(pk=self.autor.pk).update(token_intentos=0)
                respuesta_real = real.post('/login/recuperar/token/', {'token': codigo})
                respuesta_inexistente = inexistente.post('/login/recuperar/token/', {'token': codigo})
                self.assertEqual((respuesta_real.status_code, respuesta_inexistente.status_code), (200, 200))
                self.assertEqual(respuesta_real.context['error'], respuesta_inexistente.context['error'])
                self.assertNotIn('recovery_autorizacion', real.session)
                self.autor.refresh_from_db()
                self.assertEqual(self.autor.token_intentos, 1)

    def test_19_codigo_ascii_valido_con_cero_inicial_se_acepta(self):
        Usuario.objects.filter(pk=self.autor.pk).update(
            token_recuperacion='012345', token_expiracion=timezone.now() + timedelta(minutes=3),
            token_intentos=0)
        self.preparar_recuperacion(self.client, self.autor.email)
        respuesta = self.client.post('/login/recuperar/token/', {'token': '012345'})
        self.assertRedirects(respuesta, '/login/recuperar/nueva-contrasena/', fetch_redirect_response=False)
        self.assertIn('recovery_autorizacion', self.client.session)

    def test_20_mismo_programa_conserva_detalle_bloqueado_y_solicitud(self):
        Usuario.objects.filter(pk=self.intruso.pk).update(programa_academico=self.programa)
        self.login(self.intruso)
        respuesta = self.client.get(f'/documentos/{self.documento.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['acceso_denegado'])
        self.assertContains(respuesta, f'/permisos/{self.documento.pk}/solicitar/')
        self.assertFalse(PermisoService.usuario_tiene_acceso(self.intruso, self.documento))

    def test_21_institucional_es_descubrible_sin_conceder_lectura(self):
        Documento.objects.filter(pk=self.documento.pk).update(visibilidad='INSTITUCIONAL')
        self.login(self.intruso)
        respuesta = self.client.get(f'/documentos/{self.documento.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['acceso_denegado'])
        self.assertNotEqual(self.client.get(f'/documentos/{self.documento.pk}/descargar/').status_code, 200)

    def test_22_permiso_explicito_mantiene_acceso_entre_programas(self):
        PermisoDocumento.objects.create(documento=self.documento, usuario=self.intruso,
                                        puede_ver=True, puede_descargar=False)
        self.login(self.intruso)
        respuesta = self.client.get(f'/documentos/{self.documento.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.context.get('acceso_denegado', False))
        self.assertFalse(respuesta.context['puede_descargar'])

    def test_23_autor_y_directivas_mantienen_acceso_al_detalle(self):
        for usuario in (self.autor, self.coordinadora, self.decana):
            with self.subTest(rol=usuario.rol):
                self.login(usuario)
                respuesta = self.client.get(f'/documentos/{self.documento.pk}/')
                self.assertEqual(respuesta.status_code, 200)
                self.assertFalse(respuesta.context.get('acceso_denegado', False))
