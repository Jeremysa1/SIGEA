# Documentación Técnica: SIGEA

## 1. Descripción General del Sistema
**Nombre:** SIGEA
**Propósito:** Plataforma institucional para la gestión, acreditación y control de documentos universitarios. Permite la centralización de evidencias para procesos de calidad académica (CNA), con flujos estrictos de aprobación y control de acceso granular.
**Contexto de Uso:** Facultades universitarias que requieren organizar documentación por programas académicos, factores de acreditación y roles de responsabilidad.

### Stack Tecnológico
- **Framework Principal:** Django 6.1 (versiones fijadas en requirements.lock)
- **Lenguaje:** Python 3.12
- **Base de Datos:** PostgreSQL
- **Frontend:** plantillas Django + sistema de diseño SIGEA (`static/css/sigea/`, CSS propio por capas) + iconos Lucide en sprite local + JavaScript propio (`static/js/sigea.js`) y HTMX 2.0.11 local
- **Dependencias Clave:**
  - `psycopg2-binary`: Driver para PostgreSQL.
  - `python-dotenv`: Gestión de variables de entorno.
  - `Pillow`: Procesamiento de imágenes (fotos de perfil).
  - `django-widget-tweaks`: Mejora de renderizado de formularios.

---

## 2. Arquitectura del Sistema
El sistema sigue el patrón **MVT (Model-View-Template)** de Django, reforzado con una **Capa de Servicios (Service Layer)** para desacoplar la lógica de negocio de las vistas.

### Estructura de Carpetas
- `config/`: Configuración global del proyecto (settings, urls, wsgi).
- `apps/`: Contiene las aplicaciones modulares del sistema.
  - `usuarios/`: Gestión de identidades, roles y perfiles.
  - `documentos/`: Núcleo de gestión de archivos y categorías.
  - `permisos/`: Sistema Zero-Trust y solicitudes de acceso.
  - `versiones/`: Historial de cambios y versionado de archivos.
  - `auditoria/`: Logs de actividad y trazabilidad.
  - `notificaciones/`: Alertas internas para usuarios.
- `core/`: Utilidades transversales (decoradores, servicios de almacenamiento).
- `templates/`: Plantillas HTML base y componentes globales.
- `static/`: Activos estáticos (CSS, JS, Imágenes).
- `media/`: Directorio de almacenamiento de archivos subidos (no versionado).

### Flujo de una Solicitud
1. **URL:** El `urls.py` enruta la petición a una vista.
2. **Vista:** Valida la sesión y los permisos (decoradores). Recibe datos del formulario.
3. **Servicio:** La vista llama a un método estático de un `Service` (ej. `DocumentoService.crear_documento`).
4. **Modelo:** El servicio interactúa con los modelos, aplica lógica de negocio y guarda en la BD.
5. **Respuesta:** La vista retorna un template renderizado o una redirección con mensajes.

---

## 3. Módulos y Apps

### 🔑 usuarios
- **Modelos:**
  - `Usuario`: Extiende `AbstractUser`. Campos: `rol` (choices), `programa_academico` (FK), `esta_habilitado` (bool), `intentos_fallidos`, `foto_perfil`, tokens de recuperación.
  - `ProgramaAcademico`: Catálogo de programas (Nombre, Código).
- **Servicios:** `UsuarioService` maneja autenticación, bloqueo de cuentas y recuperación.

### 📄 documentos
- **Modelos:**
  - `Documento`: Entidad principal. Campos: `titulo`, `archivo`, `estado` (PENDIENTE, APROBADO, RECHAZADO), `visibilidad` (INSTITUCIONAL, PROGRAMA), `es_sensible` (bool), `factor_cna` (F1-F12), `autor` (FK), `programa` (FK).
  - `Categoria`: Catálogo de tipos de documentos.
- **Servicios:** `DocumentoService` centraliza la carga, aprobación, rechazo y búsqueda avanzada.

