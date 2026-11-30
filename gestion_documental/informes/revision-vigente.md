# Revisión vigente de SIGEA

Actualizada el 30 de noviembre de 2026. Consolida las revisiones de septiembre y noviembre y las correcciones de arquitectura, paneles y cuentas institucionales.

## Alcance y resultado

La suite vigente contiene 156 pruebas automatizadas con PostgreSQL 18 y Python 3.12. Las comprobaciones cubren los escenarios implementados; no equivalen a una certificación de seguridad, accesibilidad o capacidad de producción. Las versiones de las dependencias se conservan fijadas en requirements.lock.

SIGEA mantiene su arquitectura de monolito modular Django y su stack. El trabajo de producción permanece pendiente; esta limpieza no añade infraestructura ni cambia las reglas del producto.

## Hallazgos funcionales y de autorización corregidos

| Prioridad | Hallazgo | Corrección |
|---|---|---|
| Alta | Una sesión con un código de recuperación ya validado podía cambiar la contraseña después del vencimiento o reutilizar la autorización desde otra sesión. El servicio aceptaba cambios sin una prueba de autorización. | Autorización firmada ligada al usuario, código y estado de su contraseña; se comprueba vigencia y uso al guardar, dentro de una transacción con bloqueo de fila. |
| Alta | Cambiar una evidencia normal a sensible conservaba permisos concedidos sin dos votos. | Se revocan los permisos anteriores y las solicitudes aprobadas requieren una nueva solicitud con votación. El cambio de metadatos es atómico. |
| Media | Un permiso de lectura concedía descarga aunque `puede_descargar` fuera falso. | Se comprueba por separado la descarga del archivo actual y de sus versiones, y se ocultan las acciones correspondientes. La vista previa sigue siendo lectura; esto no es un sistema DRM. |
| Media | Servicios de aprobación, versiones y solicitudes confiaban en validaciones realizadas exclusivamente por las vistas. La respuesta normal podía aprobar una solicitud sensible si se invocaba directamente. | Los servicios validan roles, autoría, tipo de solicitud, decisión y disponibilidad. Aprobaciones y respuestas normales se serializan con transacciones y bloqueos. La creación de documentos valida también la firma del contenido en el servicio. |
| Media | El admin permitía provocar el bloqueo global de una cuenta con intentos fallidos desde otra IP. | Admin y acceso frontal comparten límites por IP y cuenta/IP. Una IP que abusa queda frenada sin impedir el acceso desde otra. |
| Media | El admin de usuarios usaba ModelAdmin genérico para el campo de contraseña. | Se usa UserAdmin con los formularios de Unfold para crear hashes y cambiar contraseñas correctamente. Los tokens continúan excluidos. |
| Alta funcional | La exportación de factores CNA a Excel llamaba a un método inexistente. | Se implementó un XLSX real con los doce factores, totales y porcentajes. |
| Media | El PDF de auditoría interpretaba nombres y descripciones como marcado de ReportLab. Entradas con etiquetas podían romper la exportación o introducir contenido interpretado. | Se escapan los valores antes de construir los párrafos. |
| Alta funcional | Faltaba cerrar la etiqueta de apertura del formulario de solicitud de acceso; el navegador podía interpretar el input CSRF como atributos del formulario. | Se corrigió el HTML y se añadió una prueba que analiza el formulario renderizado y envía una solicitud con verificación CSRF activada. |
| Media | El correo usado para autenticar usuarios no tenía unicidad en base de datos y las comparaciones variaban con las mayúsculas. | Restricción única sobre Lower(email), normalización al crear cuentas y búsquedas de autenticación y recuperación sin distinguir mayúsculas. Los correos vacíos quedan excluidos para conservar compatibilidad con cuentas administrativas sin correo. |
| Baja | Un filtro de programa no numérico en gestión de usuarios generaba un error 500. | Se ignoran identificadores no numéricos. |
| Media funcional | Editar una evidencia aprobada podía devolverla a revisión sin invalidar métricas ni avisar a la revisora. | La edición invalida la caché estadística y notifica cuando vuelve a revisión. |
| Baja funcional | La bandeja completa de revisión priorizaba los documentos recientes y calculaba el día en UTC. | Orden por antigüedad con desempate estable y límites diarios en la zona local configurada. |

## Controles consolidados de las revisiones anteriores

| Área | Control y evidencia mantenidos |
|---|---|
| Búsqueda y notificaciones | Escape de contenido y resaltado mediante nodos de texto y mark; pruebas de búsqueda y pantallas. |
| Sesiones y roles | Cierre de sesiones de cuentas suspendidas, límites de autenticación por IP, protección de cambios de rol y privilegios derivados del rol. |
| Archivos y versiones | Firma y tamaño validados, vista previa PDF y descargas protegidas; nueva versión vigente con conservación del original y bloqueo de numeración. |
| Auditoría | Registro de acciones, IP validada según proxies confiables y consulta sin edición ni borrado en el admin. |
| Solicitudes sensibles | Dos votos favorables, un rechazo deniega, sin voto propio del solicitante y con control de votos repetidos. |
| Exportaciones | Excel CNA implementado, saneado de celdas de auditoría y escape de datos en PDF. |
| Navegación | Redirecciones limitadas a destinos internos permitidos y páginas de error sin detalles técnicos. |
| Recursos y configuración | Fuentes e iconos locales, CSP en las páginas de la aplicación, secretos por entorno y archivos subidos fuera del repositorio. |

Los hallazgos individuales y resultados históricos permanecen en el historial de Git anterior a esta consolidación. Este documento describe el estado vigente y evita arrastrar recomendaciones que quedaron sustituidas por correcciones posteriores.

## Arquitectura e interfaz

