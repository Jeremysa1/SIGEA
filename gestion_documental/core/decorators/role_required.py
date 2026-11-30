"""
Decoradores de permisos y roles.

Proporcionan control de acceso basado en roles y permisos sobre documentos.
"""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from apps.permisos.services import PermisoService
from apps.documentos.models import Documento


def role_required(*roles):
    """
    Decorador que verifica que el usuario autenticado tenga uno de los roles permitidos.

    Uso:
        @role_required('DECANA', 'COORDINADOR')
        def mi_vista(request):
            ...

    Lanza PermissionDenied (403 con la página del sistema) si el usuario no tiene ninguno de los roles especificados.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            # Acceso denegado: PermissionDenied -> página 403 del sistema (templates/403.html)
            if not request.user.is_authenticated or request.user.rol not in roles:
                raise PermissionDenied('No tienes permiso para acceder a este recurso.')

            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def document_permission_required(permission_type='ver'):
    """
    Decorador que verifica permisos específicos del usuario sobre un documento.

    La vista debe recibir 'documento_id' como parámetro.

    Args:
        permission_type: Tipo de permiso requerido ('ver' o 'descargar')

    Lanza PermissionDenied (403 con la página del sistema) si el usuario no tiene el permiso requerido.
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            documento_id = kwargs.get('documento_id')
            if not documento_id:
                raise PermissionDenied('Documento no especificado.')

            documento = get_object_or_404(Documento, pk=documento_id)

            if PermisoService.usuario_tiene_acceso(request.user, documento, tipo=permission_type):
                return view_func(request, *args, **kwargs)

            raise PermissionDenied('Acceso denegado. No tiene permisos para realizar esta acción sobre el documento.')
        return _wrapped_view
    return decorator
