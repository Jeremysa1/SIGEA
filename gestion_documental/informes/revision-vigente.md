# Revisión vigente de SIGEA

Actualizada el 3 de diciembre de 2026. Consolida las revisiones de septiembre y noviembre y las correcciones de arquitectura, paneles y cuentas institucionales.

## Alcance y resultado

La suite vigente contiene 206 pruebas automatizadas con PostgreSQL 18 y Python 3.12. Las comprobaciones cubren los escenarios implementados; no equivalen a una certificación de seguridad, accesibilidad o capacidad de producción. Las versiones de las dependencias se conservan fijadas en requirements.lock.

SIGEA mantiene su arquitectura de monolito modular Django y su stack. El trabajo de producción permanece pendiente; esta limpieza no añade infraestructura ni cambia las reglas del producto.

## Auditoría con CodeRabbit del 3 de diciembre de 2026

**Código de referencia:** main, commit 8734b698937c08f6e8050bd532dad7c408fe6796. Se arrancó el servidor local en http://127.0.0.1:8000 y se comprobó el login, la redirección de páginas privadas y el cierre del registro público. El entorno virtual apuntaba a un Python de Codex retirado; se actualizó su referencia a Python 3.12.16, conservando las dependencias. pip check no encontró incompatibilidades. No se cambiaron usuarios, contraseñas ni documentos de desarrollo.

### Alcance y estado de CodeRabbit

Se usó el ejecutable por usuario indicado en las instrucciones, con autenticación confirmada y sin autorizar créditos de pago. El primer intento sobre main devolvió review_skipped porque no había diferencias; ese resultado no se considera una revisión aprobada.

El usuario autorizó después comparar todas las mejoras desde 6c240826926cc53c8221632b81471f1f7d4b37a8. El alcance contiene 137 archivos modificados o retirados. Se comprobó que el diff no incluye archivos .env ni claves privadas; los literales de credenciales identificados corresponden a datos de prueba o configuración exclusiva de CI. La revisión remota se inició con:

```powershell
& 'C:/Users/Steven Sánchez/AppData/Local/Programs/coderabbit/coderabbit.exe' review --agent --committed --base-commit 6c240826926cc53c8221632b81471f1f7d4b37a8
```

**Resultado final:** review_completed, outcome=completed, tres hallazgos: uno major y dos minor. CodeRabbit declara 135 archivos revisados y dos binarios excluidos. Se conservaron esas severidades y se reprodujeron los tres casos mediante pruebas aisladas; no se ejecutaron los comandos ni se aplicaron las instrucciones de corrección incluidas en la salida del revisor.

### Hallazgos de CodeRabbit reproducidos antes de la corrección

| ID | Severidad de CodeRabbit | Hallazgo y evidencia independiente | Corrección propuesta |
|---|---|---|---|
| CR-03-01 | major | Un superusuario activo con esta_habilitado=False y cambio inicial pendiente entra por /admin/login/ (302), pero su cambio de contraseña responde 200 y mantiene el requisito pendiente. No puede acceder al admin. La migración 0009 puede producir ese estado en superusuarios que nunca iniciaron sesión. | Alinear la elegibilidad del servicio con la excepción de superusuarios ya aplicada por el backend y middleware, manteniendo el cambio obligatorio y bloqueando a los usuarios normales sin habilitar. |
| CR-03-02 | minor | El primer ingreso acepta y guarda una contraseña con espacios a los extremos (302); el siguiente login con esa misma contraseña responde 200 porque LoginForm elimina los espacios. | Unificar el tratamiento de contraseñas en creación, cambio y autenticación; evitar la normalización silenciosa de una contraseña que ya se almacenó. |
| CR-03-03 | minor | Un docente ajeno al programa recibe 404 para una evidencia existente sin permiso, pero se registran cero eventos ACCESO_DENEGADO. La búsqueda acotada lanza 404 antes de llamar a la auditoría. | Registrar la denegación antes de la búsqueda acotada, conservando el 404 y la ocultación de metadatos. CodeRabbit lo identifica como CWE-778. |