### 🛡️ permisos (Zero-Trust)
- **Modelos:**
  - `PermisoDocumento`: Relación usuario-documento con flags `puede_ver` y `puede_descargar`.
  - `SolicitudAcceso`: Peticiones de acceso con `motivo` y `estado`.
  - `VotoAccesoSensible`: Registro de votos para documentos marcados como sensibles.
- **Servicios:** `PermisoService` verifica acceso en tiempo real y gestiona el flujo de votación.

---

## 4. Base de Datos
El esquema es relacional, optimizado con índices en búsquedas frecuentes (títulos, fechas).

| Entidad | Relaciones Clave | Restricciones |
| :--- | :--- | :--- |
| `Usuario` | FK a `ProgramaAcademico` | Correo no vacío único sin distinguir mayúsculas; username único. |
| `Documento` | FK a `Usuario`, `Categoria`, `Programa` | Título requerido, Archivo máx 500 caracteres de ruta. |
| `SolicitudAcceso` | FK a `Usuario`, `Documento` | `unique_together` (solicitante, documento). |
| `VotoAccesoSensible`| FK a `SolicitudAcceso`, `Usuario` | `unique_together` (solicitud, votante). |

**Datos Precargados (Fixtures):**
El archivo `datos_iniciales.json` incluye:
- Programas: Ingeniería Civil, Software, Mecánica.
- Categorías: Autoevaluación, Laboratorios, Estadísticas, etc. (13 en total).
- Usuarios base: `decana`, `coordinador`, `docente`.

---

## 5. Autenticación y Control de Acceso
- **Mecanismo:** Autenticación por Email/Password mediante el backend de Django personalizado en `UsuarioService`.
- **Habilitación Obligatoria:** La **Decana** crea cuentas habilitadas con correo, rol, programa y contraseña inicial; entrega las credenciales personalmente. En el primer ingreso es obligatorio sustituir la contraseña inicial por una distinta antes de acceder a cualquier módulo, incluido el admin. No hay registro público. Puede suspender y habilitar después el acceso.
- **Sistema de Roles:**
  - `DECANA`: Acceso total, gestión de usuarios, auditoría global.
  - `COORDINADOR`: Revisión de evidencias y solicitudes de todos los programas de la facultad.
  - `DOCENTE_PLANTA`: Carga de documentos, visualización de documentos permitidos.
- **Decoradores:**
  - `@role_required('ROL')`: Restringe vistas por jerarquía.
  - `@document_permission_required('tipo')`: Verifica permiso granular sobre un ID de documento.

---

## 6. Flujos de Negocio Principales

### Carga y Aprobación
1. El Docente sube un archivo. El estado queda en `PENDIENTE`.
2. Se notifica a la Coordinadora de facultad (única para todos los programas, sin filtrar por programa) mediante `NotificacionService.notificar_revisores`. Si no hay Coordinadora activa, se notifica a la Decana. Lo que sube la Coordinadora lo revisa la Decana.
3. El Coordinador/Decana revisa y selecciona `APROBAR` o `RECHAZAR` (con comentario).
4. El sistema registra el cambio de estado y notifica al autor.

### Versiones
1. Una versión nueva (o restaurada) pasa a ser el **archivo vigente**: es lo que entregan la descarga y la vista previa.
2. Si el documento todavía no tenía versiones, el archivo original se guarda antes como **v1**, así nunca se pierde.
3. Si la sube un **docente** sobre un documento `APROBADO` o `RECHAZADO`, vuelve a `PENDIENTE` y se notifica a la revisora. Las versiones de la Decana o la Coordinadora mantienen el estado.
4. La numeración se calcula con la fila del documento bloqueada (`select_for_update`): no se repiten números.

### Control Zero-Trust (Documentos Sensibles)
1. Si un documento se marca como `es_sensible=True`, ningún docente puede verlo por defecto.
2. El docente solicita acceso justificando el motivo.
3. **Votación:** Se requiere que **2 miembros** (Autor, Coordinador o Decana) voten a favor.
4. Un solo voto en **RECHAZADO** deniega la solicitud inmediatamente.

---

