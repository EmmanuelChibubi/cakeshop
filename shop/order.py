import datetime
import re
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import BakeryCapacity, DeliveryZone, Order

MIN_DAYS = 2  # lead time for baking
CUSTOM_MIN_DAYS = 3


class CapacityUnavailable(Exception):
    pass


def earliest_order_date(min_days=MIN_DAYS):
    return datetime.date.today() + datetime.timedelta(days=min_days)


def parse_needed_datetime(date_str, time_str, min_days=MIN_DAYS):
    """Parse and validate needed_on date and needed_time (HH:MM)."""
    earliest = earliest_order_date(min_days)
    try:
        needed_on = datetime.date.fromisoformat((date_str or "").strip())
    except ValueError:
        needed_on = None
    if not needed_on or needed_on < earliest:
        return None, None, f"Cakes need at least {min_days} days notice."

    try:
        needed_time = datetime.time.fromisoformat((time_str or "").strip())
    except ValueError:
        needed_time = None
    if not needed_time:
        return needed_on, None, "Please specify the time you need your cake."

    return needed_on, needed_time, None


def reserve_capacity(needed_on, pickup, delivery_slot=""):
    """Lock a date's capacity row and reserve one order slot."""
    with transaction.atomic():
        capacity, _ = BakeryCapacity.objects.get_or_create(date=needed_on)
        capacity = BakeryCapacity.objects.select_for_update().get(pk=capacity.pk)
        if capacity.blocked:
            raise CapacityUnavailable(capacity.blocked_reason or "No orders are accepted on this date.")

        active_statuses = ["quote_requested", "quoted", "received", "baking", "ready"]
        active_orders = Order.objects.filter(needed_on=needed_on, status__in=active_statuses)
        if active_orders.count() >= capacity.max_orders:
            raise CapacityUnavailable("This date is fully booked. Please choose another date.")
        if not pickup:
            deliveries = active_orders.filter(pickup=False)
            if delivery_slot:
                slot_capacity = {
                    "morning": capacity.morning_capacity,
                    "afternoon": capacity.afternoon_capacity,
                    "evening": capacity.evening_capacity,
                }.get(delivery_slot)
                if slot_capacity is not None and deliveries.filter(delivery_slot=delivery_slot).count() >= slot_capacity:
                    raise CapacityUnavailable("This delivery slot is full. Please choose another slot.")
            if deliveries.count() >= capacity.max_deliveries:
                raise CapacityUnavailable("Delivery slots are full on this date. Please choose another date.")


def resolve_delivery(pickup, zone_id, address):
    """Validate pickup vs delivery zone + address and return (zone, delivery_fee, error)."""
    if pickup:
        return None, Decimal("0"), None

    if not (address or "").strip():
        return None, Decimal("0"), "Please fill in your delivery address."

    zones = DeliveryZone.objects.filter(active=True)
    if not zones.exists():
        return None, Decimal("0"), None

    zone = None
    zone_raw = str(zone_id or "").strip()
    if zone_raw.isdigit():
        zone = zones.filter(pk=int(zone_raw)).first()
    if not zone:
        return None, Decimal("0"), "Please select a delivery zone."

    return zone, zone.fee, None


def resolve_delivery_slot(pickup, slot):
    if pickup or not slot:
        return "", None
    if slot not in ("morning", "afternoon", "evening"):
        return "", "Please select a valid delivery slot."
    return slot, None


def clean_phone(phone):
    return re.sub(r"\D", "", phone or "")[:20]


def create_cart_order(name, phone, email, address, pickup, zone, needed_on, needed_time, items, subtotal,
                      delivery_slot="",
                      serving_count=None, allergens="", dietary_requirements="", cake_message="",
                      delivery_instructions="", recipient_name="", recipient_phone=""):
    delivery_fee = Decimal("0") if (pickup or not zone) else zone.fee
    with transaction.atomic():
        reserve_capacity(needed_on, pickup, delivery_slot)
        order = Order.objects.create(
            name=name.strip()[:80],
            phone=clean_phone(phone),
            email=(email or "").strip(),
            address="" if pickup else address.strip(),
            pickup=pickup,
            delivery_zone=None if pickup else zone,
            delivery_zone_name="" if (pickup or not zone) else zone.name,
            delivery_slot=delivery_slot,
            needed_on=needed_on,
            needed_time=needed_time,
            is_quote_request=False,
            priced=True,
            items=items,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total=subtotal + delivery_fee,
            status="received",
            production_status="pending",
            serving_count=serving_count,
            allergens=allergens.strip(),
            dietary_requirements=dietary_requirements.strip(),
            cake_message=cake_message.strip(),
            delivery_instructions=delivery_instructions.strip(),
            recipient_name=recipient_name.strip(),
            recipient_phone=clean_phone(recipient_phone),
        )
        order.deposit_amount = (order.total * Decimal("0.50")).quantize(Decimal("0.01"))
        order.save(update_fields=["deposit_amount", "balance_due"])
        return order


def create_inspo_order(name, phone, email, address, pickup, zone, needed_on, needed_time, cake_details,
                       delivery_slot="",
                       inspo_image=None, serving_count=None, allergens="", dietary_requirements="",
                       cake_message="", delivery_instructions="", recipient_name="", recipient_phone=""):
    """Create an unpriced custom cake order from customer inspo/description."""
    delivery_fee = Decimal("0") if (pickup or not zone) else zone.fee
    summary = (cake_details or "").strip() or "Custom inspo cake"
    with transaction.atomic():
        reserve_capacity(needed_on, pickup, delivery_slot)
        return Order.objects.create(
            name=name.strip()[:80],
            phone=clean_phone(phone),
            email=(email or "").strip(),
            address="" if pickup else address.strip(),
            pickup=pickup,
            delivery_zone=None if pickup else zone,
            delivery_zone_name="" if (pickup or not zone) else zone.name,
            delivery_slot=delivery_slot,
            needed_on=needed_on,
            needed_time=needed_time,
            is_quote_request=True,
            priced=False,
            cake_details=summary,
            inspo_image=inspo_image,
            items=[{"name": "Custom Inspo Cake", "note": summary[:120], "qty": 1}],
            subtotal=Decimal("0"),
            delivery_fee=delivery_fee,
            total=delivery_fee,
            status="quote_requested",
            production_status="pending",
            serving_count=serving_count,
            allergens=allergens.strip(),
            dietary_requirements=dietary_requirements.strip(),
            cake_message=cake_message.strip(),
            delivery_instructions=delivery_instructions.strip(),
            recipient_name=recipient_name.strip(),
            recipient_phone=clean_phone(recipient_phone),
        )


def price_quote_order(order, cake_price):
    """Set the cake price on an inspo quote request and mark it ready for payment."""
    amount = Decimal(cake_price)
    if amount <= 0:
        raise ValueError("Cake price must be greater than zero.")
    order.subtotal = amount
    order.delivery_fee = Decimal("0") if order.pickup else (order.delivery_zone.fee if order.delivery_zone else order.delivery_fee)
    order.total = order.subtotal + order.delivery_fee
    order.deposit_amount = (order.total * Decimal("0.50")).quantize(Decimal("0.01"))
    order.quote_expires_at = timezone.now() + datetime.timedelta(days=3)
    order.priced = True
    if order.status == "quote_requested":
        order.status = "quoted"
    order.save()
    return order
