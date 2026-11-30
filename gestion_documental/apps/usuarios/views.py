"""
Vistas del módulo de usuarios.

Las vistas reciben la petición HTTP, validan formularios y delegan
la lógica de negocio al servicio correspondiente.
"""
from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .forms import LoginForm, RecuperarContrasenaForm, CambiarContrasenaForm
from .services import UsuarioService
from .exceptions import AuthError
from core.decorators.role_required import role_required
from core.utils.helpers import ReglaNegocioError
import logging

logger = logging.getLogger(__name__)
MSG_ERROR_GENERICO = 'No se pudo completar la acción. Inténtalo de nuevo o contacta a soporte.'
from django.core.paginator import Paginator


def login_view(request):
    """Vista de inicio de sesión por email."""
    if request.user.is_authenticated:
        if request.user.debe_cambiar_contrasena:
            return redirect('auth:cambiar_contrasena_inicial')
        return redirect('documentos:dashboard')

    error_tipo = None
    error_mensaje = None

    if request.method == 'POST':
        form = LoginForm(request.POST)
        if form.is_valid():
            try:
                user = UsuarioService.autenticar_usuario(
                    request,
                    form.cleaned_data['email'],
                    form.cleaned_data['password']
                )
                if user.debe_cambiar_contrasena:
                    return redirect('auth:cambiar_contrasena_inicial')
                messages.success(request, f'Bienvenido, {user.get_full_name()}')
                return redirect('documentos:dashboard')

            except AuthError:
                # R3-06: respuesta idéntica para 401 y 403 (sin oráculo de enumeración)
                error_tipo = '401'
                error_mensaje = 'No pudimos verificar tu identidad'
    else:
        form = LoginForm()

    return render(request, 'usuarios/login.html', {
        'form': form,
        'error_tipo': error_tipo,
        'error_mensaje': error_mensaje,
    })


@login_required
@never_cache
@sensitive_post_parameters('nueva_contrasena', 'confirmar_contrasena')
def cambiar_contrasena_inicial_view(request):
    from django.contrib.auth import update_session_auth_hash

    if not request.user.debe_cambiar_contrasena:
        return redirect('documentos:dashboard')
    error = None
    if request.method == 'POST':
        nueva = request.POST.get('nueva_contrasena', '')
        if nueva != request.POST.get('confirmar_contrasena', ''):
            error = 'Las contraseñas no coinciden.'
        else:
            try:
                user = UsuarioService.cambiar_contrasena_inicial(request.user, nueva, request)
            except ReglaNegocioError as exc:
                error = str(exc)
            else:
                update_session_auth_hash(request, user)
                messages.success(request, 'Tu contraseña fue actualizada. Ya puedes usar SIGEA.')
                return redirect('documentos:dashboard')
    return render(request, 'usuarios/cambiar_contrasena.html', {
        'primer_ingreso': True, 'error': error,
    })


@login_required
def logout_view(request):
    """Vista de cierre de sesión (solo POST)."""
    if request.method == 'POST':
        UsuarioService.cerrar_sesion(request)
        messages.info(request, 'Has cerrado sesión exitosamente.')
    return redirect('auth:login')


def recuperar_contrasena_view(request):
    """Vista para solicitar recuperación de contraseña."""
    if request.method == 'POST':
        form = RecuperarContrasenaForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            UsuarioService.solicitar_recuperacion(email)
            # R2-01: reinicio limpio — una validación previa jamás debe sobrevivir a un email nuevo
            request.session['recovery_email'] = email
            request.session.pop('token_validado', None)
            request.session.pop('recovery_email_validado', None)
            request.session.pop('recovery_autorizacion', None)
            return redirect('auth:confirmar_email')
    else:
        form = RecuperarContrasenaForm()

    return render(request, 'usuarios/recuperar_contrasena.html', {'form': form})


def confirmar_email_view(request):
    """Vista para confirmar email y enviar token."""
    email = request.session.get('recovery_email')
    if not email:
        return redirect('auth:recuperar_contrasena')

    email_enmascarado = UsuarioService.confirmar_email_recuperacion(email)

    if request.method == 'POST':
        # Enviar token
        UsuarioService.solicitar_recuperacion(email)
        # R2-01: el token nuevo invalida cualquier validación anterior
        request.session.pop('token_validado', None)
        request.session.pop('recovery_email_validado', None)
        request.session.pop('recovery_autorizacion', None)
        return redirect('auth:validar_token')

    return render(request, 'usuarios/confirmar_email.html', {
        'email_enmascarado': email_enmascarado,
    })


