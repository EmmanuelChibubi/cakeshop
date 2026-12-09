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
    number = models.CharField(max_length=12, unique=True, editable=False)
    name = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    pickup = models.BooleanField(default=False)
    delivery_zone = models.ForeignKey(DeliveryZone, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    delivery_zone_name = models.CharField(max_length=80, blank=True)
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
    paid = models.BooleanField(default=False)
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
