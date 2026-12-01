from django.contrib import admin
from .models import *
for m in (Station, PricingRule, SnackItem, Pack, GamerWallet, PackSale): admin.site.register(m)
@admin.register(AuditLog)
class AuditAdmin(admin.ModelAdmin):
    list_display = ("timestamp","user","station","action","old_value","new_value","reason")
    def has_add_permission(self, r): return False
    def has_change_permission(self, r, o=None): return False
    def has_delete_permission(self, r, o=None): return False