## 7. Validaciones Implementadas
- **Archivos:** Extensiones permitidas: `.pdf`, `.docx`, `.xlsx`, `.pptx`. Tamaño máximo: **10MB**.
- **Seguridad de Password:** Validadores estándar de Django activos (longitud, similitud, tipos de caracteres).
- **Sesión:** Expira tras **15 minutos** de inactividad (`SESSION_COOKIE_AGE = 900`).
- **Bloqueo:** Los intentos se limitan por IP y combinación de cuenta e IP, también en el admin; una IP ajena no bloquea globalmente la cuenta.

---

## 8. Seguridad
- **CSRF:** Protección activa en todos los formularios.
- **XSS:** Escape automático de templates de Django.
- **Clickjacking:** `XFrameOptionsMiddleware` activo.
- **Inyección SQL:** Uso estricto del ORM de Django.
- **Almacenamiento:** Los archivos se guardan con nombres saneados y rutas estructuradas por programa/categoría.
- **Archivos solo por vistas con permiso:** `MEDIA_ROOT` no se sirve por URL directa en ningún modo, ni siquiera en `DEBUG`. Los archivos salen únicamente por `descargar_doc`, `descargar_version` y `vista_previa`, que comprueban `PermisoService.usuario_tiene_acceso`.
- **Vista previa:** solo PDF, en línea (`Content-Disposition: inline`, `X-Content-Type-Options: nosniff`). Word, Excel y PowerPoint ofrecen la descarga protegida; ningún documento se envía a servicios externos.
- **Cuentas deshabilitadas:** `core.middleware.CuentaHabilitadaMiddleware` cierra la sesión de cualquier cuenta con `esta_habilitado=False` o `is_active=False` en su siguiente petición. Los superusuarios quedan exentos para no bloquear el admin.
- **IP de auditoría:** `TRUSTED_PROXY_COUNT` (variable de entorno, por defecto `0`).
  - Con 0 se usa `REMOTE_ADDR` y se ignora `X-Forwarded-For`, que el cliente puede falsificar.
  - Detrás de un Nginx se configura en `1`.
  - Un valor que no sea una IP válida se guarda vacío y nunca bloquea la acción.
- **Errores:** los mensajes al usuario son genéricos y el detalle técnico va al log del servidor (`logger.exception`). Solo los errores de negocio (`ReglaNegocioError`) muestran su texto.

### Eventos auditados (`RegistroAuditoria.Accion`)
| Grupo | Acciones |
| :--- | :--- |
| Documentos | `SUBIO`, `EDITO_METADATOS`, `NUEVA_VERSION`, `MODIFICO` (restaurar versión), `DESCARGO`, `VISUALIZO`, `APROBO`, `RECHAZO`, `ELIMINO`, `ACTUALIZO` (restaurar de papelera) |
| Sesión | `LOGIN`, `LOGIN_FALLIDO` (correo enmascarado si no existe), `LOGOUT` |
| Accesos | `SOLICITO_ACCESO`, `VOTO_ACCESO`, `APROBO_ACCESO`, `RECHAZO_ACCESO`, `REVOCO_ACCESO`, `ACCESO_DENEGADO` |
| Usuarios | `CREO_USUARIO`, `HABILITO_USUARIO`, `DESHABILITO_USUARIO`, `ELIMINO_USUARIO`, `ACTUALIZO_USUARIO` |

---

## 8b. Sistema de diseño