def validar_token_view(request):
    """Vista para validar el token de 6 dígitos."""
    email = request.session.get('recovery_email')
    if not email:
        return redirect('auth:recuperar_contrasena')

    error = None
    intentos_restantes = 3

    if request.method == 'POST':
        token = request.POST.get('token', '')
        resultado = UsuarioService.validar_token(email, token)

        if resultado['valido']:
            # R2-01: la validación queda ligada al email validado, no a la sesión en abstracto
            request.session['token_validado'] = True
            request.session['recovery_email_validado'] = email
            request.session['recovery_autorizacion'] = resultado['autorizacion']
            return redirect('auth:nueva_contrasena')
        else:
            error = resultado['error']
            intentos_restantes = resultado['intentos_restantes']

    return render(request, 'usuarios/validar_token.html', {
        'error': error,
        'intentos_restantes': intentos_restantes,
    })


def reenviar_token_view(request):
    """Vista para reenviar el token de recuperación."""
    if request.method == 'POST':
        email = request.session.get('recovery_email')
        if email:
            UsuarioService.solicitar_recuperacion(email)
            # R2-01: el token nuevo invalida cualquier validación anterior
            request.session.pop('token_validado', None)
            request.session.pop('recovery_email_validado', None)
            request.session.pop('recovery_autorizacion', None)
            messages.success(request, 'Código reenviado exitosamente.')
    return redirect('auth:validar_token')


def nueva_contrasena_view(request):
    """Vista para establecer nueva contraseña."""
    email = request.session.get('recovery_email')
    token_validado = request.session.get('token_validado')
    email_validado = request.session.get('recovery_email_validado')

    # R2-01: el flag solo vale para el email que se validó
    if not email or not token_validado or email_validado != email:
        return redirect('auth:login')

    error = None

    if request.method == 'POST':
        form = CambiarContrasenaForm(request.POST)
        if form.is_valid():
            nueva = form.cleaned_data['nueva_contrasena']
            confirmar = form.cleaned_data['confirmar_contrasena']

            if nueva != confirmar:
                error = 'Las contraseñas no coinciden.'
            else:
                resultado = UsuarioService.cambiar_contrasena(
                    email, nueva, autorizacion=request.session.get('recovery_autorizacion'))
                if resultado['exito']:
                    # Limpiar sesión de recuperación
                    request.session.pop('recovery_email', None)
                    request.session.pop('token_validado', None)
                    request.session.pop('recovery_email_validado', None)
                    request.session.pop('recovery_autorizacion', None)
                    messages.success(
                        request,
                        'Contraseña cambiada exitosamente. Inicia sesión con tu nueva contraseña.'
                    )
                    return redirect('auth:login')
                else:
                    error = resultado['error']
    else:
        form = CambiarContrasenaForm()

    return render(request, 'usuarios/cambiar_contrasena.html', {
        'form': form,
        'error': error,
    })


@login_required
def perfil_view(request):
    """Vista del perfil del usuario actual."""
    return render(request, 'usuarios/perfil.html', {
        'usuario': request.user,
    })


@login_required
@role_required('DECANA')
def gestion_usuarios_view(request):
    """Vista para que la Decana gestione a los usuarios."""
    rol_filter = request.GET.get('rol', '')
    prog_filter = request.GET.get('programa', '')
    hab_filter_str = request.GET.get('habilitado', '')
    
    hab_filter = None
    if hab_filter_str == '1': hab_filter = True
    elif hab_filter_str == '0': hab_filter = False

    usuarios_qs = UsuarioService.listar_usuarios(rol=rol_filter, programa=prog_filter, habilitado=hab_filter)
    
    paginator = Paginator(usuarios_qs, 15)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    programas = UsuarioService.listar_programas()
    
    context = {
        'page_obj': page_obj,
        'programas': programas,
        'total_usuarios': UsuarioService.listar_usuarios().count(),
        'docentes_activos': UsuarioService.listar_usuarios(rol='DOCENTE_PLANTA', habilitado=True).count(),
        'coordinadores': UsuarioService.listar_usuarios(rol='COORDINADOR').count(),
        'pendientes_habilitacion': UsuarioService.listar_usuarios(rol='DOCENTE_PLANTA', habilitado=False).count(),
    }
    return render(request, 'usuarios/gestion.html', context)


