"""La mejora parcial conserva navegación, permisos, filtros y CSRF de Django."""
from django.test import Client

from apps.auditoria.models import RegistroAuditoria
from tests.factories import MediaTestCase, crear_documento, crear_programa, crear_usuario


HX = {'HTTP_HX_REQUEST': 'true', 'HTTP_HX_TARGET': 'sg-listado'}


class ListadosHtmxTest(MediaTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.programa = crear_programa()
        cls.decana = crear_usuario('DECANA')
        cls.docente = crear_usuario(programa=cls.programa)
        cls.doc = crear_documento(cls.docente, titulo='Evidencia visible')
        cls.oculto = crear_documento(crear_usuario(programa=crear_programa()),
                                    titulo='Evidencia ajena reservada')
        RegistroAuditoria.objects.create(usuario=cls.docente, documento=cls.doc, accion='SUBIO')

    def test_tres_listados_comparten_resultados_normales_y_parciales(self):
        self.login(self.decana)
        for ruta in ('/documentos/busqueda/?q=visible', '/usuarios/gestion/?rol=DOCENTE_PLANTA',
                     '/auditoria/?accion=SUBIO'):
            with self.subTest(ruta=ruta):
                completa = self.client.get(ruta)
                parcial = self.client.get(ruta, **HX)
                self.assertContains(completa, '<!DOCTYPE html>')
                self.assertNotContains(parcial, '<!DOCTYPE html>')
                self.assertContains(parcial, 'id="sg-listado"', count=1)
                self.assertEqual(list(completa.context['page_obj']), list(parcial.context['page_obj']))
                self.assertIn('HX-Request', parcial.headers['Vary'])
                self.assertIn('HX-Target', completa.headers['Vary'])

    def test_restaurar_historial_y_destino_ajeno_devuelven_pagina_completa(self):
        self.login(self.decana)
        for cabeceras in (dict(HX, HTTP_HX_HISTORY_RESTORE_REQUEST='true'),
                          dict(HX, HTTP_HX_TARGET='otro')):
            self.assertContains(self.client.get('/auditoria/', **cabeceras), '<!DOCTYPE html>')

    def test_cabeceras_htmx_no_omiten_login_rol_ni_primer_ingreso(self):
        self.assertEqual(self.client.get('/usuarios/gestion/', **HX).status_code, 302)
        self.login(self.docente)
        self.assertEqual(self.client.get('/usuarios/gestion/', **HX).status_code, 403)
        self.docente.debe_cambiar_contrasena = True
        self.docente.save(update_fields=['debe_cambiar_contrasena'])
        self.assertRedirects(self.client.get('/documentos/busqueda/?q=visible', **HX),
                             '/login/primer-ingreso/', fetch_redirect_response=False)

    def test_busqueda_parcial_no_expone_documentos_ocultos(self):
        self.login(self.docente)
        respuesta = self.client.get('/documentos/busqueda/?q=Evidencia', **HX)
        self.assertContains(respuesta, self.doc.titulo)
        self.assertNotContains(respuesta, self.oculto.titulo)

    def test_paginacion_conserva_filtros_y_enlaces_sin_javascript(self):
        self.login(self.decana)
        for i in range(21):
            RegistroAuditoria.objects.create(usuario=self.docente, accion='SUBIO')
        respuesta = self.client.get('/auditoria/?accion=SUBIO&page=2', **HX)
        self.assertEqual(respuesta.context['page_obj'].number, 2)
        # El catálogo de usuarios supera el tamaño de página, sin operaciones de credenciales.
        from apps.usuarios.models import Usuario
        Usuario.objects.bulk_create([Usuario(username=f'htmx_{i}', email=f'htmx_{i}@prueba.invalid',
                                   rol='DOCENTE_PLANTA', password='!') for i in range(16)])
        respuesta = self.client.get('/usuarios/gestion/?rol=DOCENTE_PLANTA&page=2', **HX)
        self.assertEqual(respuesta.context['page_obj'].number, 2)
        self.assertContains(respuesta, 'href="?rol=DOCENTE_PLANTA&amp;page=1"')
        self.assertContains(respuesta, 'hx-get="?rol=DOCENTE_PLANTA&amp;page=1"')

    def test_formularios_post_conservan_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.decana)
        respuesta = cliente.get('/usuarios/gestion/', **HX)
        self.assertContains(respuesta, 'csrfmiddlewaretoken')  # acciones por persona
        self.assertEqual(cliente.post(f'/usuarios/gestion/{self.docente.pk}/habilitar/', **HX).status_code, 403)

    def test_formulario_invalido_conserva_datos_y_conecta_los_errores(self):
        self.login(self.docente)
        respuesta = self.client.post('/documentos/subir/', {'titulo': 'Título conservado'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Título conservado')
        self.assertContains(respuesta, 'data-errores-formulario')
        self.assertContains(respuesta, 'id="id_categoria_error"')
        self.assertContains(respuesta, 'aria-describedby="id_categoria_error"')
        self.assertFalse(respuesta.context['form'].fields['factor_cna'].required)
        self.assertContains(respuesta, '<label for="id_factor_cna">Factor CNA <span class="sg-texto-2">(opcional)</span></label>', html=True)

    def test_recursos_locales_y_configuracion_sin_historial_sensible(self):
        self.login(self.docente)
        respuesta = self.client.get('/documentos/busqueda/')
        self.assertContains(respuesta, 'vendor/htmx/htmx-2.0.11.min.js')
        self.assertContains(respuesta, '"allowEval":false')
        self.assertContains(respuesta, '"historyCacheSize":0')
        self.assertContains(respuesta, 'hx-history="false"')
