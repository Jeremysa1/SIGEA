# Documentación de SIGEA

Actualizada el 30 de noviembre de 2026.

SIGEA gestiona evidencias de acreditación CNA con tres roles: Decana, Coordinadora de facultad y Docente. Es un monolito modular Django con plantillas del servidor, CSS propio, JavaScript sin framework y PostgreSQL. Las versiones exactas están en `requirements.lock`.

## Referencias

- [Instalación y uso](../../README.md).
- [Manual técnico](manual_tecnico.md).
- [Revisión general, correcciones y validación](../informes/revision-general-2026-11-27.md).
- [Sistema de diseño](../../DESIGN.md) y [contexto del producto](../../PRODUCT.md).
- [Especificaciones](../../specs/) y [principios del proyecto](../../.specify/memory/constitution.md).
- [Scripts de QA manual](../scripts/qa/).

## Organización

Las aplicaciones de usuarios, documentos, versiones, permisos, notificaciones y auditoría comparten una capa de servicios. Las vistas validan formularios y delegan las operaciones. Los servicios aplican las reglas de negocio y transacciones; PermisoService concentra las políticas de acceso, descarga, modificación y revisión.

La Coordinadora revisa evidencias de todos los programas; la Decana supervisa y revisa las de la Coordinadora. El acceso solicitado a documentos sensibles requiere dos votos favorables; un rechazo deniega la solicitud. Lectura y descarga son permisos separados.

El admin ofrece consulta de documentos, versiones, solicitudes, votos y permisos. La gestión de usuarios comparte validaciones de roles con el servicio y deriva los privilegios del rol. Usuarios y catálogos no admiten eliminación física desde el admin.

## Interfaz

Se mantiene el azul institucional y blanco, con fuentes e iconos locales. Los paneles muestran una acción principal según el rol, balance de estados y progreso CNA. Los estados vacíos explican el siguiente paso; el docente sin evidencias recibe una guía para su primera subida. La vista previa integrada admite PDF; Office se descarga con autorización. Los reportes incluyen Excel CNA y PDF.

## Cuentas y credenciales

La Decana crea usuarios desde Usuarios → Agregar usuario, define correo, rol, programa y contraseña inicial y entrega las credenciales personalmente. La cuenta queda habilitada inmediatamente. El acceso ya no ofrece solicitudes de cuenta y la antigua ruta de registro público devuelve 404. Los enlaces de invitación emitidos anteriormente siguen siendo válidos hasta su uso o vencimiento.

## Comprobaciones

Desde gestion_documental, con el entorno virtual activado y PostgreSQL disponible:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test tests --noinput
python manage.py collectstatic --noinput
```

La suite contiene 147 pruebas. GitHub Actions ejecuta estos controles con PostgreSQL. El resultado cubre los escenarios automatizados; los pendientes del despliegue se documentan en la revisión general.

La migración usuarios.0008_email_unico añade unicidad de correo sin distinguir mayúsculas y se detiene ante duplicados para que se resuelvan sin borrar cuentas. Aplicar las migraciones con `python manage.py migrate` al actualizar un entorno. Las credenciales, .env, archivos subidos y base de datos local quedan fuera de Git.
