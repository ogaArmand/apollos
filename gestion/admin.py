from django.contrib import admin
from django.apps import apps
from django.db import models


class GenericAdmin(admin.ModelAdmin):
    def save_model(self, request, obj, form, change):
        if not obj.pk:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    def get_exclude(self, request, obj=None):
        return ('created_by', 'updated_by', 'date_creation', 'date_modif')


class DefaultAdmin(GenericAdmin):
    class Media:
        css = {
            'all': ('css/jet_custom.css',)
        }

    def get_list_display(self, request):
        fields = [field.name for field in self.model._meta.fields
                if field.name not in ['created_by', 'updated_by', 'date_creation', 'date_modif'] and not isinstance(field, models.ForeignKey)]
        return fields[:5] 

    def get_search_fields(self, request):
        return [field.name for field in self.model._meta.fields
                if isinstance(field, (models.CharField, models.TextField))][:3]

    def get_list_filter(self, request):
        return [field.name for field in self.model._meta.fields
                if isinstance(field, (models.BooleanField, models.DateField))][:2]

    def get_ordering(self, request):
        return ['-id']

# Remplace 'gestion' par le nom exact de ton app
app = apps.get_app_config('gestion')

for model in app.get_models():
    try:
        admin.site.register(model, DefaultAdmin)
    except admin.sites.AlreadyRegistered:
        pass


admin.site.site_header = 'EEADCI'
admin.site.site_title = 'Eglise Evangelique des Assemblées de Dieu de Côte d''Ivoire'