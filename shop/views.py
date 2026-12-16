import json, re
import datetime
import secrets
from decimal import Decimal
import requests
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Q
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .models import Product, DeliveryZone, Order, GalleryItem
from .order import (
    MIN_DAYS,
    CUSTOM_MIN_DAYS,
    CapacityUnavailable,
    create_cart_order,
    create_inspo_order,
    earliest_order_date,
    parse_needed_datetime,
    resolve_delivery,
    resolve_delivery_slot,
)

TIER_PRICE = Decimal("150")
FLAVOURS = {"vanilla": ("#f3e5ab", 0), "chocolate": ("#5a3825", 20), "red velvet": ("#9b1c2e", 30), "strawberry": ("#f4a6b7", 20)}
TOPPERS = {"none": 0, "berries": 40, "flowers": 60, "candles": 15}

def robots_txt(r):
    site_url = settings.SITE_URL.rstrip("/")
    return HttpResponse(
        f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n",
        content_type="text/plain",
    )


def home(r):
    return render(r, "home.html", {
        "products": Product.objects.filter(active=True),
        "gallery_items": GalleryItem.objects.filter(featured=True)[:4],
        "zones": DeliveryZone.objects.filter(active=True),
    })


def about(r):
    return render(r, "about.html", {
        "zones": DeliveryZone.objects.filter(active=True),
        "gallery_count": GalleryItem.objects.count(),
    })


def gallery(r):
    cat = (r.GET.get("category") or "").strip()
    valid_cats = dict(GalleryItem.CATEGORIES)
    items = GalleryItem.objects.all()
    if cat in valid_cats:
        items = items.filter(category=cat)
    else:
        cat = ""
    return render(r, "gallery.html", {
        "items": items,
        "categories": GalleryItem.CATEGORIES,
        "active_category": cat,
    })

def product(r, slug):
    p = get_object_or_404(Product, slug=slug, active=True)
    return render(r, "product.html", {"p": p, "cfg": json.dumps(p.config())})

def design(r):
    return render(r, "design.html", {"flavours": FLAVOURS, "toppers": TOPPERS, "tier_price": TIER_PRICE})

def _lines(r):
    cart = r.session.get("cart", [])
    return cart, sum(Decimal(i["price"]) * i["qty"] for i in cart)

def cart(r):
    items, total = _lines(r)
    return render(r, "cart.html", {"items": items, "total": total})

@require_POST
def cart_add(r):
    d, cart_ = r.POST, r.session.get("cart", [])
    note = d.get("note", "")[:80]
    if d.get("slug"):
        p = get_object_or_404(Product, slug=d["slug"], active=True)
        item = dict(name=p.name, price=str(p.price), qty=1, cfg=p.config(), note=note)
    else:
        t = min(max(int(d.get("tiers", 1) or 1), 1), 3)
        f, tp, fr = d.get("flavour", ""), d.get("topper", ""), d.get("frosting", "")
        if f not in FLAVOURS or tp not in TOPPERS or not re.fullmatch(r"#[0-9a-fA-F]{6}", fr):
            return redirect("design")
        price = TIER_PRICE * t + FLAVOURS[f][1] + TOPPERS[tp]
        item = dict(name=f"Custom {t}-tier {f} cake", price=str(price), qty=1, note=note,
                    cfg=dict(tiers=t, sponge=FLAVOURS[f][0], frosting=fr, topper=tp))
    cart_.append(item)
    r.session["cart"] = cart_
    return redirect("cart")

@require_POST
def cart_remove(r, i):
    c = r.session.get("cart", [])
    if 0 <= i < len(c):
        c.pop(i)
        r.session["cart"] = c
    return redirect("cart")

@require_POST
def cart_update(r, i):
    cart = r.session.get("cart", [])
    if 0 <= i < len(cart):
        try:
            qty = min(max(int(r.POST.get("qty", 1)), 1), 20)
        except (TypeError, ValueError):
            qty = 1
        cart[i]["qty"] = qty
        cart[i]["note"] = (r.POST.get("note") or "")[:80]
        r.session["cart"] = cart
    return redirect("cart")