- **Dirección:** "Matriz de autoevaluación". El avance se expresa siempre como *cantidad frente a meta* y se colorea con la gradación CNA (0 sin evidencia, 1–59 % no se cumple, 60–69 % insatisfactorio, 70–79 % aceptable, 80–89 % alto grado, ≥90 % pleno). Detalle visual en la [guía de diseño](guia_diseno.md).
- **CSS:** `static/css/sigea/main.css` importa por capas `tokens.css` (únicos colores, tamaños y espacios permitidos), `base.css`, `componentes.css` (`sg-*`), `graficos.css` (resumen del panel, matriz, pulso), `shell.css` (riel lateral y barra móvil) y `paginas.css`.
- **Plantillas:** `templates/base.html` (shell), `templates/componentes/` (banner_huella, matriz, cola_revision, tiempos, pulso, estado_vacio, chip_factor, estado_documento) y `templates/403.html`, `404.html`, `500.html`.
- **Template tags** (`{% load sigea %}`, en `core/templatetags/sigea.py`): `icono`, `chip_factor`, `chip_factor_codigo`, `estado_documento`, filtros `plural` e `iniciales`.
- **Métricas:** `apps/documentos/metricas.py` (`MetricasService`): `gradacion`, `huella_facultad`, `matriz_factor_programa`, `cola_revision`, `tiempos_revision`, `pulso_30_dias` (directivas) y `huella_personal` (docente: solo sus datos). Se cachean con `conteo_cacheado` y se invalidan con `bump_stats()`.
- **Navegación por rol:** `apps/usuarios/context_processors.navegacion`.
- **Vigilancia:** `tests/test_reglas_diseno.py` falla si una plantilla usa estilos en línea que no sean variables de datos, colores hex, emojis, o si el CSS usa colores fuera de tokens, texto menor de 12 px o `!important` fuera de `base.css`.
- **Fuentes e iconos:** Public Sans (OFL) en `static/fonts/` e iconos Lucide (ISC) en `static/icons/lucide.svg`, sin CDN. Para añadir un icono: agrega su `<symbol>` al sprite (en DEBUG, `{% icono %}` falla si no existe).

---

## 9. Endpoints Principales (URLs)

| Ruta | Método | Descripción |
| :--- | :--- | :--- |
| `/login/` | GET/POST | Inicio de sesión. |
| `/usuarios/gestion/agregar/` | POST | Creación de cuentas y credenciales por la Decana. |
| `/documentos/dashboard/` | GET | Panel principal según rol. |
| `/documentos/subir/` | GET/POST | Carga de nuevos archivos. |
| `/documentos/busqueda/` | GET | Búsqueda con filtros avanzados. |
| `/documentos/aprobar/` | GET | Bandeja de entrada para revisores. |
| `/documentos/<id>/descargar/` | GET | Descarga protegida del archivo vigente. |
| `/documentos/<id>/vista-previa/` | GET | Vista previa protegida (solo PDF). |
| `/permisos/solicitar/<id>/` | POST | Iniciar flujo Zero-Trust. |
| `/auditoria/` | GET | Visualización de logs (Solo Decana). |

---

## 10. Estado Actual del Sistema

### ✅ Implementado
- Autenticación con límites de intentos y recuperación mediante código y autorización firmada de vigencia limitada.
- Dashboard dinámico para 3 roles con estadísticas reales.
- Carga de documentos con metadatos (CNA) y almacenamiento organizado.
- Flujo de aprobación/rechazo funcional.
- Sistema Zero-Trust con votación (2 votos favorables para aprobación).
- Registro de acciones relevantes mediante logs de auditoría.
- Notificaciones internas por acciones clave.

### ⚠️ Limitaciones / Pendientes
- **Previsualización de Office:** solo los PDF se ven dentro de la página; Word, Excel y PowerPoint se descargan.
- **Pruebas:** ejecutar con `manage.py test tests`. Los scripts heredados `scripts/qa/qa_*.py` trabajan sobre la base real y se ejecutan a mano con `manage.py shell`; no deben renombrarse a `test_*.py`.
- **Edición de documentos:** los metadatos se editan mediante DocumentoService.actualizar_metadatos, con autorización, validación, auditoría e invalidación de caché. Los cambios que requieren revisión notifican a la revisora.
- **Papelera:** los documentos admiten baja lógica y restauración; no se entregan archivos de documentos eliminados.
- **Reportes:** exportación CNA a Excel y reportes PDF implementados. La revisión general detalla sus pruebas y correcciones.


## 11. Revisión del 27 de noviembre de 2026

La suite suma 206 pruebas. Documentos, versiones, solicitudes, votos y permisos son de consulta en el admin; las operaciones de negocio se realizan mediante servicios con validación de permisos. Las búsquedas comparten la selección de documentos visibles. Lectura y descarga se autorizan por separado.

