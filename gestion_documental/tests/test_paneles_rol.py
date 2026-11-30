"""Spec 002: panel por rol con su banner, y visibilidad de datos por rol (Zero-Trust)."""
from datetime import timedelta

from django.utils import timezone

from apps.documentos.models import Documento
from tests.factories import MediaTestCase, crear_documento, crear_programa, crear_usuario

PANEL = '/documentos/dashboard/'


class PanelesPorRolTest(MediaTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.prog = crear_programa('Ingeniería de Software')
        cls.decana = crear_usuario('DECANA', first_name='Andrea')
        cls.coord = crear_usuario('COORDINADOR')
        cls.docente = crear_usuario('DOCENTE_PLANTA', programa=cls.prog)

    def setUp(self):
        super().setUp()
        for _ in range(4):
            crear_documento(self.docente, programa=self.prog, estado='APROBADO', factor_cna='F3')
        self.viejo = crear_documento(self.docente, estado='PENDIENTE', factor_cna='F10', titulo='Informe viejo')
        Documento.objects.filter(pk=self.viejo.pk).update(fecha_modificacion=timezone.now() - timedelta(days=7))
        self.rechazado = crear_documento(self.docente, estado='RECHAZADO', titulo='Acta rechazada',
                                         comentario_rechazo='Falta la firma')

    def html(self, usuario):
        self.login(usuario)
        resp = self.client.get(PANEL)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_decana_ve_resumen_matriz_cola_y_pulso(self):
        html = self.html(self.decana)
        self.assertIn('max="205" value="4"', html)
        self.assertNotIn('class="sg-huella__col"', html)
        self.assertIn('4 / 205', html)
        self.assertIn('sg-matriz', html)
        self.assertIn('Informe viejo', html)
        self.assertIn('1 con más de 3 días', html)
        self.assertIn('Accesos denegados', html)
        self.assertIn('?factor=F3&amp;programa=', html)

    def test_coordinadora_ve_su_cola_y_tiempos(self):
        html = self.html(self.coord)
        self.assertIn('Tu cola de revisión', html)
        self.assertIn('Informe viejo', html)
        self.assertIn('7 días', html)
        self.assertIn('Tiempo de revisión', html)
        self.assertIn('sg-matriz', html)

    def test_docente_solo_ve_lo_suyo(self):
        html = self.html(self.docente)
        self.assertIn('Tus evidencias del último año', html)
        self.assertIn('sg-resumen-estados', html)
        self.assertIn('Falta la firma', html)
        self.assertIn('Subir evidencia', html)
        self.assertIn('sg-chip--codigo', html)
        for dato_de_facultad in ('/ 205', 'sg-matriz', 'Accesos denegados', 'Por revisar', 'aprobadas en la facultad'):
            with self.subTest(dato=dato_de_facultad):
                self.assertNotIn(dato_de_facultad, html)

    def test_facultad_vacia(self):
        Documento.all_objects.all().delete()
        html = self.html(self.decana)
        self.assertIn('0 / 205', html)
        self.assertIn('No hay evidencias por revisar', html)
        self.assertIn('El avance comienza con la primera evidencia', html)
        self.assertNotIn('El factor más lejos', html)

    def test_docente_sin_evidencias_tiene_una_sola_guia_para_empezar(self):
        Documento.all_objects.all().delete()
        html = self.html(self.docente)
        self.assertEqual(html.count('Subir mi primera evidencia'), 1)
        self.assertIn('Prepara tu archivo', html)
        self.assertNotIn('Todavía no tienes evidencias', html)
        self.assertNotIn('sg-huella', html)
        self.assertNotIn('Últimos avisos', html)

    def test_resumen_de_facultad_incluye_todos_los_estados(self):
        self.login(self.decana)
        respuesta = self.client.get(PANEL)
        self.assertEqual(respuesta.context['banner_estados'], {
            'total': 6, 'aprobadas': 4, 'pendientes': 1, 'rechazadas': 1,
        })

    def test_sin_aprobaciones_no_se_destaca_un_factor_arbitrario(self):
        Documento.objects.filter(estado='APROBADO').delete()
        html = self.html(self.decana)
        self.assertNotIn('El factor más lejos', html)
        self.assertIn('Las primeras evidencias están en revisión', html)

    def test_navegacion_respeta_el_rol(self):
        html = self.html(self.docente)
        for destino in ('/documentos/factores-cna/', '/auditoria/', '/usuarios/gestion/', '/documentos/aprobar/'):
            with self.subTest(destino=destino):
                self.assertNotIn(f'href="{destino}"', html)
        html = self.html(self.decana)
        for destino in ('/documentos/factores-cna/', '/auditoria/', '/usuarios/gestion/', '/documentos/aprobar/'):
            with self.subTest(destino=destino):
                self.assertIn(f'href="{destino}"', html)
