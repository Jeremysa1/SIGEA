"""Regresiones de los seis hallazgos confirmados en la auditoría del 3 de diciembre."""
from django.db import connection
from django.contrib.auth.models import AnonymousUser
from django.test import Client, SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext

from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import AuditoriaService
from apps.documentos.models import Documento
from apps.documentos.services import DocumentoService
from apps.notificaciones.models import Notificacion
from apps.permisos.models import PermisoDocumento, SolicitudAcceso, VotoAccesoSensible
from apps.permisos.services import PermisoService
from apps.usuarios.models import Usuario
from apps.usuarios.services import UsuarioService
from core.utils.helpers import ReglaNegocioError, parse_id_seguro
from tests.factories import MediaTestCase, crear_documento, crear_programa, crear_usuario


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CredencialesRevisionTest(MediaTestCase):
    def test_superusuario_sin_habilitar_completa_el_cambio_y_abre_admin(self):
        admin = crear_usuario('DECANA', habilitado=False, debe_cambiar_contrasena=True)
        respuesta = self.client.post('/admin/login/', {
            'username': admin.username, 'password': 'Clave-Segura-123!', 'next': '/admin/',
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertRedirects(self.client.get('/admin/'), '/login/primer-ingreso/', fetch_redirect_response=False)
        respuesta = self.client.post('/login/primer-ingreso/', {
            'nueva_contrasena': 'Mi-Clave-Personal-2026!',
            'confirmar_contrasena': 'Mi-Clave-Personal-2026!',
        })
        self.assertEqual(respuesta.status_code, 302)
        admin.refresh_from_db()
        self.assertFalse(admin.debe_cambiar_contrasena)
        self.assertFalse(admin.esta_habilitado)
        self.assertTrue(admin.check_password('Mi-Clave-Personal-2026!'))
        self.assertEqual(self.client.get('/admin/').status_code, 200)

    def test_superusuario_inactivo_y_usuario_normal_no_habilitado_se_rechazan(self):
        for rol, activo in (('DECANA', False), ('DOCENTE_PLANTA', True)):
            with self.subTest(rol=rol):
                usuario = crear_usuario(rol, habilitado=False, is_active=activo,
                                        debe_cambiar_contrasena=True)
                with self.assertRaises(ReglaNegocioError):
                    UsuarioService.cambiar_contrasena_inicial(usuario, 'Mi-Clave-Personal-2026!')
                usuario.refresh_from_db()
                self.assertTrue(usuario.debe_cambiar_contrasena)
                self.assertTrue(usuario.check_password('Clave-Segura-123!'))

    def test_clave_con_espacios_se_guarda_y_permite_siguiente_login(self):
        usuario = crear_usuario(debe_cambiar_contrasena=True)
        self.login(usuario)
        clave = ' Clave-Con-Espacios-2026! '
        respuesta = self.client.post('/login/primer-ingreso/', {
            'nueva_contrasena': clave, 'confirmar_contrasena': clave,
        })
        self.assertEqual(respuesta.status_code, 302)
        self.client.logout()
        respuesta = self.client.post('/login/', {'email': usuario.email, 'password': clave})
        self.assertRedirects(respuesta, '/documentos/dashboard/', fetch_redirect_response=False)
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password(clave))
        self.assertFalse(usuario.check_password(clave.strip()))

    def test_cuenta_creada_con_espacios_permite_primer_login(self):
        self.login(crear_usuario('DECANA'))
        clave = ' Clave-Cuenta-Nueva-2026! '
        self.client.post('/usuarios/gestion/agregar/', {
            'nombre': 'Persona', 'apellido': 'Invitada', 'email': 'espacios@prueba.invalid',
            'rol': 'DOCENTE_PLANTA', 'password': clave,
        })
        usuario = Usuario.objects.get(email='espacios@prueba.invalid')
        self.assertTrue(usuario.check_password(clave))
        self.client.logout()
        self.assertRedirects(self.client.post('/login/', {'email': usuario.email, 'password': clave}),
                             '/login/primer-ingreso/', fetch_redirect_response=False)

    def test_recuperacion_conserva_espacios_y_no_iguala_confirmaciones_distintas(self):
        usuario = crear_usuario()
        self.client.post('/login/recuperar/', {'email': usuario.email})
        usuario.refresh_from_db()
        self.client.post('/login/recuperar/token/', {'token': usuario.token_recuperacion})
        clave = ' Clave-Recuperada-2026! '
        respuesta = self.client.post('/login/recuperar/nueva-contrasena/', {
            'nueva_contrasena': clave, 'confirmar_contrasena': clave.strip(),
        })
        self.assertContains(respuesta, 'Las contraseñas no coinciden')
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password('Clave-Segura-123!'))
        self.client.post('/login/recuperar/nueva-contrasena/', {
            'nueva_contrasena': clave, 'confirmar_contrasena': clave,
        })
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password(clave))
        self.assertRedirects(self.client.post('/login/', {'email': usuario.email, 'password': clave}),
                             '/documentos/dashboard/', fetch_redirect_response=False)


