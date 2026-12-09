from django.contrib import admin
from django.utils.html import format_html
from .models import Product, DeliveryZone, Order, NotificationLog, GalleryItem


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "tiers", "active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "fee", "description", "active", "sort_order")
    list_editable = ("fee", "active", "sort_order")


class NotificationLogInline(admin.TabularInline):
    model = NotificationLog
    extra = 0
    can_delete = False
    readonly_fields = ("channel", "recipient", "status_to", "result", "detail", "created")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "name", "phone", "delivery_zone_name", "needed_on", "needed_time", "priced", "total", "paid", "status")
    list_editable = ("status",)
    list_filter = ("status", "priced", "is_quote_request", "paid", "pickup", "delivery_zone", "needed_on")
    search_fields = ("number", "name", "phone")
    readonly_fields = ("number", "inspo_preview", "items", "delivery_fee", "delivery_zone_name", "total", "created")
    inlines = [NotificationLogInline]

    def inspo_preview(self, obj):
        if obj.inspo_image:
            return format_html('<img src="{}" style="max-height:220px;border-radius:10px;">', obj.inspo_image.url)
        return "No inspo image uploaded"
    inspo_preview.short_description = "Inspo image preview"


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("order", "channel", "recipient", "status_to", "result", "detail", "created")
    list_filter = ("channel", "result", "status_to")
    search_fields = ("order__number", "recipient", "detail")
    readonly_fields = ("order", "channel", "recipient", "status_to", "result", "detail", "created")

    def has_add_permission(self, request):
        return False


@admin.register(GalleryItem)
class GalleryItemAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "client_or_event", "event_date", "featured", "sort_order")
    list_editable = ("featured", "sort_order")
    list_filter = ("category", "featured")
    search_fields = ("title", "client_or_event", "description")
    readonly_fields = ("image_preview",)

    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="max-height:220px;border-radius:10px;">', obj.image.url)
        return "No image"
    image_preview.short_description = "Preview"