La migración usuarios.0008_email_unico impide correos duplicados sin distinguir mayúsculas y exige resolver los duplicados existentes antes de aplicarla. Los resultados y límites de la revisión están en [el informe general](../informes/revision-vigente.md).


## 12. Contraseña del primer ingreso

Las cuentas creadas por la Decana o desde el admin tienen debe_cambiar_contrasena=True. Tras autenticarse, solo pueden acceder a /login/primer-ingreso/ o cerrar sesión. El middleware aplica esta restricción a todo el sistema, incluido el admin y las peticiones POST.

El servicio valida una contraseña distinta de la inicial, aplica la política vigente, guarda el hash y retira la restricción en una transacción. La sesión actual continúa; las demás sesiones y los códigos de recuperación anteriores dejan de servir. La auditoría registra el cambio sin incluir contraseñas. La recuperación verificada por correo también permite sustituir la inicial, con la misma exigencia de diferencia.

Aplicar usuarios.0009_contrasena_inicial con python manage.py migrate. La migración marca también las cuentas existentes con contraseña utilizable que nunca iniciaron sesión; conserva el estado de las que ya accedieron.


## 13. Mantenimiento y documentación

SIGEA es un monolito modular Django. Las vistas validan las peticiones y delegan las operaciones en los servicios; las reglas de autorización se comprueban en el servidor. Mantener los controles compartidos de PermisoService y las transacciones con bloqueo donde hay concurrencia. Evitar consultas N+1 mediante agregados, select_related y prefetch_related.

Los archivos solo se entregan por vistas autorizadas. Lectura y descarga son permisos separados. La auditoría registra las acciones relevantes y es de consulta en el admin. Conservar el historial de versiones y las bajas lógicas; no sustituirlas por borrados físicos de usuarios o evidencias.