class VisibilidadYAuditoriaRevisionTest(MediaTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.programa = crear_programa()
        cls.autor = crear_usuario(programa=cls.programa)
        cls.visitante = crear_usuario(programa=crear_programa())
        cls.doc = crear_documento(cls.autor, titulo='Evidencia privada de auditoría', es_sensible=True)

    def test_denegacion_oculta_se_audita_una_vez_sin_revelar_metadatos(self):
        self.login(self.visitante)
        respuesta = self.client.get(f'/documentos/{self.doc.pk}/', REMOTE_ADDR='192.0.2.10')
        self.assertEqual(respuesta.status_code, 404)
        self.assertNotIn(self.doc.titulo, respuesta.content.decode())
        eventos = RegistroAuditoria.objects.filter(accion='ACCESO_DENEGADO',
                              documento=self.doc, usuario=self.visitante)
        self.assertEqual(eventos.count(), 1)
        self.assertEqual(eventos.get().ip_address, '192.0.2.10')
        with self.assertRaises(PermissionError):
            DocumentoService.obtener_detalle_documento(self.doc.pk, AnonymousUser())
        self.assertEqual(RegistroAuditoria.objects.filter(accion='ACCESO_DENEGADO',
                                    documento=self.doc, usuario__isnull=True).count(), 1)

    def test_detalle_bloqueado_descubrible_tambien_se_audita_una_vez(self):
        Usuario.objects.filter(pk=self.visitante.pk).update(programa_academico=self.programa)
        self.login(self.visitante)
        respuesta = self.client.get(f'/documentos/{self.doc.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['acceso_denegado'])
        self.assertEqual(RegistroAuditoria.objects.filter(accion='ACCESO_DENEGADO',
                                    documento=self.doc, usuario=self.visitante).count(), 1)

    def test_lectura_autorizada_no_registra_denegacion(self):
        PermisoDocumento.objects.create(documento=self.doc, usuario=self.visitante, puede_ver=True)
        self.login(self.visitante)
        self.assertEqual(self.client.get(f'/documentos/{self.doc.pk}/').status_code, 200)
        self.assertFalse(RegistroAuditoria.objects.filter(accion='ACCESO_DENEGADO', documento=self.doc).exists())

    def test_post_oculto_con_csrf_valido_no_crea_solicitud_ni_notificacion(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.visitante)
        cliente.get('/documentos/dashboard/')
        token = cliente.cookies['csrftoken'].value
        cantidad_notificaciones = Notificacion.objects.count()
        for sensible in (False, True):
            with self.subTest(sensible=sensible):
                Documento.objects.filter(pk=self.doc.pk).update(es_sensible=sensible)
                respuesta = cliente.post(f'/permisos/{self.doc.pk}/solicitar/', {
                    'csrfmiddlewaretoken': token, 'motivo': 'Prueba de visibilidad',
                })
                self.assertEqual(respuesta.status_code, 302)
                self.assertFalse(SolicitudAcceso.objects.filter(documento=self.doc).exists())
                self.assertEqual(Notificacion.objects.count(), cantidad_notificaciones)
        self.assertEqual(RegistroAuditoria.objects.filter(accion='ACCESO_DENEGADO',
                                                         usuario=self.visitante).count(), 2)

    def test_servicio_no_omite_la_visibilidad(self):
        with self.assertRaises(Documento.DoesNotExist):
            PermisoService.solicitar_acceso(self.visitante, self.doc.pk, 'Prueba directa')
        self.assertFalse(SolicitudAcceso.objects.exists())
        self.assertFalse(PermisoDocumento.objects.exists())

    def test_solicitudes_descubribles_de_programa_e_institucionales_se_conservan(self):
        for institucional in (False, True):
            with self.subTest(institucional=institucional):
                Documento.objects.filter(pk=self.doc.pk).update(
                    visibilidad='INSTITUCIONAL' if institucional else 'PROGRAMA')
                usuario = crear_usuario(programa=crear_programa() if institucional else self.programa)
                solicitud = PermisoService.solicitar_acceso(usuario, self.doc.pk, 'Revisión válida')
                self.assertEqual(solicitud.estado, 'PENDIENTE')
                self.assertEqual(solicitud.documento_id, self.doc.pk)

    def test_permiso_explicito_no_se_confunde_con_evidencia_inexistente(self):
        PermisoDocumento.objects.create(documento=self.doc, usuario=self.visitante, puede_ver=True)
        with self.assertRaisesMessage(ReglaNegocioError, 'Ya tienes acceso'):
            PermisoService.solicitar_acceso(self.visitante, self.doc.pk, 'Ya autorizado')
        self.assertFalse(SolicitudAcceso.objects.exists())

    def test_solicitante_inactivo_se_rechaza_sin_efectos(self):
        self.visitante.is_active = False
        with self.assertRaises(ReglaNegocioError):
            PermisoService.solicitar_acceso(self.visitante, self.doc.pk, 'Cuenta inactiva')
        self.assertFalse(SolicitudAcceso.objects.exists())


class IdentificadoresRevisionTest(SimpleTestCase):
    def test_identificadores_validos_incluyen_cero_y_limite_de_bigint(self):
        for valor, esperado in ((0, 0), ('0', 0), ('0012', 12), (12, 12),
                                ('0' * 100 + '12', 12), ('9223372036854775807', (1 << 63) - 1)):
            with self.subTest(valor=valor):
                self.assertEqual(parse_id_seguro(valor), esperado)

    def test_identificadores_invalidos_se_rechazan_sin_excepciones(self):
        for valor in ('²', '١', '１', '1.0', '+1', '-1', ' 1 ', '', None, True,
                      False, 1.0, -1, b'1', '9' * 5000, 10 ** 5000,
                      '9223372036854775808'):
            with self.subTest(tipo=type(valor).__name__):
                self.assertIsNone(parse_id_seguro(valor))


class FiltrosRevisionTest(MediaTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.programa = crear_programa()
        cls.decana = crear_usuario('DECANA')
        cls.autor = crear_usuario(programa=cls.programa, first_name='Docente ²')
        cls.doc = crear_documento(cls.autor, titulo='Evidencia matemática ²')
        RegistroAuditoria.objects.create(usuario=cls.autor, documento=cls.doc, accion='SUBIO')

    def test_los_cinco_filtros_no_producen_error_con_unicode_o_desbordamiento(self):
        self.login(self.decana)
        for valor in ('²', '١', '9223372036854775808', '9' * 5000):
            for ruta, campo in (('/auditoria/', 'usuario'), ('/auditoria/', 'documento'),
                                ('/usuarios/gestion/', 'programa'),
                                ('/documentos/busqueda/', 'programa'),
                                ('/documentos/busqueda/', 'categoria')):
                with self.subTest(ruta=ruta, campo=campo, longitud=len(valor)):
                    self.assertEqual(self.client.get(ruta, {campo: valor}).status_code, 200)

    def test_filtros_validos_y_busquedas_textuales_siguen_funcionando(self):
        self.assertEqual(AuditoriaService.listar_registros(usuario=str(self.autor.pk)).count(), 1)
        self.assertEqual(AuditoriaService.listar_registros(documento=str(self.doc.pk)).count(), 1)
        self.assertEqual(AuditoriaService.listar_registros(usuario='²').count(), 1)
        self.assertEqual(AuditoriaService.listar_registros(documento='²').count(), 1)
        self.assertEqual(list(UsuarioService.listar_usuarios(programa=str(self.programa.pk))), [self.autor])
        self.assertFalse(UsuarioService.listar_usuarios(programa='0').exists())
        self.assertEqual(list(DocumentoService.busqueda_avanzada(self.decana,
                              categoria_id=str(self.doc.categoria_id))), [self.doc])


class ConsultasAccesosRevisionTest(MediaTestCase):
    def preparar(self, cantidad):
        autor = crear_usuario(programa=crear_programa())
        doc = crear_documento(autor, es_sensible=True)
        usuarios = Usuario.objects.bulk_create([
            Usuario(username=f'solicitante_{doc.pk}_{i}', email=f'sol_{doc.pk}_{i}@prueba.invalid',
                    rol='DOCENTE_PLANTA', esta_habilitado=True, password='!',
                    programa_academico=doc.programa)
            for i in range(cantidad)
        ])
        self.login(autor)
        return autor, doc, usuarios

    def test_consultas_acotadas_al_pasar_de_cinco_a_veinte_solicitudes(self):
        autor, doc, usuarios = self.preparar(20)
        SolicitudAcceso.objects.bulk_create([
            SolicitudAcceso(documento=doc, solicitante=u, motivo='Prueba') for u in usuarios[:5]
        ])
        with CaptureQueriesContext(connection) as pocas:
            respuesta = self.client.get(f'/permisos/{doc.pk}/accesos/')
        self.assertEqual(respuesta.status_code, 200)
        SolicitudAcceso.objects.bulk_create([
            SolicitudAcceso(documento=doc, solicitante=u, motivo='Prueba') for u in usuarios[5:]
        ])
        with CaptureQueriesContext(connection) as muchas:
            respuesta = self.client.get(f'/permisos/{doc.pk}/accesos/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.context['solicitudes_pendientes']), 20)
        self.assertLessEqual(len(muchas), len(pocas) + 1)
        self.assertLessEqual(max(len(pocas), len(muchas)), 15)

    def test_conteo_voto_propio_y_nombres_se_conservan_con_precarga(self):
        autor, doc, usuarios = self.preparar(2)
        solicitud = SolicitudAcceso.objects.create(documento=doc, solicitante=usuarios[0], motivo='Uno')
        sin_voto = SolicitudAcceso.objects.create(documento=doc, solicitante=usuarios[1], motivo='Dos')
        VotoAccesoSensible.objects.create(solicitud=solicitud, votante=autor, voto='APROBADO')
        respuesta = self.client.get(f'/permisos/{doc.pk}/accesos/')
        solicitudes = {s.pk: s for s in respuesta.context['solicitudes_pendientes']}
        self.assertTrue(solicitudes[solicitud.pk].ya_voto)
        self.assertEqual(solicitudes[solicitud.pk].aprobaciones_count, 1)
        self.assertFalse(solicitudes[sin_voto.pk].ya_voto)
        self.assertEqual(solicitudes[sin_voto.pk].aprobaciones_count, 0)
        self.assertContains(respuesta, autor.get_full_name())
        self.assertEqual(solicitud.votos.count(), 1)
