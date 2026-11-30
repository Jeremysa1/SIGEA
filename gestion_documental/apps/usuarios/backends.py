"""
Autenticación del admin con límites por IP compartidos con el acceso frontal.
Los fallos de un atacante no bloquean la cuenta para las demás direcciones.
"""
from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from core.utils.helpers import obtener_ip_cliente


class BloqueoAdminBackend(ModelBackend):
    """ModelBackend con límites por IP y por cuenta/IP durante 15 minutos."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        from apps.usuarios.models import Usuario
        from .services import (_clave_ip, _clave_cuenta_ip, _fallos, _sumar_fallo,
                               LIMITE_FALLOS_IP, LIMITE_FALLOS_CUENTA_IP)

        username = username or kwargs.get(Usuario.USERNAME_FIELD)
        if not username or password is None:
            return None
        user = Usuario.objects.filter(username=username).first()
        identidad = user.email if user else username
        ip = obtener_ip_cliente(request)
        clave_ip, clave_cuenta = _clave_ip(ip), _clave_cuenta_ip(identidad, ip)
        if _fallos(clave_ip) >= LIMITE_FALLOS_IP or _fallos(clave_cuenta) >= LIMITE_FALLOS_CUENTA_IP:
            return None

        if user is None:
            Usuario().set_password(password)
        elif (user.check_password(password) and self.user_can_authenticate(user)
              and (user.esta_habilitado or user.is_superuser)):
            cache.delete(clave_cuenta)
            return user
        _sumar_fallo(clave_ip)
        _sumar_fallo(clave_cuenta)
        return None
