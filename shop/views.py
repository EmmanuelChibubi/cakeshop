import json, re
from decimal import Decimal
import requests
from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .models import Product, DeliveryZone, Order, GalleryItem
from .order import (
    MIN_DAYS,
    create_cart_order,
    create_inspo_order,
    earliest_order_date,
    parse_needed_datetime,
    resolve_delivery,
)

TIER_PRICE = Decimal("150")
FLAVOURS = {"vanilla": ("#f3e5ab", 0), "chocolate": ("#5a3825", 20), "red velvet": ("#9b1c2e", 30), "strawberry": ("#f4a6b7", 20)}
TOPPERS = {"none": 0, "berries": 40, "flowers": 60, "candles": 15}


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
        if time_err:
            messages.error(r, time_err)
        elif not (d.get("name") or "").strip() or not (d.get("phone") or "").strip():
            messages.error(r, "Please fill in your name and phone number.")
        elif deliv_err:
            messages.error(r, deliv_err)
        else:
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
            )
            r.session["cart"] = []
            return redirect("pay", number=o.number)
    return render(r, "checkout.html", {
        "items": items,
        "subtotal": subtotal,
        "total": subtotal,
        "zones": zones,
        "earliest": earliest.isoformat(),
    })


def inspo(r):
    zones = list(DeliveryZone.objects.filter(active=True))
    earliest = earliest_order_date()
    if r.method == "POST":
        d = r.POST
        pickup = d.get("pickup") == "1"
        cake_details = (d.get("cake_details") or "").strip()
        inspo_image = r.FILES.get("inspo_image")
        needed_on, needed_time, time_err = parse_needed_datetime(d.get("needed_on"), d.get("needed_time"))
        zone, _, deliv_err = resolve_delivery(pickup, d.get("delivery_zone"), d.get("address"))
        if time_err:
            messages.error(r, time_err)
        elif not (d.get("name") or "").strip() or not (d.get("phone") or "").strip():
            messages.error(r, "Please fill in your name and phone number.")
        elif not cake_details and not inspo_image:
            messages.error(r, "Please upload an inspo photo or describe the kind of cake you want.")
        elif deliv_err:
            messages.error(r, deliv_err)
        else:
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
            )
            messages.success(r, f"Inspo request {o.number} received! Our baker will price your cake and notify you.")
            return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    return render(r, "inspo.html", {"zones": zones, "earliest": earliest.isoformat()})

def _confirm(o):
    """Ask Flutterwave directly; never trust the browser or webhook body alone."""
    try:
        res = requests.get("https://api.flutterwave.com/v3/transactions/verify_by_reference",
            params={"tx_ref": o.number}, headers={"Authorization": f"Bearer {settings.FLW_SECRET_KEY}"}, timeout=15).json()
        data = res.get("data") or {}
        if data.get("status") == "successful" and Decimal(str(data.get("amount", 0))) >= o.total and data.get("currency") == settings.CURRENCY:
            o.paid = True
            o.save(update_fields=["paid"])
    except (requests.RequestException, ValueError):
        pass
    return o.paid

def pay(r, number):
    o = get_object_or_404(Order, number=number)
    if not o.priced:
        messages.info(r, "This custom cake order is awaiting a price quote from our baker.")
        return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    if o.paid:
        return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")
    if settings.FLW_SECRET_KEY:
        body = {"tx_ref": o.number, "amount": str(o.total), "currency": settings.CURRENCY,
                "redirect_url": settings.SITE_URL + reverse("callback"),
                "customer": {"email": o.email or "customer@example.com", "phonenumber": o.phone, "name": o.name},
                "customizations": {"title": "Messack Bakes"}}
        try:
            res = requests.post("https://api.flutterwave.com/v3/payments", json=body,
                headers={"Authorization": f"Bearer {settings.FLW_SECRET_KEY}"}, timeout=15).json()
            return redirect(res["data"]["link"])
        except (requests.RequestException, KeyError, ValueError, TypeError):
            messages.error(r, "Payment provider is unavailable. Your order is saved; try again shortly.")
    return render(r, "pay_manual.html", {"o": o})

def callback(r):
    o = Order.objects.filter(number=r.GET.get("tx_ref", "")).first()
    if not o:
        return redirect("home")
    if r.GET.get("status") in ("successful", "completed"):
        _confirm(o)
    return redirect(f"{reverse('track')}?number={o.number}&phone={o.phone}")

@csrf_exempt
def webhook(r):
    if not settings.FLW_HASH or r.headers.get("verif-hash") != settings.FLW_HASH:
        return HttpResponse(status=401)
    try:
        ref = json.loads(r.body)["data"]["tx_ref"]
    except (ValueError, KeyError, TypeError):
        return HttpResponse(status=400)
    o = Order.objects.filter(number=ref).first()
    if o and not o.paid:
        _confirm(o)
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
