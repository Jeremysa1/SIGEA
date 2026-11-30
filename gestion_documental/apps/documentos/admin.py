from django.contrib import admin
from unfold.admin import ModelAdmin
from core.admin_mixins import AdminSimpleSubmitMixin, AdminSoloConsultaMixin
from apps.documentos.models import Documento, Categoria


@admin.register(Categoria)
class CategoriaAdmin(AdminSimpleSubmitMixin, ModelAdmin):
    list_display = ('nombre',)
    search_fields = ('nombre',)

    def has_delete_permission(self, request, obj=None):
        return False  # Evita borrar evidencias mediante la cascada del catálogo.


@admin.register(Documento)
class DocumentoAdmin(AdminSoloConsultaMixin, AdminSimpleSubmitMixin, ModelAdmin):
    list_display = ('titulo', 'programa', 'categoria', 'autor', 'estado', 'fecha_creacion')
    list_filter = ('estado', 'programa', 'categoria', 'es_compartido', 'es_sensible')
    search_fields = ('titulo', 'descripcion')
    readonly_fields = ('fecha_creacion', 'fecha_modificacion')