def checkout(r):
    items, subtotal = _lines(r)
    if not items:
        return redirect("home")
    zones = list(DeliveryZone.objects.filter(active=True))
    earliest = earliest_order_date()
    if r.method == "POST":
        d = r.POST
        pickup = d.get("pickup") == "1"
        needed_on, needed_time, time_err = parse_needed_datetime(d.get("needed_on"), d.get("needed_time"))
        zone, _, deliv_err = resolve_delivery(pickup, d.get("delivery_zone"), d.get("address"))
        delivery_slot, slot_err = resolve_delivery_slot(pickup, d.get("delivery_slot"))
        if time_err:
            messages.error(r, time_err)
        elif not (d.get("name") or "").strip() or not (d.get("phone") or "").strip():
            messages.error(r, "Please fill in your name and phone number.")
        elif deliv_err or slot_err:
            if slot_err:
                messages.error(r, slot_err)
            else:
                messages.error(r, deliv_err)
        else:
            try:
                o = create_cart_order(
                    name=d["name"],
                    phone=d["phone"],
                    email=d.get("email", ""),
                    address=d.get("address", ""),
                    pickup=pickup,
                    zone=zone,
                    needed_on=needed_on,
                    needed_time=needed_time,
                    items=items,
                    subtotal=subtotal,
                    delivery_slot=delivery_slot,
                    serving_count=_positive_int(d.get("serving_count")),
                    allergens=d.get("allergens", ""),
                    dietary_requirements=d.get("dietary_requirements", ""),
                    cake_message=d.get("cake_message", ""),
                    delivery_instructions=d.get("delivery_instructions", ""),
                    recipient_name=d.get("recipient_name", ""),
                    recipient_phone=d.get("recipient_phone", ""),
                )
            except CapacityUnavailable as exc:
                messages.error(r, str(exc))
                return render(r, "checkout.html", {
                    "items": items, "subtotal": subtotal, "total": subtotal,
                    "zones": zones, "earliest": earliest.isoformat(),
                })
            r.session["cart"] = []
            payment_mode = d.get("payment_mode", "deposit")
            if payment_mode not in ("deposit", "full", "on_delivery"):
                payment_mode = "deposit"
            return redirect(f"{reverse('pay', args=[o.number])}?mode={payment_mode}")
    return render(r, "checkout.html", {
        "items": items,
        "subtotal": subtotal,
        "total": subtotal,
        "zones": zones,
        "earliest": earliest.isoformat(),
    })


def inspo(r):
    zones = list(DeliveryZone.objects.filter(active=True))
    earliest = earliest_order_date(CUSTOM_MIN_DAYS)
    if r.method == "POST":
        d = r.POST
        pickup = d.get("pickup") == "1"
        cake_details = (d.get("cake_details") or "").strip()
        inspo_image = r.FILES.get("inspo_image")
        needed_on, needed_time, time_err = parse_needed_datetime(
            d.get("needed_on"), d.get("needed_time"), CUSTOM_MIN_DAYS
        )
        zone, _, deliv_err = resolve_delivery(pickup, d.get("delivery_zone"), d.get("address"))
        delivery_slot, slot_err = resolve_delivery_slot(pickup, d.get("delivery_slot"))
        if time_err:
            messages.error(r, time_err)
        elif not (d.get("name") or "").strip() or not (d.get("phone") or "").strip():
            messages.error(r, "Please fill in your name and phone number.")
        elif not cake_details and not inspo_image:
            messages.error(r, "Please upload an inspo photo or describe the kind of cake you want.")
        elif deliv_err or slot_err:
            if slot_err:
                messages.error(r, slot_err)
            else:
                messages.error(r, deliv_err)
        else:
            try:
                o = create_inspo_order(
                    name=d["name"],
                    phone=d["phone"],
                    email=d.get("email", ""),
                    address=d.get("address", ""),
                    pickup=pickup,
                    zone=zone,
                    needed_on=needed_on,
                    needed_time=needed_time,
                    cake_details=cake_details,
                    inspo_image=inspo_image,
                    delivery_slot=delivery_slot,
                    serving_count=_positive_int(d.get("serving_count")),
                    allergens=d.get("allergens", ""),
                    dietary_requirements=d.get("dietary_requirements", ""),
                    cake_message=d.get("cake_message", ""),
                    delivery_instructions=d.get("delivery_instructions", ""),
                    recipient_name=d.get("recipient_name", ""),
                    recipient_phone=d.get("recipient_phone", ""),
                )
            except CapacityUnavailable as exc:
                messages.error(r, str(exc))
                return render(r, "inspo.html", {
                    "zones": zones, "earliest": earliest.isoformat(),
                })
            messages.success(r, f"Inspo request {o.number} received! Our baker will price your cake and notify you.")
            return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    return render(r, "inspo.html", {"zones": zones, "earliest": earliest.isoformat()})

