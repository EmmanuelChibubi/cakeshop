import secrets
from decimal import Decimal
from django.db import models


class Product(models.Model):
    name = models.CharField(max_length=80)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    tiers = models.PositiveSmallIntegerField(default=1)
    sponge_color = models.CharField(max_length=7, default="#f3e5ab")
    frosting_color = models.CharField(max_length=7, default="#ffffff")
    topper = models.CharField(max_length=10, default="none")
    image = models.ImageField(upload_to="cakes/", blank=True, null=True)
    active = models.BooleanField(default=True)

    def config(self):
        return dict(tiers=self.tiers, sponge=self.sponge_color, frosting=self.frosting_color, topper=self.topper)

    def __str__(self): return self.name


class DeliveryZone(models.Model):
    name = models.CharField(max_length=80, unique=True)
    fee = models.DecimalField(max_digits=8, decimal_places=2)
    description = models.CharField(max_length=160, blank=True)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.name} (K{self.fee:.0f})"


class BakeryCapacity(models.Model):
    date = models.DateField(unique=True)
    max_orders = models.PositiveSmallIntegerField(default=10)
    max_deliveries = models.PositiveSmallIntegerField(default=6)
    morning_capacity = models.PositiveSmallIntegerField(default=2)
    afternoon_capacity = models.PositiveSmallIntegerField(default=2)
    evening_capacity = models.PositiveSmallIntegerField(default=2)
    blocked = models.BooleanField(default=False)
    blocked_reason = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ["date"]
        verbose_name_plural = "bakery capacities"

    def __str__(self):
        return f"{self.date} ({self.max_orders} orders)"


class Order(models.Model):
    STATUS = [
        ("quote_requested", "Awaiting Quote"),
        ("quoted", "Quoted — Ready to Pay"),
        ("received", "Received"),
        ("baking", "Baking"),
        ("ready", "Ready"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]
    PAYMENT_STATUS = [
        ("unpaid", "Unpaid"),
        ("deposit_paid", "Deposit paid"),
        ("paid", "Paid"),
        ("refunded", "Refunded"),
    ]
    PRODUCTION_STATUS = [
        ("pending", "Pending confirmation"),
        ("confirmed", "Confirmed"),
        ("in_production", "In production"),
        ("quality_check", "Quality check"),
        ("ready", "Ready"),
        ("out_for_delivery", "Out for delivery"),
        ("delivered", "Delivered"),
    ]
    REFUND_STATUS = [
        ("none", "No refund"),
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("processed", "Processed"),
    ]
    DELIVERY_SLOT = [
        ("morning", "Morning"),
        ("afternoon", "Afternoon"),
        ("evening", "Evening"),
    ]
    number = models.CharField(max_length=12, unique=True, editable=False)
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    pickup = models.BooleanField(default=False)
    delivery_zone = models.ForeignKey(DeliveryZone, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    delivery_zone_name = models.CharField(max_length=80, blank=True)
    delivery_slot = models.CharField(max_length=10, choices=DELIVERY_SLOT, blank=True)
    driver_name = models.CharField(max_length=80, blank=True)
    proof_of_delivery = models.ImageField(upload_to="delivery-proof/", blank=True, null=True)
    needed_on = models.DateField()
    needed_time = models.TimeField(null=True, blank=True)
    is_quote_request = models.BooleanField(default=False)
    priced = models.BooleanField(default=True)
    cake_details = models.TextField(blank=True)
    inspo_image = models.ImageField(upload_to="inspo/", blank=True, null=True)
    items = models.JSONField()
    subtotal = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=9, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS, default="received")
    production_status = models.CharField(max_length=20, choices=PRODUCTION_STATUS, default="pending")
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS, default="unpaid")
    paid = models.BooleanField(default=False)
    deposit_amount = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    balance_due = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    deposit_paid_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    lenco_reference = models.CharField(max_length=100, blank=True)
    lenco_status = models.CharField(max_length=30, blank=True)
    lenco_message = models.CharField(max_length=255, blank=True)
    lenco_amount = models.DecimalField(max_digits=9, decimal_places=2, default=0)
    lenco_mode = models.CharField(max_length=20, blank=True)
    lenco_updated_at = models.DateTimeField(null=True, blank=True)
    quote_expires_at = models.DateTimeField(null=True, blank=True)
    serving_count = models.PositiveSmallIntegerField(null=True, blank=True)
    allergens = models.TextField(blank=True)
    dietary_requirements = models.CharField(max_length=160, blank=True)
    cake_message = models.CharField(max_length=120, blank=True)
    delivery_instructions = models.TextField(blank=True)
    recipient_name = models.CharField(max_length=80, blank=True)
    recipient_phone = models.CharField(max_length=20, blank=True)
    cancellation_requested = models.BooleanField(default=False)
    cancellation_reason = models.TextField(blank=True)
    cancellation_approved = models.BooleanField(default=False)
    refund_status = models.CharField(max_length=20, choices=REFUND_STATUS, default="none")
    change_requested = models.BooleanField(default=False)
    change_request = models.TextField(blank=True)
    change_approved = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    def save(self, *a, **k):
        if not self.number:
            self.number = "CK-" + secrets.token_hex(3).upper()
        old_status = None
        update_fields = k.get("update_fields")
        if self.pk and (update_fields is None or "status" in update_fields):
            old_status = Order.objects.filter(pk=self.pk).values_list("status", flat=True).first()

        if self.is_quote_request and Decimal(self.subtotal or 0) > 0:
            self.priced = True
            self.total = Decimal(self.subtotal) + Decimal(self.delivery_fee or 0)
            if self.status == "quote_requested":
                self.status = "quoted"

        if self.payment_status == "paid":
            self.paid = True
        elif self.paid:
            self.payment_status = "paid"
        if self.payment_status == "paid":
            self.balance_due = Decimal("0")
        elif self.payment_status == "deposit_paid":
            self.balance_due = max(Decimal(self.total or 0) - Decimal(self.deposit_amount or 0), Decimal("0"))
        else:
            self.balance_due = Decimal(self.total or 0)

        super().save(*a, **k)
        if old_status is not None and old_status != self.status:
            from .notifications import notify_order_status
            notify_order_status(self)

    def __str__(self): return self.number


class NotificationLog(models.Model):
    CHANNELS = [("email", "Email"), ("sms", "SMS")]
    RESULTS = [("sent", "Sent"), ("skipped", "Skipped"), ("failed", "Failed")]
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="notifications")
    channel = models.CharField(max_length=10, choices=CHANNELS)
    recipient = models.CharField(max_length=120, blank=True)
    status_to = models.CharField(max_length=20)
    result = models.CharField(max_length=10, choices=RESULTS)
    detail = models.CharField(max_length=255, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.order.number} [{self.channel}] -> {self.status_to} ({self.result})"


class GalleryItem(models.Model):
    CATEGORIES = [
        ("corporate", "Corporate Event"),
        ("wedding", "Wedding"),
        ("birthday", "Birthday & Celebration"),
        ("custom", "Custom Inspo"),
    ]
    title = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORIES, default="corporate")
    client_or_event = models.CharField(max_length=120, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="gallery/")
    event_date = models.DateField(null=True, blank=True)
    featured = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "-event_date", "-id"]

    def __str__(self):
        return self.title
