import logging
import re
import requests
from django.conf import settings
from django.core.mail import send_mail
from django.urls import reverse

logger = logging.getLogger(__name__)


def format_phone_e164(phone):
    """Normalize a stored phone number to E.164 when possible."""
    raw = (phone or "").strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        return "+" + digits
    code = (getattr(settings, "SMS_DEFAULT_COUNTRY_CODE", "") or "").strip()
    code_digits = code.lstrip("+")
    if digits.startswith("0") and code:
        return f"+{code_digits}{digits[1:]}"
    if code and len(digits) == 9 and not digits.startswith(code_digits):
        return f"+{code_digits}{digits}"
    return "+" + digits


def build_status_messages(order):
    """Build email subject, email body, and SMS body for an order's current status."""
    label = order.get_status_display()
    track_url = f"{settings.SITE_URL.rstrip('/')}{reverse('track')}?number={order.number}&phone={order.phone}"

    if order.status == "quote_requested":
        note = "We received your custom cake inspo! Our baker will review it and send you a quote shortly."
    elif order.status == "quoted":
        note = f"Your custom cake has been priced at {settings.CURRENCY} {order.total}. You can now complete payment online."
    elif order.status == "baking":
        note = "Your cake is now being baked! We'll let you know as soon as it's ready."
    elif order.status == "ready":
        if order.pickup:
            note = "Your cake is ready for collection."
        else:
            zone = f" ({order.delivery_zone_name})" if order.delivery_zone_name else ""
            note = f"Your cake is ready and scheduled for delivery{zone}."
    elif order.status == "delivered":
        note = "Your order has been completed and delivered. Thank you for choosing Messack Bakes!"
    elif order.status == "cancelled":
        note = "Your order has been cancelled. Please contact us if you have any questions."
    else:
        note = f"Your order status is now {label}."

    needed_when = f"{order.needed_on}" + (f" at {order.needed_time.strftime('%H:%M')}" if order.needed_time else "")
    total_line = f"Total: {settings.CURRENCY} {order.total}\n" if order.priced else "Total: Awaiting baker quote\n"

    subject = f"Order {order.number} is {label} — Messack Bakes"
    email_body = (
        f"Hi {order.name},\n\n"
        f"{note}\n\n"
        f"Order number: {order.number}\n"
        f"Status: {label}\n"
        f"Needed on: {needed_when}\n"
        f"{total_line}"
        f"Track your order: {track_url}\n"
    )
    sms_body = f"Messack Bakes: Order {order.number} is now {label}. {note} Track: {track_url}"
    return subject, email_body, sms_body


def send_email_notification(order, subject, body):
    """Send an order status email. Returns (result, recipient, detail)."""
    if not order.email:
        return "skipped", "", "No email address on order"
    try:
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [order.email], fail_silently=False)
        return "sent", order.email, ""
    except Exception as exc:
        logger.exception("Failed sending order email for %s", order.number)
        return "failed", order.email, str(exc)[:255]


def send_sms_notification(order, message):
    """Send an order status SMS via the configured SMS_BACKEND. Returns (result, recipient, detail)."""
    to = format_phone_e164(order.phone)
    if not to:
        return "skipped", "", "No phone number on order"

    backend = (getattr(settings, "SMS_BACKEND", "") or "").strip().lower()
    if not backend or backend == "none":
        return "skipped", to, "SMS backend not configured"

    try:
        if backend == "console":
            logger.info("SMS to %s: %s", to, message)
            return "sent", to, "console"

        if backend == "twilio":
            sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
            token = getattr(settings, "TWILIO_AUTH_TOKEN", "")
            from_num = getattr(settings, "TWILIO_FROM_NUMBER", "")
            if not (sid and token and from_num):
                return "skipped", to, "Twilio credentials incomplete"
            resp = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                auth=(sid, token),
                data={"To": to, "From": from_num, "Body": message},
                timeout=10,
            )
            resp.raise_for_status()
            msg_sid = resp.json().get("sid", "")
            return "sent", to, f"twilio:{msg_sid}"[:255]

        if backend == "africastalking":
            username = getattr(settings, "AT_USERNAME", "")
            api_key = getattr(settings, "AT_API_KEY", "")
            sender_id = getattr(settings, "AT_SENDER_ID", "")
            if not (username and api_key):
                return "skipped", to, "Africa's Talking credentials incomplete"
            url = (
                "https://api.sandbox.africastalking.com/version1/messaging"
                if username == "sandbox"
                else "https://api.africastalking.com/version1/messaging"
            )
            payload = {"username": username, "to": to, "message": message}
            if sender_id:
                payload["from"] = sender_id
            resp = requests.post(
                url,
                headers={"apiKey": api_key, "Accept": "application/json"},
                data=payload,
                timeout=10,
            )
            resp.raise_for_status()
            return "sent", to, "africastalking"

        if backend == "webhook":
            url = getattr(settings, "SMS_WEBHOOK_URL", "")
            if not url:
                return "skipped", to, "SMS_WEBHOOK_URL not set"
            token = getattr(settings, "SMS_WEBHOOK_TOKEN", "")
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            resp = requests.post(
                url,
                json={"to": to, "message": message, "order_number": order.number, "status": order.status},
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            return "sent", to, "webhook"

        return "failed", to, f"Unknown SMS_BACKEND: {backend}"[:255]
    except Exception as exc:
        logger.exception("Failed sending order SMS for %s", order.number)
        return "failed", to, str(exc)[:255]


def notify_order_status(order):
    """Send email and SMS notifications for an order's current status and record NotificationLog rows."""
    from .models import NotificationLog

    subject, email_body, sms_body = build_status_messages(order)
    email_res, email_to, email_detail = send_email_notification(order, subject, email_body)
    sms_res, sms_to, sms_detail = send_sms_notification(order, sms_body)

    NotificationLog.objects.bulk_create([
        NotificationLog(
            order=order,
            channel="email",
            recipient=email_to[:120],
            status_to=order.status,
            result=email_res,
            detail=email_detail,
        ),
        NotificationLog(
            order=order,
            channel="sms",
            recipient=sms_to[:120],
            status_to=order.status,
            result=sms_res,
            detail=sms_detail,
        ),
    ])