DocumentoService.actualizar_metadatos valida los campos y permisos, realiza los cambios de revisión y acceso sensible de forma atómica, notifica, audita e invalida métricas. PermisoService comparte las políticas de lectura, descarga, modificación y revisión. Las búsquedas usan una selección común de documentos visibles.

Documentos, versiones, solicitudes, votos y permisos se consultan en el admin; sus operaciones de negocio pasan por servicios. La gestión de usuarios comparte validaciones de roles y evita bajas físicas de usuarios y catálogos.

El panel mantiene azul y blanco, acción principal por rol, balance de estados y progreso CNA etiquetado. Los estados vacíos orientan hacia la primera acción. Los tres roles y vistas móviles se revisaron visualmente; el detalle está en la [guía de diseño](../documentacion/guia_diseno.md).

## Cuentas y primer ingreso

El registro público está cerrado. La Decana define correo, rol, programa y contraseña inicial; entrega personalmente las credenciales. La cuenta queda habilitada y debe sustituir la contraseña inicial antes de utilizar cualquier módulo, incluido el admin. La nueva contraseña debe ser distinta y cumplir la política vigente.

El cambio mantiene la sesión actual, invalida otras sesiones y limpia los códigos de recuperación. La auditoría registra la acción sin contraseñas. La recuperación verificada por correo puede completar la sustitución de la inicial. Las invitaciones emitidas antes de este flujo conservan su vigencia original.

## Validación

| Comprobación | Evidencia |
|---|---|
| Suite automática | 156 pruebas correctas; incluye autorización, recuperación, versiones, exportación, paneles y primer ingreso. |
| Django check | Sin incidencias. |
| Migraciones | Sin cambios de modelos pendientes; 0008_email_unico y 0009_contrasena_inicial aplicadas localmente. |
| Estáticos y dependencias | collectstatic correcto y pip check sin incompatibilidades. |
| Dependencias conocidas | La consulta del 27 de noviembre devolvió 15 paquetes sin vulnerabilidades conocidas; [resultado JSON](dependencias-auditoria-2026-11-27.json). No se presenta como una consulta nueva. |
| Formato | git diff --check sin errores. |

GitHub Actions tiene configurado el flujo [pruebas.yml](../../.github/workflows/pruebas.yml) para comprobar dependencias, Django, migraciones faltantes, pruebas y estáticos con PostgreSQL en pushes a main y pull requests. Su resultado remoto debe consultarse en Actions; las comprobaciones anteriores describen la validación local.

## Actualización de un entorno

```powershell
python manage.py migrate
python manage.py collectstatic --noinput
```

La migración 0008_email_unico se detiene ante correos duplicados sin distinguir mayúsculas; resolver las identidades antes de repetirla, sin borrar ni fusionar cuentas automáticamente. La 0009_contrasena_inicial marca las cuentas existentes con contraseña utilizable que nunca iniciaron sesión; las nuevas altas de la Decana y del admin se marcan desde su creación.

## Pendientes y límites vigentes

1. Configurar caché compartida antes de usar varios procesos: LocMem no comparte límites de intentos entre workers.
2. Verificar SMTP, remitente y entrega real de recuperación; la creación institucional de cuentas ya no depende de correo.
3. Configurar hosts, HTTPS y proxies. MEDIA_ROOT no debe ser público; X-Accel-Redirect requiere una ubicación interna.
4. Definir límites de peticiones y, si corresponde al despliegue, análisis antimalware. Validar extensión y firma no garantiza que el contenido de un archivo sea inocuo.
5. Probar copias y restauración conjunta de base de datos y archivos, rotación de secretos y seguimiento de errores.
6. Validar aceptación con volúmenes y dispositivos reales. Falta una prueba de carga y una auditoría completa de accesibilidad.
7. Mantener visibles las decisiones actuales del producto: las directivas conservan acceso administrativo a sensibles y pueden aprobar al subir; los títulos pueden permitir descubrir evidencias para solicitar acceso. Cambiar estas reglas requiere una decisión funcional.
8. La CSP excluye el admin Unfold y permite estilos en línea para variables de gráficos. La vista previa PDF usa SAMEORIGIN y mantiene el aviso W019 documentado y silenciado.

## Limpieza del repositorio

Se retiran herramientas de planificación, propuestas visuales, prompts locales, documentación duplicada e informes históricos sustituidos. Se conservan cuatro documentos principales: README, manual técnico, guía de diseño e informe vigente; el resultado de dependencias queda como evidencia complementaria. Se preservan código, migraciones, pruebas, scripts de QA, licencias, hoja SUS, configuración de GitHub y recursos activos. Las instrucciones de QA y SUS se integran en el manual.

### Código sin uso y duplicación

Se retiraron 16 funciones o métodos sin referencias en el código, plantillas, pruebas o scripts del repositorio y el formulario TokenForm, que no intervenía en la recuperación activa. Incluyen estadísticas antiguas de directivas sustituidas por MetricasService, el generador CSV sin ruta de exportación, consultas auxiliares de usuarios y permisos y utilidades de archivos reemplazadas por los controles vigentes. Las exportaciones Excel/PDF y los permisos activos permanecen.

Se comparte el mensaje de error genérico entre las cuatro aplicaciones que lo repetían. Las cuatro ramas de recuperación que invalidaban la autorización usan una sola función para limpiar las mismas claves de sesión. Se eliminaron imports sin uso.

El script test_templates.py imprimía errores de compilación sin hacer fallar la suite y modificaba el entorno al importarse. Su comprobación se integra con aserciones en la prueba existente de plantillas; el script se elimina y la suite conserva sus 156 casos. El análisis estático se contrastó con las rutas activas y la carga automática de Django: no se eliminaron clases de admin, validadores, migraciones ni recursos solo por carecer de una llamada directa.
