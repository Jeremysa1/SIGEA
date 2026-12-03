# Guía de diseño de SIGEA

Actualizada el 3 de diciembre de 2026.

## Identidad y recursos

SIGEA mantiene el azul institucional y el blanco. El azul principal es #142a59; las superficies son blancas o azul claro. Los colores de estado complementan la marca y siempre se acompañan de texto o icono.

Los valores vigentes están en [tokens.css](../static/css/sigea/tokens.css); esta guía evita duplicarlos. La tipografía Public Sans y el sprite Lucide se sirven localmente, sin CDN. El logotipo utilizado es [sigea_logo_p2.png](../static/img/sigea_logo_p2.png).

## Organización

[main.css](../static/css/sigea/main.css) organiza las capas de tokens, base, componentes, gráficos, navegación y páginas. Las clases compartidas usan el prefijo sg-. Las plantillas reutilizables están en templates/componentes/ y la estructura general en templates/base.html.

Usar los tokens y componentes existentes antes de añadir variantes. Mantener los textos del producto en español y las fechas en America/Bogota.

## Paneles y estados vacíos

El encabezado combina una superficie azul con una tarjeta blanca de balance. Presenta saludo, rol, siguiente paso y una acción principal según el trabajo pendiente. Los contadores distinguen aprobadas, en revisión y por corregir. Las directivas ven el avance CNA mediante progress nativo etiquetado; los doce factores permanecen en la matriz.

El encabezado pasa de dos columnas a una según el espacio disponible. Sin aprobaciones no se elige arbitrariamente un factor como el más atrasado. Sin evidencias, el docente recibe una guía de tres pasos y la acción Subir mi primera evidencia.

Los estados vacíos tienen icono, título breve, explicación y una acción útil cuando corresponde. Evitar repetir varias tarjetas sin contenido o mensajes que no indiquen cómo continuar.

## Avance CNA

Expresar el avance como cantidad frente a meta. Usar la misma gradación en factores, matriz y barras:

| Cumplimiento | Grado |
|---|---|
| 0 % | Sin evidencia |
| Mayor de 0 y menor de 60 % | No se cumple |
| 60 a menos de 70 % | Insatisfactorio |
| 70 a menos de 80 % | Aceptable |
| 80 a menos de 90 % | Alto grado |
| Desde 90 % | Pleno |

Los estados de revisión y el grado CNA representan datos diferentes. El progreso CNA cuenta evidencias aprobadas con factor asignado.

## Componentes e interacción

- Botones: texto que describa la acción; reservar el énfasis principal para el siguiente paso.
- Formularios: etiquetas visibles, ayudas y errores asociados, POST con CSRF y validación en el servidor. Las contraseñas nuevas usan new-password y permiten pegado y visualización mediante un botón accesible.
- Tablas: encabezados semánticos, cifras alineadas y adaptación móvil mediante los componentes actuales.
- Navegación: riel azul en escritorio, barra inferior en móvil y página actual identificable.
- Estados: combinar color, texto e icono; no usar únicamente el color para comunicar resultados.
- Tipografía y espaciado: usar los tokens; texto mínimo de 12 px y áreas táctiles de al menos 44 px según el sistema existente.
- Accesibilidad: conservar foco visible, navegación por teclado, etiquetas de progreso y respeto a prefers-reduced-motion y colores forzados.

## Verificación

La suite [test_reglas_diseno.py](../tests/test_reglas_diseno.py) comprueba restricciones de plantillas y CSS. Los paneles se cubren en [test_paneles_rol.py](../tests/test_paneles_rol.py). Complementar las pruebas con revisión visual de escritorio y móvil cuando cambie la interfaz.


## Tablas, filtros y formularios con HTMX

Los listados de búsqueda, usuarios y auditoría actualizan sus filtros y páginas sin recargar el shell. Usan los mismos tokens azules y superficies blancas. El encabezado de tabla permanece visible dentro del área desplazable en escritorio; en móvil se conserva la presentación en tarjetas con etiquetas. Las regiones desplazables tienen nombre y acceso por teclado, y las filas resaltan al contener el foco.

Los filtros y el orden se aplican con botones explícitos. Se muestra un resumen de resultados y un indicador de actualización; los cambios se anuncian sin leer toda la tabla. Un fallo de red conserva la lista anterior e indica cómo volver a intentar. Los enlaces y formularios GET siguen funcionando sin JavaScript.

Subir y editar evidencias muestran campos obligatorios, resumen de errores enfocable con enlaces y referencias de error asociadas a los controles. Se conservan los valores enviados; el archivo debe seleccionarse nuevamente tras un error, como requiere el navegador. La validación del servidor, las confirmaciones y CSRF se mantienen. Se consultó Modern Web Guidance para tablas adaptables, formularios y accesibilidad.
