from django.contrib import admin
from .models import Brand, Grant, Device, Event, Notice

admin.site.site_header = "CY / Memoire administration"
admin.site.register(Brand)
admin.site.register(Grant)


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ["user"]
    fields = ["user"]
    readonly_fields = ["user"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Event, Notice)
class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
