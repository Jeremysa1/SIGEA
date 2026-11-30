"""Reglas compartidas por servicios, decoradores y administración."""
from django.contrib import admin
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from apps.auditoria.models import RegistroAuditoria
from apps.documentos.models import Documento
from apps.documentos.services import DocumentoService
from apps.permisos.models import PermisoDocumento, SolicitudAcceso, VotoAccesoSensible
from apps.permisos.services import PermisoService
from apps.versiones.models import Version
from core.decorators.role_required import document_permission_required
from core.utils.helpers import ReglaNegocioError
from tests.factories import MediaTestCase, crear_documento, crear_programa, crear_usuario


class MetadatosServicioTest(MediaTestCase):
    def test_servicio_aplica_revision_y_auditoria_sin_vista(self):
        autor = crear_usuario()
        doc = crear_documento(autor, estado='APROBADO')
        actualizado, revision = DocumentoService.actualizar_metadatos(doc.pk, autor, {'titulo': 'Nuevo título'})
        self.assertTrue(revision)
        self.assertEqual(actualizado.estado, 'PENDIENTE')
        self.assertTrue(RegistroAuditoria.objects.filter(documento=doc, accion='EDITO_METADATOS').exists())

    def test_no_se_puede_cambiar_estado_por_metadatos(self):
        autor = crear_usuario()
        doc = crear_documento(autor)
        with self.assertRaises(ReglaNegocioError):
            DocumentoService.actualizar_metadatos(doc.pk, autor, {'estado': 'APROBADO'})
        doc.refresh_from_db()
        self.assertEqual(doc.estado, 'PENDIENTE')

    def test_docente_no_cambia_de_programa_por_servicio(self):
        autor = crear_usuario(programa=crear_programa())
        doc = crear_documento(autor)
        with self.assertRaises(ReglaNegocioError):
            DocumentoService.actualizar_metadatos(doc.pk, autor, {'programa': crear_programa()})

    def test_edicion_ajena_o_deshabilitada_se_deniega(self):
        autor = crear_usuario()
        doc = crear_documento(autor)
        for usuario in (crear_usuario(), crear_usuario('DECANA', is_active=False)):
            with self.subTest(usuario=usuario.pk), self.assertRaises(PermissionError):
                DocumentoService.actualizar_metadatos(doc.pk, usuario, {'titulo': 'Ajeno'})

    def test_edicion_sin_cambios_no_reinicia_revision(self):
        autor = crear_usuario()
        doc = crear_documento(autor, estado='APROBADO')
        _, revision = DocumentoService.actualizar_metadatos(doc.pk, autor, {'titulo': doc.titulo})
        self.assertFalse(revision)
        self.assertFalse(RegistroAuditoria.objects.filter(documento=doc, accion='EDITO_METADATOS').exists())

    def test_modelo_invalido_no_deja_cambios_parciales(self):
        autor = crear_usuario()
        doc = crear_documento(autor)
        with self.assertRaises(ValidationError):
            DocumentoService.actualizar_metadatos(doc.pk, autor, {'titulo': '', 'es_sensible': True})
        doc.refresh_from_db()
        self.assertFalse(doc.es_sensible)


