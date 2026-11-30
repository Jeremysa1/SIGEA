from django.contrib import admin
from django.contrib.auth.models import Group
from django.contrib.auth.admin import UserAdmin
from unfold.forms import UserCreationForm, UserChangeForm, AdminPasswordChangeForm
from unfold.admin import ModelAdmin
from core.admin_mixins import AdminSimpleSubmitMixin
from apps.usuarios.models import Usuario, ProgramaAcademico
from apps.usuarios.services import UsuarioService
from core.utils.helpers import ReglaNegocioError
from core.cache_stats import bump_stats
from django.core.exceptions import ValidationError


# Los grupos de Django no se usan (el acceso se controla con Usuario.rol),
# así que se ocultan del índice del admin.
admin.site.unregister(Group)


@admin.register(ProgramaAcademico)
class ProgramaAcademicoAdmin(AdminSimpleSubmitMixin, ModelAdmin):
    list_display = ('codigo', 'nombre')
    search_fields = ('nombre', 'codigo')

    def has_delete_permission(self, request, obj=None):
        return False  # Evita borrar evidencias mediante la cascada del catálogo.


@admin.register(Usuario)
class UsuarioAdmin(AdminSimpleSubmitMixin, UserAdmin, ModelAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    fieldsets = UserAdmin.fieldsets + (
        ('SIGEA', {'fields': ('rol', 'programa_academico', 'esta_habilitado')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('SIGEA', {'fields': ('email', 'first_name', 'last_name', 'rol',
                             'programa_academico', 'esta_habilitado')}),
    )
    list_display = ('username', 'get_full_name', 'rol', 'programa_academico', 'is_active')
    list_filter = ('rol', 'programa_academico', 'is_active')
    search_fields = ('username', 'first_name', 'last_name', 'email')
    # H3: los tokens de recuperación nunca se muestran ni editan en el admin
    exclude = ('token_recuperacion', 'token_expiracion', 'token_intentos')
    readonly_fields = ('is_staff', 'is_superuser', 'groups', 'user_permissions')

    def get_form(self, request, obj=None, **kwargs):
        formulario_base = super().get_form(request, obj, **kwargs)

        class FormularioUsuario(formulario_base):
            def clean(self):
                valores = super().clean()
                try:
                    UsuarioService.validar_configuracion_usuario(
                        self.instance, valores.get('rol', self.instance.rol),
                        valores.get('is_active', self.instance.is_active),
                        valores.get('esta_habilitado', self.instance.esta_habilitado), request.user)
                except ReglaNegocioError as error:
                    raise ValidationError(str(error))
                return valores

        return FormularioUsuario

    def save_model(self, request, obj, form, change):
        if not change:
            obj.debe_cambiar_contrasena = True
        # Los flags se derivan del rol, igual que en la gestión del sistema.
        UsuarioService.sincronizar_privilegios(obj)
        super().save_model(request, obj, form, change)
        UsuarioService._auditar_gestion(request.user, 'ACTUALIZO_USUARIO' if change else 'CREO_USUARIO',
                                       obj, request, extra='Gestión desde el admin')
        bump_stats()

    def has_delete_permission(self, request, obj=None):
        # La pantalla de usuarios realiza la baja lógica y conserva evidencias y auditoría.
        return False