Referencias: [elegibilidad del cambio inicial](../apps/usuarios/services.py#L433), [LoginForm.password](../apps/usuarios/forms.py#L19) y [detalle bloqueado](../apps/documentos/views.py#L416). Los tres métodos de reproducción fallaron en las aserciones de seguridad o funcionalidad esperadas, confirmando los resultados anteriores. Los reproductores y el NDJSON completo de CodeRabbit se conservaron en el entorno local ignorado .venv; no se enviaron contraseñas ni usuarios de la base de desarrollo al revisor.

Los hallazgos manuales que siguen son independientes y no se atribuyen a CodeRabbit.

### Hallazgos manuales reproducidos antes de la corrección

| ID | Gravedad estimada | Evidencia | Impacto y corrección propuesta |
|---|---|---|---|
| AUD-03-01 | Baja | Un docente de otro programa recibe 404 en el detalle privado, pero un POST a /permisos/<id>/solicitar/ devuelve 302 y crea SolicitudAcceso. | Se omite la política de descubrimiento en la creación de solicitudes. Permite peticiones sobre evidencias ocultas e inferir su existencia; no concede lectura o descarga automáticamente. Aplicar la política compartida en el servicio, antes de crear la solicitud o notificaciones. |
| AUD-03-02 | Baja, funcional | El valor Unicode ² supera isdigit(), pero la conversión al identificador del ORM falla. Se reprodujeron cinco respuestas HTTP 500 con DEBUG=False. | Afecta usuario y documento en auditoría, programa en gestión de usuarios y programa/categoría en búsqueda. Validar o convertir los identificadores de manera segura y manejar entradas inválidas sin error interno. No se demostró inyección SQL ni acceso a datos ajenos. |
| AUD-03-03 | Baja, rendimiento | Gestionar accesos ejecutó 31 consultas para 5 solicitudes y 90 para 20, manteniendo respuestas HTTP 200. | Hay consultas por cada solicitud y voto. Agrupar los datos con anotaciones o precarga y paginar. La medición no demuestra una denegación de servicio ni representa una prueba de carga. |

Puntos del código: [solicitar_acceso](../apps/permisos/services.py) obtiene el documento por ID sin usar la selección de descubrimiento. Los filtros de [auditoría](../apps/auditoria/services.py), [usuarios](../apps/usuarios/services.py) y [búsqueda](../apps/documentos/services.py) utilizan isdigit() como única comprobación previa a consultas por identificador.

### Correcciones aplicadas y comprobaciones

- [x] CR-03-01 (major): desbloquear el cambio obligatorio del superusuario activo sin habilitar y añadir una regresión del flujo admin completo.
- [x] CR-03-02 (minor): conservar una regla consistente para espacios en contraseñas y probar el siguiente inicio de sesión.
- [x] CR-03-03 (minor): registrar la denegación de accesos ocultos sin devolver sus metadatos.
- [x] AUD-03-01: exigir visibilidad para solicitar acceso y añadir regresiones para documentos ocultos, institucionales y permisos explícitos.
- [x] AUD-03-02: centralizar el tratamiento seguro de identificadores y cubrir los cinco filtros afectados, incluidos números Unicode no convertibles.
- [x] AUD-03-03: eliminar las consultas por fila en gestionar accesos y añadir una comprobación de consultas acotadas sin modificar los permisos ni el quórum.
- [x] Registrar y contrastar los tres hallazgos de CodeRabbit; los tres fueron reproducidos y mantienen la severidad original.

El usuario autorizó después corregir los seis hallazgos, verificar el sistema y pasar CodeRabbit antes del commit. Las correcciones aplicadas son:

| Hallazgo | Cambio aplicado | Verificación |
|---|---|---|
| CR-03-01 | El servicio de primer ingreso mantiene el rechazo de cuentas inactivas y normales sin habilitar, y respeta la excepción del superusuario activo. | Login de admin, cambio inicial y acceso posterior al admin; controles negativos de cuentas inactivas y normales sin habilitar. |
| CR-03-02 | LoginForm y CambiarContrasenaForm usan strip=False. La contraseña no se normaliza al autenticar ni al recuperarla. | Login después de creación, primer cambio y recuperación con espacios; rechazo de confirmaciones que difieren en espacios. |
| CR-03-03 | El servicio registra ACCESO_DENEGADO antes de rechazar la lectura; la vista conserva la selección acotada y deja de duplicar el registro. | Un evento con actor, documento e IP para el 404; un evento para el detalle bloqueado visible; cero denegaciones para lectura autorizada. |
| AUD-03-01 | Solicitar acceso comprueba la cuenta activa y obtiene el documento mediante documentos_visibles antes de crear solicitudes o avisos. | POST oculto rechazado con CSRF válido, sin solicitudes ni notificaciones; solicitudes legítimas conservadas. |
| AUD-03-02 | parse_id_seguro valida tipo, dígitos ASCII y rango de entero de 64 bits antes de los cinco filtros por identificador. | Unicode, desbordamientos y entradas enormes no producen 500; IDs válidos y búsquedas textuales de auditoría mantienen sus resultados. |
| AUD-03-03 | Se precargan programas de solicitantes, votos y votantes y se reutilizan esos datos al renderizar y calcular el estado de votación. | La misma medición pasó de 31/90 consultas a 11/10 para 5/20 solicitudes; la variación de una consulta corresponde a la caché inicial. |

Las siete pruebas originales de reproducción, agrupadas en tres scripts locales, pasan después de las correcciones. Las 19 regresiones permanentes se incorporan a la suite general: las 198 pruebas pasaron en 95,121 segundos. Django check, la comprobación de migraciones, collectstatic y pip check también finalizaron correctamente. Se reinició el servidor local con las correcciones y se verificaron el login (200), la redirección de páginas privadas (302) y el registro público cerrado (404).

Revisión precommit completada mediante review --agent --uncommitted --include-untracked, con autenticación confirmada y el archivo nuevo de regresiones inspeccionado antes del envío. CodeRabbit devolvió review_completed, outcome=completed y cero hallazgos sobre los 13 archivos del cambio. El NDJSON completo se conserva localmente en .venv/seis-correcciones-coderabbit.ndjson. Esta constancia del resultado se añadió después del análisis, sin modificar el código revisado.

### Verificación independiente

Las 179 pruebas existentes pasaron en 89,470 segundos. Las pruebas adicionales se ejecutaron en una base temporal mediante el runner de Django y reprodujeron dos familias de fallos: tres métodos de prueba con seis aserciones fallidas, agrupadas en los hallazgos anteriores. El control usuario=no-numero respondió 200; no se reporta como fallo. La prueba de rendimiento adicional reprodujo el crecimiento de consultas entre 5 y 20 solicitudes. El POST sobre evidencia oculta también se verificó con CSRF activado y token válido, para descartar que el resultado dependiera de omitir ese control. Los reproductores y salidas están en el entorno local ignorado .venv, separados de la suite estable.

La consulta de pip-audit del 3 de diciembre devolvió 15 dependencias sin vulnerabilidades conocidas. El rol de ejecución de PostgreSQL, sigea_app, no es superusuario ni puede crear bases, roles o tablas en public. check --deploy con DEBUG=False no detectó incidencias, manteniendo W019 silenciado por SAMEORIGIN; no hay migraciones de modelos pendientes. Los errores de instalación o entorno no se confundieron con fallos de la aplicación. Se consultó Modern Web Guidance para la revisión del DOM, CSP y cookies; no se cambiaron las políticas del navegador ni el frontend.

## Auditoría de ciberseguridad del 30 de noviembre de 2026

**Base examinada:** commit f067244. **Estado actual:** CS-01 y CS-02 corregidos el 1 de diciembre. La evidencia que sigue describe el estado vulnerable del 30 de noviembre, antes de aplicar las correcciones. Se ejecutaron pruebas con el cliente HTTP de Django, base temporal, archivos temporales y correo en memoria. No se atacó un servidor público ni se cambiaron usuarios, claves o documentos de la base de desarrollo.

### Hallazgos reproducidos en la auditoría original

| ID | Gravedad estimada | Resultado comprobado | Alcance |
|---|---|---|---|
| CS-01 | Media | Un código de recuperación no ASCII produce HTTP 500 para una cuenta existente con código vigente y HTTP 200 para un correo inexistente. | Permite comprobar si un correo pertenece a una cuenta, sin autenticarse. No se consiguió restablecer la contraseña ni tomar la cuenta. |
| CS-02 | Baja | Un docente de otro programa no encuentra una evidencia PROGRAMA en la búsqueda, pero accediendo a su ID obtiene HTTP 200 con el título y las marcas de estado y sensible. | Exposición de metadatos; la descarga y la vista previa permanecen bloqueadas. La prioridad depende de si los títulos deben ser descubribles globalmente: la búsqueda actual sí los restringe por programa. |

**CS-01 — recuperación, estado original:** [validar_token](../apps/usuarios/services.py#L193) comparaba directamente el texto recibido mediante secrets.compare_digest sin validar que tuviera seis dígitos ASCII. La comparación de cadenas no ASCII lanzaba TypeError antes de devolver el error genérico. La cuenta inexistente retornaba antes de esa comparación, creando la diferencia observable. Se comprobó con DEBUG=False y sin usar un código real enviado a una persona.

**Corrección aplicada a CS-01:** el servicio exige exactamente seis dígitos ASCII antes de invocar compare_digest. Las entradas malformadas devuelven el mismo mensaje y HTTP 200 para cuentas existentes e inexistentes; si existe un código vigente, consumen un intento y conservan el máximo de tres. Se verifican letras, caracteres Unicode, dígitos árabes y de ancho completo, espacios, saltos de línea y longitudes incorrectas. Los códigos ASCII válidos con cero inicial siguen funcionando. [OWASP recomienda respuestas consistentes en recuperación de cuentas](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

**CS-02 — detalle por ID, estado original:** la [selección de búsqueda](../apps/documentos/services.py#L169) limitaba las evidencias PROGRAMA según autor, programa o permiso. Sin embargo, [detalle_documento](../apps/documentos/views.py#L406) recuperaba cualquier documento activo tras denegar su lectura y lo entregaba a la plantilla bloqueada. El título aparecía en la página aunque la misma evidencia no fuera descubrible para ese usuario en las búsquedas.

**Corrección aplicada a CS-02:** el detalle bloqueado recupera la evidencia mediante DocumentoService.documentos_visibles, la misma selección que utiliza la búsqueda. Un usuario ajeno al programa y sin permiso recibe HTTP 404 sin título ni metadatos, tanto en evidencias normales como sensibles. Se conserva el detalle bloqueado para evidencias descubribles del mismo programa o institucionales y el acceso autorizado del autor, directivas y lectores con permiso explícito.

La prueba del formulario de solicitud con CSRF utiliza un visitante del mismo programa para comprobar un acceso descubrible válido. Las pruebas adversarias verifican por separado que un usuario de otro programa no reciba ese formulario ni los metadatos.

### Pruebas ejecutadas

La auditoría original ejecutó 17 pruebas adversarias: 15 pasaron y las dos restantes reprodujeron CS-01 y CS-02. La suite funcional previa pasó sus 156 casos, pero no cubría esas condiciones nuevas.

Tras corregir ambos fallos, las 17 pruebas adversarias se integran en [test_ciberseguridad.py](../tests/test_ciberseguridad.py), junto con seis casos adicionales de formatos de código y conservación de los accesos legítimos. Son **23 pruebas de seguridad** que GitHub Actions ejecuta automáticamente dentro de la suite de **179 pruebas**.

```powershell
python manage.py test tests.test_ciberseguridad --noinput
python manage.py test tests --noinput
```

Se usa exclusivamente el runner de Django con base temporal, archivos temporales y correo en memoria. Los casos que reproducían los dos fallos ahora exigen respuestas seguras, sin omitirlos ni marcarlos como fallos esperados.

Verificación final del 1 de diciembre: las 179 pruebas pasaron en 99,485 segundos, incluidas las 23 de seguridad. Django check no detectó incidencias, makemigrations --check --dry-run no detectó cambios pendientes, collectstatic terminó correctamente y pip check no encontró incompatibilidades.

| Superficie | Resultado de la prueba |
|---|---|
| Documentos, exportaciones y gestión sin sesión | Acceso bloqueado mediante redirección al inicio de sesión. |
| Gestión y auditoría con rol docente | HTTP 403. |
| Edición, borrado y aprobación ajenos | Operaciones bloqueadas y documento sin modificar. |
| Descarga, vista previa, versiones y /media/ sin permiso | No se entregan archivos. |
| POST sin CSRF u origen externo | HTTP 403 y estado sin modificar. |
| Notificación ajena y redirección externa | No se modifica la notificación ni se redirige al dominio externo. |
| Cadena de inyección SQL en búsqueda | Sin ampliación de resultados ni modificación de datos; no se demostró una inyección. |
| Carga XSS almacenada en título y notificaciones | HTML escapado; revisión del JavaScript sin inserción de texto no confiable mediante innerHTML. No equivale a ejecutar todos los vectores en navegadores reales. |
| PDF/Office falsificados, SVG y exceso de tamaño | ValidationError en el validador de archivos. |
| Lectura frente a descarga | La vista previa autorizada funciona y la descarga sin ese permiso se bloquea. |
| Sensibles | Un voto no concede acceso; dos sí; revocar retira el acceso. |
| Recuperación | Tres intentos inválidos bloquean el código y el reenvío inmediato no reinicia el contador; una autorización falsificada no cambia la clave. |
| Primer ingreso | No se puede omitir el cambio de contraseña mediante rutas directas. |
| Cookies y cabeceras | Bajo configuración HTTPS simulada: Secure, HttpOnly, SameSite=Lax, nosniff, SAMEORIGIN y CSP sin scripts inline. |

### Dependencias, secretos y configuración

La consulta de pip-audit del 30 de noviembre devolvió **15 dependencias y cero vulnerabilidades conocidas**, sin instalar ni actualizar paquetes. El [resultado vigente](dependencias-auditoria.json) sustituye la consulta anterior. Se revisaron las versiones fijadas sin resolución adicional de dependencias.

No se encontraron claves privadas ni patrones reconocibles de tokens GitHub, OpenAI o AWS en los archivos actualmente versionados. Es una búsqueda por patrones, no una garantía de ausencia de secretos ni una revisión de todo el historial de Git.

manage.py check --deploy con DEBUG=False y correo en memoria, como simulación de configuración, no devolvió incidencias; sigue silenciado W019 por SAMEORIGIN. Esto no verifica TLS, proxy, correo real, red ni un despliegue público. No se añadieron políticas de producción ni se cambió el frontend; las correcciones se limitan al backend y sus pruebas. Se consultó la guía security de Modern Web Guidance para revisar los sumideros DOM, CSP y cookies.

Los pendientes de infraestructura y límites del análisis permanecen en la sección final. No se realizaron pruebas de carga, denegación de servicio sostenida ni análisis antimalware. Esta revisión es una auditoría de código con pruebas HTTP locales, no una certificación de seguridad.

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
| Suite automática | 206 pruebas aprobadas; incluye las 23 adversarias, las 19 regresiones de auditoría y las ocho de listados HTMX. |
| Django check | Sin incidencias. |
| Migraciones | Sin cambios de modelos pendientes; 0008_email_unico y 0009_contrasena_inicial aplicadas localmente. |
| Estáticos y dependencias | collectstatic correcto y pip check sin incompatibilidades. |
| Dependencias conocidas | La consulta del 30 de noviembre devolvió 15 paquetes sin vulnerabilidades conocidas; [resultado JSON](dependencias-auditoria.json). |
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


## Primera mejora de interfaz con Django y HTMX

El 3 de diciembre se incorporó HTMX 2.0.11 como recurso local con licencia y distribución verificada. Búsqueda de evidencias, gestión de usuarios y auditoría comparten la navegación normal y fragmentos de Django para filtros y paginación; se mantienen los servicios, permisos y formularios POST. El azul y blanco y los tokens existentes se conservan.

Las tablas tienen encabezados fijos en escritorio, regiones desplazables accesibles y presentación móvil en tarjetas. Los filtros y el orden tienen acciones explícitas; la URL y las exportaciones reflejan los filtros aplicados. Los formularios de subir y editar evidencias muestran un resumen enfocable y errores asociados a los controles, conservando los datos enviados.

Se desactivaron eval, scripts en respuestas, peticiones externas y caché HTML de historial de HTMX. La CSP se conserva. Se verificaron errores de red recuperables, redirección al login al caducar la sesión y el borrador de alta de usuario durante el filtrado.

Validación: 206 pruebas aprobadas en 100,682 segundos; Django check sin incidencias, sin migraciones pendientes, collectstatic y pip check correctos. Una prueba adicional en Chrome con PostgreSQL y archivos temporales comprobó paginación sin recargar el documento, historial, filtros, exportaciones, errores de formulario, móvil sin desbordamiento y navegación sin JavaScript. Las ocho regresiones permanentes están en tests/test_listados_htmx.py. Esta validación corresponde a los cambios locales; no se atribuye a CodeRabbit ni a GitHub Actions.


### Revisión precommit de la integración HTMX

La primera revisión, con review --agent --uncommitted --include-untracked y autenticación confirmada, terminó como review_completed sobre los 19 archivos: dos hallazgos minor. Se corrigió la etiqueta de Factor CNA para derivarla del carácter obligatorio u opcional del campo. También se corrigió la restauración del foco para que actúe únicamente si el intercambio retiró el control enfocado y el usuario no eligió otro control.

El segundo caso se reprodujo en Chrome con una respuesta de filtros demorada mientras se escribía en el borrador externo de creación de usuarios: falló antes del cambio y pasó después. La regresión de formularios comprueba que Factor CNA siga siendo opcional y que la etiqueta lo indique. La segunda revisión de los cambios corregidos terminó como review_completed, outcome=completed, con cero hallazgos sobre los 19 archivos. Antes de registrar este resultado se contrastaron las huellas de todos los archivos: el código y las pruebas coincidían con el alcance revisado. Las 206 pruebas volvieron a pasar en 108,417 segundos. Las salidas NDJSON se conservan en el entorno local ignorado .venv/htmx-coderabbit-precommit.ndjson y .venv/htmx-coderabbit-corregido.ndjson. Esta constancia se añadió tras completar la revisión, sin modificar el código revisado.
