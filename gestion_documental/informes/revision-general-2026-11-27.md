# Revisión general de SIGEA

Fecha: 27 de noviembre de 2026. Base revisada: `main`, commit `6c24082`, con las correcciones locales descritas abajo.

El sistema supera 142 pruebas automatizadas en PostgreSQL 18, incluidas 33 pruebas añadidas durante las revisiones funcional, de arquitectura y de interfaz. Se corrigieron fallos funcionales y de autorización; el resultado valida los escenarios cubiertos en un entorno aislado. El despliegue real necesita verificar las integraciones operativas indicadas al final.

## Arquitectura y alcance

SIGEA es un monolito Django con módulos de usuarios, documentos, versiones, permisos, notificaciones y auditoría. Las vistas delegan en servicios y las plantillas usan un sistema de diseño propio. PostgreSQL aporta índices trigram para las búsquedas. Los archivos se entregan por vistas que comprueban permisos; no se publica directamente MEDIA_ROOT.

La revisión abarca configuración, dependencias fijadas, modelos y migraciones, autenticación, recuperación, gestión de usuarios, revisión de evidencias, permisos, documentos sensibles, versionado, exportaciones, métricas, notificaciones y marcado de formularios. Las comprobaciones se hicieron con Python 3.12.14 y las versiones de `requirements.lock`, sin acceder a datos reales.

## Hallazgos corregidos

La prioridad refleja el impacto en SIGEA; los controles reforzados en servicios no implican que existiera una ruta HTTP pública que permitiera saltarse la validación previa de las vistas.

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

## Integración y documentación

Se añadió `.github/workflows/pruebas.yml` para ejecutar comprobaciones, detección de migraciones faltantes, pruebas con PostgreSQL y recopilación de estáticos en pushes a main y pull requests. La ejecución remota se consulta en la pestaña Actions del repositorio.

El README ahora apunta al repositorio SIGEA y refleja las 142 pruebas. Las dependencias conservan sus versiones; pip-audit se instaló únicamente como herramienta en el entorno local de revisión.

## Validación

| Comprobación | Resultado |
|---|---|
| Suite original | 109 pruebas correctas antes de las correcciones |
| Suite final | 142 pruebas correctas |
| Pruebas nuevas | 18 de revisión general, 12 de arquitectura y 3 de paneles y estados vacíos |
| Django check | Sin incidencias |
| Django check --deploy | Sin incidencias con DEBUG=False y una clave de prueba; se conserva el aviso W019 silenciado de forma explícita por SAMEORIGIN |
| makemigrations --check --dry-run | Sin cambios de modelos pendientes |
| migrate | Aplicado correctamente en la base temporal |
| collectstatic | Correcto en configuración de desarrollo y producción |
| pip check | Sin incompatibilidades |
| pip-audit sobre requirements.lock | 15 paquetes, ninguna vulnerabilidad conocida devuelta por PyPI en esta consulta |
| Navegador | Inicio de sesión de Decana y carga del panel, formulario de subida y gestión de usuarios; sin errores de consola observados en esas pantallas |
| Git diff --check | Sin errores de formato |

El resultado de dependencias está en `dependencias-auditoria-2026-11-27.json`. Una consulta sin vulnerabilidades conocidas no certifica ausencia de fallos ni sustituye la revisión de código.

## Aplicación de las correcciones

Hay una migración nueva: `usuarios.0008_email_unico`. Debe aplicarse a la base del entorno que reciba los cambios:

```powershell
python manage.py migrate
python manage.py collectstatic --noinput
```

La migración se detiene si encuentra correos duplicados sin distinguir mayúsculas; no elimina ni fusiona cuentas. Los duplicados deben resolverse según la identidad de sus propietarios antes de repetirla. La migración se verificó en una base aislada, no sobre la base real.

Las sesiones de recuperación abiertas antes de estos cambios tendrán que solicitar y validar un código de nuevo. Al reclasificar como sensible una evidencia, sus lectores con permisos explícitos deberán volver a pedir acceso.

## Pendientes del entorno de producción

