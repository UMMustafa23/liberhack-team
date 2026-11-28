from django.contrib import admin

from apps.businesses.models import Business, BusinessMembership


class BusinessMembershipInline(admin.TabularInline):
    model = BusinessMembership
    extra = 0
    autocomplete_fields = ("user",)
    readonly_fields = ("created_at",)


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "city", "country", "currency", "created_at")
    list_filter = ("category", "country", "currency")
    search_fields = ("name", "city", "description")
    readonly_fields = ("created_at", "updated_at")
    inlines = (BusinessMembershipInline,)


@admin.register(BusinessMembership)
class BusinessMembershipAdmin(admin.ModelAdmin):
    list_display = ("business", "user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("business__name", "user__email")
    autocomplete_fields = ("user", "business")
    list_select_related = ("business", "user")
    readonly_fields = ("created_at",)