def _lenco_headers():
    return {
        "Authorization": f"Bearer {settings.LENCO_API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _lenco_amount(o, mode):
    if o.payment_status == "deposit_paid":
        return o.balance_due
    if mode == "deposit" and o.deposit_amount > 0:
        return o.deposit_amount
    return o.total


def _mark_lenco_success(o):
    now = datetime.datetime.now(datetime.timezone.utc)
    if o.lenco_mode == "deposit" and o.payment_status != "deposit_paid":
        o.payment_status = "deposit_paid"
        o.deposit_paid_at = now
    elif o.payment_status == "deposit_paid" or o.lenco_mode == "full":
        o.paid = True
        o.payment_status = "paid"
        o.paid_at = now
    o.save(update_fields=["paid", "payment_status", "deposit_paid_at", "paid_at", "balance_due"])


def _check_lenco_collection(o):
    if not (settings.LENCO_API_KEY and o.lenco_reference):
        return False
    try:
        res = requests.get(
            f"{settings.LENCO_API_URL.rstrip('/')}/collections/status/{o.lenco_reference}",
            headers=_lenco_headers(),
            timeout=15,
        )
        res.raise_for_status()
        payload = res.json()
    except (requests.RequestException, ValueError):
        return False
    data = payload.get("data") or {}
    status = str(data.get("status") or "").lower()
    o.lenco_status = status
    o.lenco_message = str(data.get("reasonForFailure") or payload.get("message") or "")[:255]
    o.lenco_updated_at = datetime.datetime.now(datetime.timezone.utc)
    if status == "successful":
        _mark_lenco_success(o)
    o.save(update_fields=["lenco_status", "lenco_message", "lenco_updated_at"])
    return status == "successful"


def _initiate_lenco_collection(o, amount, mode, operator, phone):
    reference = f"{o.number}-{mode}-{secrets.token_hex(3)}"
    body = {
        "amount": float(amount),
        "reference": reference,
        "phone": phone,
        "operator": operator,
        "country": "zm",
        "bearer": "merchant",
    }
    res = requests.post(
        f"{settings.LENCO_API_URL.rstrip('/')}/collections/mobile-money",
        json=body,
        headers=_lenco_headers(),
        timeout=15,
    )
    res.raise_for_status()
    payload = res.json()
    data = payload.get("data") or {}
    status = str(data.get("status") or "").lower()
    if not payload.get("status") or not data:
        raise ValueError(payload.get("message") or "Lenco did not accept the payment prompt.")
    o.lenco_reference = reference
    o.lenco_status = status
    o.lenco_message = str(payload.get("message") or "")[:255]
    o.lenco_amount = amount
    o.lenco_mode = mode
    o.lenco_updated_at = datetime.datetime.now(datetime.timezone.utc)
    o.save(update_fields=[
        "lenco_reference", "lenco_status", "lenco_message", "lenco_amount",
        "lenco_mode", "lenco_updated_at",
    ])
    return status


def _lenco_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("260") and len(digits) == 12:
        digits = "0" + digits[3:]
    if len(digits) != 10 or not digits.startswith("0"):
        return ""
    return digits

def pay(r, number):
    o = get_object_or_404(Order, number=number)
    if not o.priced:
        messages.info(r, "This custom cake order is awaiting a price quote from our baker.")
        return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    if o.paid:
        return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    mode = r.GET.get("mode", "")
    if mode == "on_delivery":
        return render(r, "pay_manual.html", {
            "o": o,
            "amount": o.total,
            "mode": mode,
            "mobile_money_number": settings.MOBILE_MONEY_NUMBER,
            "mobile_money_name": settings.MOBILE_MONEY_NAME,
            "mobile_money_provider": settings.MOBILE_MONEY_PROVIDER,
        })
    amount = _lenco_amount(o, mode)
    if r.method == "POST" and mode != "on_delivery":
        operator = (r.POST.get("operator") or "").lower()
        phone = _lenco_phone(r.POST.get("phone"))
        if operator not in ("airtel", "mtn"):
            messages.error(r, "Please select Airtel or MTN.")
        elif not phone:
            messages.error(r, "Enter a valid Zambia mobile-money phone number.")
        elif not settings.LENCO_API_KEY:
            messages.error(r, "Lenco payment is not configured. Contact the bakery.")
        else:
            try:
                status = _initiate_lenco_collection(o, amount, mode, operator, phone)
                if status == "pay-offline":
                    messages.success(r, "A mobile-money prompt has been sent to your phone.")
                else:
                    messages.info(r, f"Lenco payment status: {status}.")
            except (requests.RequestException, ValueError, KeyError, TypeError):
                messages.error(r, "Lenco could not send the payment prompt. Please try again.")
    if o.lenco_reference:
        _check_lenco_collection(o)
        if o.payment_status == "paid" or (o.payment_status == "deposit_paid" and mode == "deposit"):
            return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    return render(r, "pay_manual.html", {
        "o": o,
        "amount": amount,
        "mode": mode,
        "lenco_configured": bool(settings.LENCO_API_KEY),
        "lenco_status": o.lenco_status,
        "lenco_message": o.lenco_message,
        "mobile_money_number": settings.MOBILE_MONEY_NUMBER,
        "mobile_money_name": settings.MOBILE_MONEY_NAME,
        "mobile_money_provider": settings.MOBILE_MONEY_PROVIDER,
    })

@csrf_exempt
def lenco_webhook(r):
    if r.method != "POST":
        return HttpResponse(status=405)
    try:
        payload = json.loads(r.body)
        ref = payload["data"]["reference"]
    except (ValueError, KeyError, TypeError):
        return HttpResponse(status=400)
    o = Order.objects.filter(lenco_reference=ref).first()
    if o:
        _check_lenco_collection(o)
    return HttpResponse(status=200)

def track(r):
    o, number, phone = None, r.GET.get("number", "").strip().upper(), re.sub(r"\D", "", r.GET.get("phone", ""))
    if number:
        o = Order.objects.filter(number=number, phone=phone).first()
        if not o:
            messages.error(r, "No order matches that number and phone.")
    if o and o.is_quote_request:
        steps = ["quote_requested", "quoted", "received", "baking", "ready", "delivered"]
    else:
        steps = ["received", "baking", "ready", "delivered"]
    labels = dict(Order.STATUS)
    step_items = [(s, "Quoted" if s == "quoted" else labels.get(s, s.title())) for s in steps]
    return render(r, "track.html", {
        "o": o,
        "steps": steps,
        "step_items": step_items,
        "reached": steps.index(o.status) if o and o.status in steps else -1,
    })


def _find_order_for_request(r):
    number = (r.POST.get("number") or "").strip().upper()
    phone = re.sub(r"\D", "", r.POST.get("phone", ""))
    return Order.objects.filter(number=number, phone=phone).first()


@require_POST
def cancel_order(r):
    o = _find_order_for_request(r)
    if not o:
        messages.error(r, "No order matches that number and phone.")
    elif o.status in ("delivered", "cancelled"):
        messages.error(r, "This order can no longer be cancelled.")
    elif o.cancellation_requested:
        messages.info(r, "Your cancellation request has already been submitted.")
    else:
        o.cancellation_requested = True
        o.cancellation_reason = (r.POST.get("reason") or "").strip()[:500]
        o.refund_status = "pending" if o.paid else "none"
        o.save(update_fields=["cancellation_requested", "cancellation_reason", "refund_status"])
        messages.success(r, "Cancellation request submitted. The bakery will review it.")
    return redirect(f"{reverse('track')}?number={r.POST.get('number','')}&phone={r.POST.get('phone','')}")


@require_POST
def change_order(r):
    o = _find_order_for_request(r)
    if not o:
        messages.error(r, "No order matches that number and phone.")
    elif o.status in ("delivered", "cancelled"):
        messages.error(r, "This order can no longer be changed.")
    else:
        o.change_requested = True
        o.change_request = (r.POST.get("request") or "").strip()[:500]
        o.save(update_fields=["change_requested", "change_request"])
        messages.success(r, "Change request submitted. The bakery will review it.")
    return redirect(f"{reverse('track')}?number={r.POST.get('number','')}&phone={r.POST.get('phone','')}")


def _positive_int(value):
    try:
        value = int(value)
        return value if 1 <= value <= 500 else None
    except (TypeError, ValueError):
        return None


@staff_member_required
def production(r):
    today = datetime.date.today()
    tomorrow = today + datetime.timedelta(days=1)
    active = Q(status__in=["quote_requested", "quoted", "received", "baking", "ready"])
    sections = [
        ("Due today", Order.objects.filter(active, needed_on=today).order_by("needed_time", "number")),
        ("Due tomorrow", Order.objects.filter(active, needed_on=tomorrow).order_by("needed_time", "number")),
        ("Pending quotes", Order.objects.filter(status="quote_requested").order_by("needed_on")),
        ("Unpaid orders", Order.objects.filter(active, payment_status="unpaid").order_by("needed_on")),
        ("Change requests", Order.objects.filter(change_requested=True, change_approved=False).order_by("needed_on")),
        ("Cancellation requests", Order.objects.filter(cancellation_requested=True, cancellation_approved=False).order_by("needed_on")),
    ]
    return render(r, "production.html", {"sections": sections})
