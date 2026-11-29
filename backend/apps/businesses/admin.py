from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.utils.translation import gettext_lazy as _

from apps.businesses.models import Business, BusinessMembership, MembershipRole, Weekday
from apps.businesses.services import LastOwnerError, has_other_owner


class BusinessMembershipInlineFormSet(BaseInlineFormSet):
    """Бизнесът не може да се запише без нито един owner."""

    def clean(self):
        super().clean()
        owners = 0
        for form in self.forms:
            if not hasattr(form, "cleaned_data") or not form.cleaned_data:
                continue
            if form.cleaned_data.get("DELETE"):
                continue
            if form.cleaned_data.get("role") == MembershipRole.OWNER:
                owners += 1
        if owners == 0:
            raise ValidationError(_("A business must have at least one owner."))


class BusinessMembershipInline(admin.TabularInline):
    model = BusinessMembership
    formset = BusinessMembershipInlineFormSet
    extra = 0
    autocomplete_fields = ("user",)
    readonly_fields = ("created_at",)


class BusinessAdminForm(forms.ModelForm):
    # Отметки вместо текстово поле „0,1,2…“ за ArrayField.
    working_days = forms.TypedMultipleChoiceField(
        label=_("working days"),
        choices=Weekday.choices,
        coerce=int,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Business
        fields = "__all__"


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    form = BusinessAdminForm
    list_display = ("name", "category", "city", "country", "currency", "created_at")
    list_filter = ("category", "country", "currency")
    search_fields = ("name", "city", "description")
    readonly_fields = ("created_at", "updated_at")
    inlines = (BusinessMembershipInline,)


class BusinessMembershipAdminForm(forms.ModelForm):
    class Meta:
        model = BusinessMembership
        fields = "__all__"

    def clean(self):
        cleaned = super().clean()
        instance = self.instance
        if instance.pk:
            original = BusinessMembership.objects.get(pk=instance.pk)
            losing_owner = original.role == MembershipRole.OWNER and (
                cleaned.get("role") != MembershipRole.OWNER
                or cleaned.get("business") != original.business
            )
            if losing_owner and not has_other_owner(original):
                raise LastOwnerError()
        return cleaned


@admin.register(BusinessMembership)
class BusinessMembershipAdmin(admin.ModelAdmin):
    form = BusinessMembershipAdminForm
    list_display = ("business", "user", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("business__name", "user__email")
    autocomplete_fields = ("user", "business")
    list_select_related = ("business", "user")
    readonly_fields = ("created_at",)
