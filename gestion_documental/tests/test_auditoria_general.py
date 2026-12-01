"""Regresiones encontradas en la revisión general del sistema."""
import io
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, override_settings
from django.utils import timezone
from openpyxl import load_workbook

from apps.documentos.models import Documento
from apps.documentos.services import DocumentoService
from apps.permisos.models import PermisoDocumento, SolicitudAcceso
from apps.permisos.services import PermisoService
from apps.usuarios.models import Usuario
from apps.usuarios.services import UsuarioService
from apps.versiones.models import Version
from apps.versiones.services import VersionService
from apps.notificaciones.models import Notificacion
from core.utils.helpers import ReglaNegocioError
from tests.factories import MediaTestCase, archivo, crear_documento, crear_usuario


class ExportacionTest(MediaTestCase):
    def test_excel_cna_es_un_libro_con_los_doce_factores(self):
        self.login(crear_usuario('DECANA'))
        response = self.client.get('/documentos/factores-cna/exportar/excel/')
        self.assertEqual(response.status_code, 200)
        libro = load_workbook(io.BytesIO(response.content))
        factores = {fila[0] for fila in libro.active.values if fila[0] in dict(Documento.FACTORES_CNA)}
        self.assertEqual(factores, set(dict(Documento.FACTORES_CNA)))

    def test_pdf_auditoria_trata_entrada_como_texto(self):
        from apps.auditoria.models import RegistroAuditoria
        usuario = crear_usuario('DECANA', first_name='<img src="inexistente">')
        self.login(usuario)
        RegistroAuditoria.objects.create(usuario=usuario,
                                        accion='SUBIO', detalle='<img src="inexistente"> & <b>texto')
        response = self.client.get('/auditoria/exportar/pdf/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b'%PDF'))


class DescargaRestringidaTest(MediaTestCase):
    def test_solicitud_de_acceso_incluye_csrf_dentro_del_formulario(self):
        from html.parser import HTMLParser

        class Formularios(HTMLParser):
            def __init__(self):
                super().__init__()
                self.formularios = []
                self.actual = None

            def handle_starttag(self, tag, attrs):
                atributos = dict(attrs)
                if tag == 'form':
                    self.actual = {'action': atributos.get('action'), 'campos': {}}
                    self.formularios.append(self.actual)
                elif tag == 'input' and self.actual is not None:
                    self.actual['campos'][atributos.get('name')] = atributos.get('value')

            def handle_endtag(self, tag):
                if tag == 'form':
                    self.actual = None

        doc = crear_documento(crear_usuario())
        visitante = crear_usuario(programa=doc.programa)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(visitante)
        parser = Formularios()
        parser.feed(cliente.get(f'/documentos/{doc.pk}/').content.decode())
        action = f'/permisos/{doc.pk}/solicitar/'
        formulario = next(f for f in parser.formularios if f['action'] == action)
        self.assertIn('csrfmiddlewaretoken', formulario['campos'])
        response = cliente.post(action, {**formulario['campos'], 'motivo': 'Revisión académica'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SolicitudAcceso.objects.filter(documento=doc, solicitante=visitante).exists())

    def test_ver_no_concede_descarga_del_actual_ni_versiones(self):
        autor = crear_usuario()
        visitante = crear_usuario()
        doc = crear_documento(autor)
        version = Version.objects.create(documento=doc, archivo=archivo(), numero_version=1, autor=autor)
        PermisoDocumento.objects.create(usuario=visitante, documento=doc, puede_ver=True, puede_descargar=False)
        self.login(visitante)
        self.assertEqual(self.client.get(f'/documentos/{doc.pk}/').status_code, 200)
        self.assertFalse(DocumentoService.obtener_detalle_documento(doc.pk, visitante)['puede_descargar'])
        for url in (f'/documentos/{doc.pk}/descargar/', f'/documentos/version/{version.pk}/descargar/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 302)
        with self.assertRaises(PermissionError):
            DocumentoService.registrar_descarga(doc.pk, visitante, None)

    def test_no_se_restaura_version_de_documento_en_papelera(self):
        autor = crear_usuario()
        doc = crear_documento(autor)
        version = Version.objects.create(documento=doc, archivo=archivo(), numero_version=1, autor=autor)
        DocumentoService.eliminar_documento(doc.pk, autor)
        self.login(autor)
        self.assertEqual(self.client.get(f'/versiones/{doc.pk}/').status_code, 404)
        with self.assertRaises(Documento.DoesNotExist):
            VersionService.restaurar_version(version.pk, autor)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class RecuperacionVigenciaTest(MediaTestCase):
    def preparar(self):
        usuario = crear_usuario()
        cliente = Client()
        cliente.post('/login/recuperar/', {'email': usuario.email})
        usuario.refresh_from_db()
        cliente.post('/login/recuperar/token/', {'token': usuario.token_recuperacion})
        return usuario, cliente

    def cambiar(self, cliente):
        return cliente.post('/login/recuperar/nueva-contrasena/', {
            'nueva_contrasena': 'Nueva-Clave-Segura-2026!',
            'confirmar_contrasena': 'Nueva-Clave-Segura-2026!',
        })

    def test_sesion_validada_no_sobrevive_al_vencimiento(self):
        usuario, cliente = self.preparar()
        Usuario.objects.filter(pk=usuario.pk).update(token_expiracion=timezone.now() - timedelta(seconds=1))
        self.cambiar(cliente)
        usuario.refresh_from_db()
        self.assertFalse(usuario.check_password('Nueva-Clave-Segura-2026!'))

    def test_dos_sesiones_no_reutilizan_la_misma_autorizacion(self):
        usuario, primero = self.preparar()
        segundo = Client()
        segundo.post('/login/recuperar/', {'email': usuario.email})
        segundo.post('/login/recuperar/token/', {'token': usuario.token_recuperacion})
        self.cambiar(primero)
        segundo.post('/login/recuperar/nueva-contrasena/', {
            'nueva_contrasena': 'Otra-Clave-Segura-2026!',
            'confirmar_contrasena': 'Otra-Clave-Segura-2026!',
        })
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password('Nueva-Clave-Segura-2026!'))

    def test_servicio_no_cambia_clave_sin_autorizacion(self):
        usuario = crear_usuario()
        self.assertFalse(UsuarioService.cambiar_contrasena(usuario.email, 'Nueva-Clave-Segura-2026!')['exito'])


class ReglasServicioTest(MediaTestCase):
    def test_clasificar_como_sensible_revoca_el_permiso_simple_anterior(self):
        autor, visitante = crear_usuario(), crear_usuario()
        doc = crear_documento(autor)
        PermisoDocumento.objects.create(documento=doc, usuario=visitante, puede_ver=True)
        self.login(autor)
        response = self.client.post(f'/documentos/{doc.pk}/editar/', {
            'titulo': doc.titulo, 'programa': doc.programa_id, 'categoria': doc.categoria_id,
            'visibilidad': 'PROGRAMA', 'es_sensible': 'on',
        })
        self.assertEqual(response.status_code, 302)
        doc.refresh_from_db()
        self.assertTrue(doc.es_sensible)
        self.assertFalse(PermisoService.usuario_tiene_acceso(visitante, doc))

    def test_admin_crea_usuario_con_hash_y_no_con_clave_en_texto(self):
        self.login(crear_usuario('DECANA'))
        response = self.client.post('/admin/usuarios/usuario/add/', {
            'username': 'nuevo-admin', 'email': 'nuevo-admin@test.co',
            'usable_password': 'true', 'password1': 'Clave-Administrada-2026!',
            'password2': 'Clave-Administrada-2026!', 'rol': 'DOCENTE_PLANTA',
            'esta_habilitado': 'on', '_save': 'Guardar',
        })
        self.assertEqual(response.status_code, 302)
        usuario = Usuario.objects.get(username='nuevo-admin')
        self.assertTrue(usuario.check_password('Clave-Administrada-2026!'))
        self.assertNotEqual(usuario.password, 'Clave-Administrada-2026!')

    def test_correo_no_se_puede_duplicar_cambiando_mayusculas(self):
        crear_usuario(email='correo@test.co')
        with self.assertRaises(IntegrityError), transaction.atomic():
            crear_usuario(email='CORREO@test.co')

    def test_admin_no_bloquea_cuenta_para_otra_ip(self):
        from apps.usuarios.backends import BloqueoAdminBackend
        from django.test import RequestFactory
        usuario = crear_usuario('DECANA')
        backend = BloqueoAdminBackend()
        atacante = RequestFactory().post('/admin/login/', REMOTE_ADDR='10.0.0.66')
        legitimo = RequestFactory().post('/admin/login/', REMOTE_ADDR='10.0.0.7')
        for _ in range(5):
            self.assertIsNone(backend.authenticate(atacante, username=usuario.username, password='incorrecta'))
        self.assertIsNone(backend.authenticate(atacante, username=usuario.username, password='Clave-Segura-123!'))
        self.assertEqual(backend.authenticate(legitimo, username=usuario.username,
                                             password='Clave-Segura-123!'), usuario)

    def test_servicio_no_aprueba_documentos_por_docente_ajeno(self):
        doc = crear_documento(crear_usuario())
        with self.assertRaises(ReglaNegocioError):
            DocumentoService.aprobar_documento(doc.pk, crear_usuario())

    def test_sensible_no_se_aprueba_por_ruta_de_solicitud_normal(self):
        autor = crear_usuario()
        doc = crear_documento(autor, es_sensible=True)
        solicitud = SolicitudAcceso.objects.create(documento=doc, solicitante=crear_usuario(), motivo='Auditoría')
        with self.assertRaises(ReglaNegocioError):
            PermisoService.responder_solicitud_normal(solicitud.pk, autor, 'APROBADA')
        self.assertFalse(PermisoDocumento.objects.filter(documento=doc).exists())

    def test_subida_por_servicio_valida_contenido(self):
        doc = crear_documento(crear_usuario())
        with self.assertRaises(ValidationError):
            DocumentoService.crear_documento('Falso', '', archivo(contenido=b'MZ ejecutable'),
                                             doc.programa, doc.categoria, doc.autor)

    def test_versionado_por_servicio_rechaza_autor_ajeno(self):
        doc = crear_documento(crear_usuario())
        with self.assertRaises(ReglaNegocioError):
            VersionService.crear_version(doc.pk, archivo(), 'Cambio no autorizado', crear_usuario())

    def test_editar_evidencia_aprobada_invalida_metricas_y_avisa(self):
        from apps.documentos.metricas import MetricasService
        autor = crear_usuario()
        coordinadora = crear_usuario('COORDINADOR')
        doc = crear_documento(autor, estado='APROBADO', factor_cna='F1')
        self.assertEqual(MetricasService.huella_facultad()['total_aprobados'], 1)
        self.login(autor)
        response = self.client.post(f'/documentos/{doc.pk}/editar/', {
            'titulo': 'Título actualizado', 'descripcion': 'Cambio de metadatos',
            'programa': doc.programa_id, 'categoria': doc.categoria_id,
            'factor_cna': 'F1', 'visibilidad': 'PROGRAMA',
        })
        self.assertEqual(response.status_code, 302)
        doc.refresh_from_db()
        self.assertEqual(doc.estado, 'PENDIENTE')
        self.assertEqual(MetricasService.huella_facultad()['total_aprobados'], 0)
        self.assertTrue(Notificacion.objects.filter(documento=doc, usuario=coordinadora).exists())

    def test_filtro_programa_invalido_no_produce_error_500(self):
        self.login(crear_usuario('DECANA'))
        self.assertEqual(self.client.get('/usuarios/gestion/?programa=abc').status_code, 200)