1. **Caché compartida al usar varios procesos.** LocMem es local a cada proceso: los límites de autenticación y registro no son globales con varios workers. Configurar un backend compartido antes de escalar y comprobar el límite a través de todos los workers.
2. **Correo real.** Verificar SMTP, credenciales, remitente y entrega de invitaciones y recuperación en el dominio del despliegue. Las pruebas usan correo en memoria y la instancia de revisión usa datos ficticios.
3. **Proxy y TLS.** Revisar HTTPS, cabeceras del proxy, hosts y la detección de conexión segura para evitar bucles de redirección. Si se usa X-Accel-Redirect, su ubicación debe ser interna; MEDIA_ROOT no debe exponerse como directorio público.
4. **Archivos.** Configurar límites de cuerpo de petición en el servidor web. La extensión y firma no prueban que un PDF u Office esté libre de contenido malicioso; integrar análisis antimalware si el despliegue lo exige. [Django documenta estos límites de la validación y entrega de archivos](https://docs.djangoproject.com/en/6.1/topics/security/#user-uploaded-content).
5. **Copias y restauración.** Definir y probar una restauración conjunta de PostgreSQL y archivos, retención de auditoría, rotación de secretos y monitoreo de errores.
6. **Reglas administrativas.** Tras el refuerzo de arquitectura, documentos, versiones, solicitudes, votos y permisos son de consulta en el admin. Los roles de usuarios se validan con las reglas del servicio, los privilegios se derivan del rol y se bloquean las bajas físicas de usuarios y catálogos. Las directivas conservan el acceso administrativo a documentos sensibles y la opción de aprobar al subir, conforme a las reglas actuales del producto.
7. **Prueba de aceptación.** Falta validar con datos y volúmenes reales, SMTP real, servidor de producción y una matriz de navegadores y dispositivos. Se comprobaron visualmente los paneles de los tres roles y vistas móviles; no constituye una auditoría completa de accesibilidad ni una prueba de carga.

## Refuerzo de arquitectura

La edición de metadatos se concentra en `DocumentoService.actualizar_metadatos`: bloquea el registro durante la operación, valida los campos permitidos y el programa del docente, aplica la vuelta a revisión, revoca accesos al reclasificar, notifica e incorpora la auditoría. La vista valida el formulario y delega el cambio al servicio.

Las políticas de lectura, descarga, modificación y revisión están en `PermisoService`. El decorador deja de conceder acceso por el campo obsoleto `es_compartido`. Las búsquedas rápida y avanzada usan la misma selección de documentos visibles. Las validaciones de roles y la derivación de privilegios de usuarios se comparten entre la gestión del sistema y el admin.

Se añaden 12 pruebas de arquitectura, para un total de 139. Esta fase mantiene el stack y las dependencias existentes y no incorpora configuración de producción.

## Interfaz y limpieza

El encabezado conserva azul y blanco y presenta una acción principal según el rol, un balance de estados reales y progreso CNA con el elemento nativo progress. El inicio sin evidencias guía al docente hacia su primera subida; no muestra un factor arbitrario como el más atrasado cuando no hay aprobaciones. Los estados vacíos comparten icono, explicación y acción cuando corresponde. Se verificó la adaptación a escritorio y móvil y se añadieron tres pruebas, alcanzando las 142.

Se eliminaron el urls.py antiguo de usuarios, sin referencias activas, y tres imágenes sin uso: sas1.png, sigea_institutional_backgroundsvg.svg y sigea_logo.png. Se conservan las rutas activas, el logotipo vigente, las migraciones y los recursos de QA.

## Guías consultadas

Se consultaron las guías `security`, `forms`, `progress` y `responsive-design` de Modern Web Guidance con telemetría desactivada. La corrección del formulario conserva POST y el token CSRF dentro del elemento form. Las validaciones de seguridad permanecen en el servidor, coherentes con la [documentación de seguridad de Django](https://docs.djangoproject.com/en/6.1/topics/security/).


## Actualización del 30 de noviembre: alta institucional de cuentas

Se elimina el enlace Solicítala del acceso, la vista y plantilla de registro público y su ruta (GET y POST devuelven 404). La Decana define una contraseña inicial al crear el usuario; el servicio exige una Decana activa y habilitada, valida la política de contraseña y guarda el hash. La cuenta queda habilitada sin enviar invitación ni depender de SMTP; las credenciales se entregan personalmente. La recuperación de contraseña continúa disponible y los enlaces de invitación antiguos mantienen su vigencia original.

La suite actual contiene 147 pruebas, con cobertura de creación y acceso inmediato, rechazo de claves inválidas, autorización en vista y servicio, cierre del registro y compatibilidad de invitaciones previas.