class PoliticaPermisosTest(MediaTestCase):
    def decorar(self, usuario, doc, tipo):
        request = RequestFactory().get('/')
        request.user = usuario
        vista = document_permission_required(tipo)(lambda request, **kwargs: HttpResponse('OK'))
        return vista(request, documento_id=doc.pk)

    def test_decorador_no_reactiva_el_campo_compartido_obsoleto(self):
        doc = crear_documento(crear_usuario(), es_compartido=True)
        usuario = crear_usuario()
        self.assertFalse(PermisoService.usuario_tiene_acceso(usuario, doc))
        with self.assertRaises(PermissionDenied):
            self.decorar(usuario, doc, 'ver')

    def test_descarga_sin_lectura_es_denegada_en_ambas_capas(self):
        doc = crear_documento(crear_usuario())
        usuario = crear_usuario()
        PermisoDocumento.objects.create(documento=doc, usuario=usuario, puede_ver=False, puede_descargar=True)
        self.assertFalse(PermisoService.usuario_tiene_acceso(usuario, doc, tipo='descargar'))
        with self.assertRaises(PermissionDenied):
            self.decorar(usuario, doc, 'descargar')

    def test_busqueda_rapida_y_avanzada_comparten_visibilidad(self):
        programa = crear_programa()
        usuario = crear_usuario(programa=programa)
        autor = crear_usuario(programa=crear_programa())
        crear_documento(autor, titulo='Arquitectura oculta')
        crear_documento(autor, titulo='Arquitectura pública', visibilidad='INSTITUCIONAL')
        compartida = crear_documento(autor, titulo='Arquitectura permitida')
        PermisoDocumento.objects.create(usuario=usuario, documento=compartida, puede_ver=True)
        self.login(usuario)
        resultados = self.client.get('/documentos/api/buscar/?q=Arquitectura').json()['results']
        avanzada = DocumentoService.busqueda_avanzada(usuario, query='Arquitectura')
        self.assertEqual({r['id'] for r in resultados}, set(avanzada.values_list('pk', flat=True)))


class AdministracionTest(MediaTestCase):
    def test_registros_de_negocio_se_consultan_pero_no_se_modifican(self):
        decana = crear_usuario('DECANA')
        doc = crear_documento(crear_usuario())
        self.login(decana)
        request = RequestFactory().get('/admin/')
        request.user = decana
        for modelo in (Documento, Version, PermisoDocumento, SolicitudAcceso, VotoAccesoSensible):
            registrado = admin.site._registry[modelo]
            with self.subTest(modelo=modelo.__name__):
                self.assertTrue(registrado.has_view_permission(request))
                self.assertFalse(registrado.has_add_permission(request))
                self.assertFalse(registrado.has_change_permission(request))
                self.assertFalse(registrado.has_delete_permission(request))
        url = reverse('admin:documentos_documento_change', args=[doc.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {'estado': 'APROBADO'}).status_code, 403)
        doc.refresh_from_db()
        self.assertEqual(doc.estado, 'PENDIENTE')

    def test_admin_valida_unicidad_y_autocambio_de_rol(self):
        decana = crear_usuario('DECANA')
        coordinadora = crear_usuario('COORDINADOR')
        docente = crear_usuario()
        request = RequestFactory().get('/admin/')
        request.user = decana
        registrado = admin.site._registry[type(decana)]
        for usuario, rol in ((docente, 'COORDINADOR'), (decana, 'DOCENTE_PLANTA')):
            formulario = registrado.get_form(request, usuario)
            form = formulario(instance=usuario, data={
                'username': usuario.username, 'email': usuario.email,
                'rol': rol, 'esta_habilitado': 'on', 'is_active': 'on',
                'date_joined_0': '2026-11-27', 'date_joined_1': '12:00:00',
            })
            with self.subTest(rol=rol):
                self.assertFalse(form.is_valid())
                self.assertTrue(form.non_field_errors())
        self.assertFalse(registrado.has_delete_permission(request, docente))

    def test_admin_no_guarda_flags_administrativos_en_docente(self):
        from apps.usuarios.models import Usuario
        request = RequestFactory().post('/admin/')
        request.user = crear_usuario('DECANA')
        docente = crear_usuario()
        docente.is_superuser = docente.is_staff = True
        registrado = admin.site._registry[Usuario]
        registrado.save_model(request, docente, None, True)
        docente.refresh_from_db()
        self.assertFalse(docente.is_staff)
        self.assertFalse(docente.is_superuser)
        self.assertTrue(RegistroAuditoria.objects.filter(usuario=request.user, accion='ACTUALIZO_USUARIO').exists())
