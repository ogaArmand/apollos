# security/admin.py
from django.contrib import admin
from .models import Role, RoleAssignment

@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("label", "code", "niveau")
    search_fields = ("label", "code")
    filter_horizontal = ("permissions",)

@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "niveau", "region", "eglise", "institut", "actif")
    list_filter = ("role__niveau", "niveau", "region", "eglise", "actif")
    search_fields = ("user__username", "user__email", "role__label")
