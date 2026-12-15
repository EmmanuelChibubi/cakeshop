from django.contrib import admin
from django.utils.html import format_html
from .models import BakeryCapacity, Product, DeliveryZone, Order, NotificationLog, GalleryItem
from .order import price_quote_order


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "price", "tiers", "active")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(DeliveryZone)
class DeliveryZoneAdmin(admin.ModelAdmin):
    list_display = ("name", "fee", "description", "active", "sort_order")
    list_editable = ("fee", "active", "sort_order")


@admin.register(BakeryCapacity)
class BakeryCapacityAdmin(admin.ModelAdmin):
    list_display = ("date", "max_orders", "max_deliveries", "morning_capacity",
                    "afternoon_capacity", "evening_capacity", "blocked", "blocked_reason")
    list_editable = ("max_orders", "max_deliveries", "morning_capacity",
                     "afternoon_capacity", "evening_capacity", "blocked", "blocked_reason")
    ordering = ("date",)


class NotificationLogInline(admin.TabularInline):
    model = NotificationLog
    extra = 0
    can_delete = False
    readonly_fields = ("channel", "recipient", "status_to", "result", "detail", "created")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("number", "name", "phone", "delivery_zone_name", "delivery_slot", "driver_name",
                    "needed_on", "needed_time", "priced", "total", "payment_status",
                    "production_status", "status")
    list_editable = ("status",)
    list_filter = ("status", "production_status", "payment_status", "priced", "is_quote_request",
                   "paid", "pickup", "delivery_zone", "delivery_slot", "needed_on")
    search_fields = ("number", "name", "phone")
    readonly_fields = ("number", "inspo_preview", "proof_preview", "items", "delivery_zone_name",
                       "total", "balance_due", "created", "paid")
    inlines = [NotificationLogInline]
    actions = ("approve_cancellation", "approve_change")

    def save_model(self, request, obj, form, change):
        if obj.is_quote_request and obj.status == "quote_requested" and obj.subtotal > 0:
            price_quote_order(obj, obj.subtotal)
        else:
            super().save_model(request, obj, form, change)

    @admin.action(description="Approve selected cancellation requests")
    def approve_cancellation(self, request, queryset):
        for order in queryset.filter(cancellation_requested=True):
            order.cancellation_approved = True
            order.status = "cancelled"
            order.refund_status = "pending" if order.paid else "none"
            order.save(update_fields=["cancellation_approved", "status", "refund_status"])

    @admin.action(description="Approve selected change requests")
    def approve_change(self, request, queryset):
        queryset.filter(change_requested=True).update(change_approved=True)

    def inspo_preview(self, obj):
        if obj.inspo_image:
            return format_html('<img src="{}" style="max-height:220px;border-radius:10px;">', obj.inspo_image.url)
        return "No inspo image uploaded"
    inspo_preview.short_description = "Inspo image preview"

    def proof_preview(self, obj):
        if obj.proof_of_delivery:
            return format_html('<img src="{}" style="max-height:220px;border-radius:10px;">', obj.proof_of_delivery.url)
        return "No delivery proof uploaded"
    proof_preview.short_description = "Delivery proof preview"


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