Las credenciales van en el entorno y .env, que no se versiona. No registrar contraseñas ni códigos de recuperación. Mantener las versiones fijadas en requirements.lock y ejecutar las comprobaciones al cambiar reglas de negocio:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test tests --noinput
python manage.py collectstatic --noinput
```

El repositorio conserva cuatro documentos principales: README de instalación y producto, este manual, la [guía de diseño](guia_diseno.md) y el [informe vigente](../informes/revision-vigente.md). Los planes, propuestas e informes sustituidos pueden consultarse en el historial de Git anterior a la limpieza del 30 de noviembre de 2026.

### QA manual

Los scripts de scripts/qa/ recorren flujos sobre la base de desarrollo y la modifican. No se importan desde la suite automática ni deben ejecutarse sobre datos que se quieran conservar. Desde gestion_documental, con el entorno virtual activado:

```powershell
python manage.py shell -c "exec(open('scripts/qa/qa_accesos.py', encoding='utf-8').read())"
```

Los resultados de qa_test_part*.py se guardan en scripts/qa/salidas/, ignorado por Git. Estos scripts complementan las pruebas automáticas de tests/.

### Evaluación de usabilidad

Se conserva [SUS_Docuflow.xlsx](SUS/SUS_Docuflow.xlsx) como material de evaluación académica; no interviene en la ejecución del sistema. El protocolo heredado propone entre 8 y 12 participantes, tareas por rol y registro de tiempos, errores y completitud bajo condiciones comparables.

Para el puntaje SUS usar únicamente los diez ítems de la escala: en los impares 1, 3, 5, 7 y 9 restar 1 a la respuesta; en los pares 2, 4, 6, 8 y 10 restar la respuesta a 5. Multiplicar la suma por 2,5. El ítem 9 es impar; cualquier pregunta adicional debe evaluarse por separado. La meta académica documentada es 70/100 y no equivale a una certificación de accesibilidad.


### Conexión y permisos de PostgreSQL

Configurar DB_NAME, DB_HOST, DB_PORT, DB_USER y DB_PASSWORD en .env. El rol de ejecución debe tener los permisos de lectura y escritura necesarios sobre tablas y secuencias, sin ser superusuario ni poder crear bases, roles o tablas. Los objetos e índices se crean mediante migraciones con una cuenta administrativa.

Si están definidos DB_ADMIN_USER y DB_ADMIN_PASSWORD, settings.py los utiliza para migrate, test, makemigrations, sqlmigrate y showmigrations. El resto de comandos y el servidor usan DB_USER y DB_PASSWORD. La cuenta administrativa de pruebas debe poder crear la base temporal. Al crear tablas nuevas, verificar que el rol de ejecución reciba los permisos necesarios mediante concesiones y privilegios por defecto del propietario de los objetos. Las claves reales no se incluyen en la documentación ni en Git.


### Regresiones adversarias de seguridad

Las pruebas de seguridad están en tests/test_ciberseguridad.py y se ejecutan automáticamente con la suite general. También pueden ejecutarse por separado en la base temporal de Django:

```powershell
python manage.py test tests.test_ciberseguridad --noinput
```

Son 23 pruebas, incluidas las regresiones CS-01 y CS-02 del [informe vigente](../informes/revision-vigente.md). La recuperación solo acepta seis dígitos ASCII y devuelve errores uniformes; las entradas inválidas consumen intentos cuando hay un código vigente. El detalle bloqueado usa la misma selección de evidencias descubribles que la búsqueda y devuelve 404 para documentos de otro programa sin permiso. Se conservan el acceso legítimo y las solicitudes sobre evidencias del mismo programa o institucionales.


### Correcciones de la auditoría del 3 de diciembre

Las 19 regresiones de tests/test_correcciones_auditoria.py cubren los seis hallazgos de CodeRabbit y de la revisión manual. Se ejecutan junto con la suite general:

```powershell
python manage.py test tests.test_correcciones_auditoria --noinput
```

El superusuario activo puede completar su cambio inicial aunque no tenga habilitación de negocio; esta excepción no se extiende a cuentas normales ni a superusuarios inactivos. Los formularios conservan los espacios de las contraseñas en creación, cambio, recuperación y autenticación.

La lectura denegada se audita en el servicio antes del 404 del detalle, sin duplicar el evento de las evidencias descubribles. La creación de solicitudes comprueba la misma visibilidad que las búsquedas y no genera solicitudes ni avisos sobre documentos ocultos.

parse_id_seguro valida identificadores ASCII en el rango de BigAutoField; los filtros de texto de auditoría siguen aceptando nombres, correos y títulos. La gestión de accesos precarga programas, votos y votantes para evitar consultas por cada fila, manteniendo los dos votos favorables y el rechazo inmediato del flujo sensible.


### Listados con Django y HTMX

Búsqueda de evidencias, gestión de usuarios y auditoría usan fragmentos nativos de Django (`partialdef listado inline`). `render_listado` devuelve el fragmento únicamente con HX-Request=true y HX-Target=sg-listado; una navegación normal o restauración del historial recibe la página completa. Vary distingue ambas respuestas. Las mismas vistas y servicios comprueban permisos y filtran datos.

Los filtros se aplican mediante botones explícitos. La paginación conserva parámetros y URL; en auditoría también se actualizan los enlaces de exportación. Las acciones POST mantienen sus formularios tradicionales con CSRF y confirmaciones. La creación de usuarios queda fuera del fragmento para conservar su borrador al filtrar. Sin JavaScript, formularios y enlaces siguen navegando normalmente.

HTMX se sirve desde static/vendor/htmx/htmx-2.0.11.min.js, con licencia local y SHA-384 contrastado con la distribución oficial. No requiere nuevos paquetes Python ni modificar la CSP. Se desactivan eval, scripts en respuestas, peticiones externas y almacenamiento de páginas en el historial local; los errores de red conservan los resultados previos y una sesión caducada conduce al login.

Las ocho regresiones permanentes están en tests/test_listados_htmx.py. Ejecutar con `python manage.py test tests.test_listados_htmx --noinput`. La comprobación de navegador se realizó con Chrome, datos y archivos temporales y una base de pruebas: paginación parcial, historial, filtros, fallos de red, borradores, exportaciones, foco de errores, móvil y navegación sin JavaScript.
