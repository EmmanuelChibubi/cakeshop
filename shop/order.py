import datetime
import re
from decimal import Decimal

from .models import DeliveryZone, Order

MIN_DAYS = 2  # lead time for baking


def earliest_order_date():
    return datetime.date.today() + datetime.timedelta(days=MIN_DAYS)


def parse_needed_datetime(date_str, time_str):
    """Parse and validate needed_on date and needed_time (HH:MM)."""
    earliest = earliest_order_date()
    try:
        needed_on = datetime.date.fromisoformat((date_str or "").strip())
    except ValueError:
        needed_on = None
    if not needed_on or needed_on < earliest:
        return None, None, f"Cakes need at least {MIN_DAYS} days notice."

    try:
        needed_time = datetime.time.fromisoformat((time_str or "").strip())
    except ValueError:
        needed_time = None
    if not needed_time:
        return needed_on, None, "Please specify the time you need your cake."

    return needed_on, needed_time, None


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


def clean_phone(phone):
    return re.sub(r"\D", "", phone or "")[:20]


def create_cart_order(name, phone, email, address, pickup, zone, needed_on, needed_time, items, subtotal):
    delivery_fee = Decimal("0") if (pickup or not zone) else zone.fee
    return Order.objects.create(
        name=name.strip()[:80],
        phone=clean_phone(phone),
        email=(email or "").strip(),
        address="" if pickup else address.strip(),
        pickup=pickup,
        delivery_zone=None if pickup else zone,
        delivery_zone_name="" if (pickup or not zone) else zone.name,
        needed_on=needed_on,
        needed_time=needed_time,
        is_quote_request=False,
        priced=True,
        items=items,
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total=subtotal + delivery_fee,
        status="received",
    )


def create_inspo_order(name, phone, email, address, pickup, zone, needed_on, needed_time, cake_details, inspo_image=None):
    """Create an unpriced custom cake order from customer inspo/description."""
    delivery_fee = Decimal("0") if (pickup or not zone) else zone.fee
    summary = (cake_details or "").strip() or "Custom inspo cake"
    return Order.objects.create(
        name=name.strip()[:80],
        phone=clean_phone(phone),
        email=(email or "").strip(),
        address="" if pickup else address.strip(),
        pickup=pickup,
        delivery_zone=None if pickup else zone,
        delivery_zone_name="" if (pickup or not zone) else zone.name,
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
    )


def price_quote_order(order, cake_price):
    """Set the cake price on an inspo quote request and mark it ready for payment."""
    amount = Decimal(cake_price)
    if amount <= 0:
        raise ValueError("Cake price must be greater than zero.")
    order.subtotal = amount
    order.delivery_fee = Decimal("0") if order.pickup else (order.delivery_zone.fee if order.delivery_zone else order.delivery_fee)
    order.total = order.subtotal + order.delivery_fee
    order.priced = True
    if order.status == "quote_requested":
        order.status = "quoted"
    order.save()
    return order