@login_required
@role_required('DECANA')
def agregar_usuario_view(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        apellido = request.POST.get('apellido')
        email = request.POST.get('email')
        rol = request.POST.get('rol')
        programa_id = request.POST.get('programa_id')
        try:
            UsuarioService.crear_usuario(nombre, apellido, email, rol, programa_id or None,
                                         actor=request.user, request=request, password=request.POST.get('password', ''))
            messages.success(request, f'Creaste y habilitaste la cuenta de {nombre} {apellido}. Entrega personalmente el correo {email} y la contraseña que definiste.')
        except ReglaNegocioError as e:
            messages.error(request, str(e))
        except Exception:
            logger.exception('Error al crear usuario')
            messages.error(request, MSG_ERROR_GENERICO)
    return redirect('usuarios:gestion_usuarios')


@login_required
@role_required('DECANA')
def habilitar_usuario_view(request, uid):
    if request.method == 'POST':
        try:
            user = UsuarioService.habilitar_usuario(uid, actor=request.user, request=request)
            messages.success(request, f'Usuario {user.get_full_name()} habilitado.')
        except ReglaNegocioError as e:
            messages.error(request, str(e))
        except Exception:
            logger.exception('Error al habilitar usuario %s', uid)
            messages.error(request, MSG_ERROR_GENERICO)
    return redirect('usuarios:gestion_usuarios')


@login_required
@role_required('DECANA')
def deshabilitar_usuario_view(request, uid):
    if request.method == 'POST':
        try:
            user = UsuarioService.deshabilitar_usuario(uid, actor=request.user, request=request)
            messages.success(request, f'Usuario {user.get_full_name()} deshabilitado.')
        except ReglaNegocioError as e:
            messages.error(request, str(e))
        except Exception:
            logger.exception('Error al deshabilitar usuario %s', uid)
            messages.error(request, MSG_ERROR_GENERICO)
    return redirect('usuarios:gestion_usuarios')


@login_required
@role_required('DECANA')
def eliminar_usuario_view(request, uid):
    if request.method == 'POST':
        try:
            user = UsuarioService.eliminar_usuario(uid, request.user.id, actor=request.user, request=request)
            messages.success(request, f'Usuario {user.get_full_name()} eliminado.')
        except ReglaNegocioError as e:
            messages.error(request, str(e))
        except Exception:
            logger.exception('Error al eliminar usuario %s', uid)
            messages.error(request, MSG_ERROR_GENERICO)
    return redirect('usuarios:gestion_usuarios')


@login_required
@role_required('DECANA')
def editar_usuario_view(request, uid):
    """Vista para que la Decana edite el rol y programa de un usuario."""
    if request.method == 'POST':
        rol = request.POST.get('rol')
        programa_id = request.POST.get('programa_id')
        try:
            user = UsuarioService.actualizar_usuario(uid, rol, programa_id, current_user_id=request.user.id,
                                                     actor=request.user, request=request)
            messages.success(request, f'Usuario {user.get_full_name()} actualizado correctamente.')
        except ReglaNegocioError as e:
            messages.error(request, str(e))
        except Exception:
            logger.exception('Error al actualizar usuario %s', uid)
            messages.error(request, MSG_ERROR_GENERICO)
    return redirect('usuarios:gestion_usuarios')


def invitacion_view(request, uidb64, token):
    """M8: la persona invitada por la Decana crea su contraseña con un enlace de un solo uso."""
    user = UsuarioService.usuario_de_invitacion(uidb64, token)
    if user is None:
        return render(request, 'usuarios/invitacion.html', {'invalido': True}, status=400)

    error = None
    if request.method == 'POST':
        nueva = request.POST.get('nueva_contrasena', '')
        if nueva != request.POST.get('confirmar_contrasena', ''):
            error = 'Las contraseñas no coinciden.'
        else:
            try:
                validate_password(nueva, user)
            except DjangoValidationError as e:
                error = ' '.join(e.messages)
            else:
                user.set_password(nueva)  # cambia el hash: el enlace deja de valer
                user.debe_cambiar_contrasena = False
                user.save(update_fields=['password', 'debe_cambiar_contrasena'])
                from core.services.audit_service import AuditService
                AuditService.log(usuario=user, accion='ACTUALIZO_USUARIO', request=request,
                                 detalle='Contraseña creada desde la invitación')
                messages.success(request, 'Listo, ya tienes contraseña. Inicia sesión.')
                return redirect('auth:login')
    return render(request, 'usuarios/invitacion.html', {'error': error, 'invitado': user})
