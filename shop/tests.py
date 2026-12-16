import datetime
import re
import shutil
import tempfile
from decimal import Decimal
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import BakeryCapacity, DeliveryZone, GalleryItem, NotificationLog, Order, Product
from .notifications import format_phone_e164
from .order import CapacityUnavailable, price_quote_order, reserve_capacity


TINY_GIF = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\xff\xff\xff\x00\x00\x00!"
    b"\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00"
    b"\x00\x02\x02D\x01\x00;"
)


class DeliveryZoneCheckoutTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Classic Vanilla",
            slug="classic-vanilla",
            price=Decimal("180.00"),
            tiers=1,
        )
        self.zone = DeliveryZone.objects.create(
            name="Lusaka Central",
            fee=Decimal("50.00"),
            description="CBD & Northmead",
            active=True,
            sort_order=1,
        )
        self.inactive_zone = DeliveryZone.objects.create(
            name="Old Zone",
            fee=Decimal("200.00"),
            active=False,
        )
        self.needed_on = (datetime.date.today() + datetime.timedelta(days=3)).isoformat()

    def _add_product_to_cart(self):
        self.client.post(reverse("cart_add"), {"slug": self.product.slug, "note": "Happy Birthday"})

    def test_checkout_delivery_adds_zone_fee_and_time(self):
        self._add_product_to_cart()
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale Banda",
                "phone": "+260 977 123 456",
                "email": "mutale@example.com",
                "needed_on": self.needed_on,
                "needed_time": "14:30",
                "delivery_zone": str(self.zone.id),
                "address": "Plot 12 Cairo Rd",
            },
        )
        self.assertEqual(resp.status_code, 302)
        order = Order.objects.get()
        self.assertFalse(order.pickup)
        self.assertEqual(order.delivery_zone, self.zone)
        self.assertEqual(order.delivery_zone_name, "Lusaka Central")
        self.assertEqual(order.needed_time, datetime.time(14, 30))
        self.assertEqual(order.subtotal, Decimal("180.00"))
        self.assertEqual(order.delivery_fee, Decimal("50.00"))
        self.assertEqual(order.total, Decimal("230.00"))

    def test_checkout_pickup_has_zero_delivery_fee(self):
        self._add_product_to_cart()
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale Banda",
                "phone": "0977123456",
                "needed_on": self.needed_on,
                "needed_time": "10:00",
                "pickup": "1",
                "delivery_zone": str(self.zone.id),
                "address": "Should be ignored",
            },
        )
        self.assertEqual(resp.status_code, 302)
        order = Order.objects.get()
        self.assertTrue(order.pickup)
        self.assertIsNone(order.delivery_zone)
        self.assertEqual(order.delivery_zone_name, "")
        self.assertEqual(order.address, "")
        self.assertEqual(order.subtotal, Decimal("180.00"))
        self.assertEqual(order.delivery_fee, Decimal("0.00"))
        self.assertEqual(order.total, Decimal("180.00"))

    def test_checkout_requires_needed_time(self):
        self._add_product_to_cart()
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale Banda",
                "phone": "0977123456",
                "needed_on": self.needed_on,
                "delivery_zone": str(self.zone.id),
                "address": "Plot 12 Cairo Rd",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(resp, "Please specify the time you need your cake.")

    def test_checkout_requires_active_delivery_zone_when_zones_exist(self):
        self._add_product_to_cart()
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale Banda",
                "phone": "0977123456",
                "needed_on": self.needed_on,
                "needed_time": "12:00",
                "delivery_zone": str(self.inactive_zone.id),
                "address": "Plot 12 Cairo Rd",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(resp, "Please select a delivery zone.")

    def test_checkout_without_configured_zones_defaults_to_zero_fee(self):
        DeliveryZone.objects.all().delete()
        self._add_product_to_cart()
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale Banda",
                "phone": "0977123456",
                "needed_on": self.needed_on,
                "needed_time": "12:00",
                "address": "Plot 12 Cairo Rd",
            },
        )
        self.assertEqual(resp.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.delivery_fee, Decimal("0.00"))
        self.assertEqual(order.total, Decimal("180.00"))

    def test_track_page_shows_zone_time_and_fee_breakdown(self):
        order = Order.objects.create(
            name="Mutale",
            phone="0977123456",
            address="Plot 12",
            delivery_zone=self.zone,
            delivery_zone_name=self.zone.name,
            subtotal=Decimal("180.00"),
            delivery_fee=Decimal("50.00"),
            needed_on=datetime.date.today() + datetime.timedelta(days=3),
            needed_time=datetime.time(15, 0),
            items=[{"name": "Classic Vanilla", "note": ""}],
            total=Decimal("230.00"),
        )
        resp = self.client.get(reverse("track"), {"number": order.number, "phone": order.phone})
        self.assertContains(resp, "Lusaka Central")
        self.assertContains(resp, "15:00")
        self.assertContains(resp, "Subtotal K180.00 + Delivery K50.00")


class SearchIndexingTests(TestCase):
    def setUp(self):
        Product.objects.create(
            name="Classic Vanilla",
            slug="classic-vanilla",
            description="Vanilla celebration cake with buttercream.",
            price=Decimal("180.00"),
        )
        Product.objects.create(
            name="Retired Chocolate",
            slug="retired-chocolate",
            price=Decimal("200.00"),
            active=False,
        )

    @override_settings(SITE_URL="https://messack-bakes.pages.dev")
    def test_robots_txt_allows_crawling_and_points_to_sitemap(self):
        response = self.client.get("/robots.txt")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertContains(response, "User-agent: *")
        self.assertContains(response, "Allow: /")
        self.assertContains(response, "Sitemap: https://messack-bakes.pages.dev/sitemap.xml")

    @override_settings(SITE_URL="https://messack-bakes.pages.dev")
    def test_sitemap_lists_public_pages_and_only_active_cakes(self):
        response = self.client.get("/sitemap.xml")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("X-Robots-Tag", response)
        namespace = {"sitemap": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        urls = [
            node.text
            for node in ElementTree.fromstring(response.content).findall("sitemap:url/sitemap:loc", namespace)
        ]
        self.assertEqual(
            urls,
            [
                "https://messack-bakes.pages.dev/",
                "https://messack-bakes.pages.dev/about/",
                "https://messack-bakes.pages.dev/gallery/",
                "https://messack-bakes.pages.dev/design/",
                "https://messack-bakes.pages.dev/inspo/",
                "https://messack-bakes.pages.dev/cake/classic-vanilla/",
            ],
        )

    @override_settings(SITE_URL="https://messack-bakes.pages.dev")
    def test_public_page_metadata_and_bakery_structured_data(self):
        response = self.client.get("/")
        content = response.content.decode()

        self.assertContains(response, "<title>Custom Cakes &amp; Cake Design · Messack Bakes</title>", html=True)
        self.assertContains(response, 'name="robots" content="index, follow"')
        self.assertContains(response, 'rel="canonical" href="https://messack-bakes.pages.dev/"')
        self.assertContains(response, 'name="google-site-verification"')
        self.assertContains(response, 'type="application/ld+json"')
        self.assertContains(response, '"@type": "Bakery"')
        self.assertContains(response, '"addressLocality": "Chibombo"')
        self.assertNotIn('"telephone"', content)

        cake_response = self.client.get("/cake/classic-vanilla/")
        self.assertContains(cake_response, "<title>Classic Vanilla Cake · Messack Bakes</title>", html=True)
        self.assertContains(
            cake_response,
            'name="description" content="Classic Vanilla cake from Messack Bakes. Vanilla celebration cake with buttercream."',
        )

    def test_each_indexable_page_has_a_title_description_and_canonical(self):
        paths = ("/", "/about/", "/gallery/", "/design/", "/inspo/", "/cake/classic-vanilla/")
        titles = []

        for path in paths:
            with self.subTest(path=path):
                response = self.client.get(path)
                content = response.content.decode()
                title = re.search(r"<title>(.*?)</title>", content, re.DOTALL)
                description = re.search(r'<meta name="description" content="([^"]+)"', content)

                self.assertEqual(response.status_code, 200)
                self.assertIsNotNone(title)
                self.assertIsNotNone(description)
                self.assertIn('rel="canonical" href="https://messack-bakes.pages.dev/', content)
                titles.append(title.group(1))

        self.assertEqual(len(titles), len(set(titles)))

    def test_cart_checkout_and_tracking_pages_are_noindex(self):
        session = self.client.session
        session["cart"] = [{"name": "Cake", "price": "180.00", "qty": 1}]
        session.save()

        for path in ("/cart/", "/checkout/", "/track/"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")
                self.assertContains(response, 'name="robots" content="noindex, nofollow"')


class OperationalWorkflowTests(TestCase):
    def setUp(self):
        self.product = Product.objects.create(
            name="Classic Vanilla",
            slug="classic-vanilla",
            price=Decimal("180.00"),
            tiers=1,
        )
        self.needed_on = datetime.date.today() + datetime.timedelta(days=4)

    def test_blocked_capacity_prevents_checkout(self):
        BakeryCapacity.objects.create(date=self.needed_on, blocked=True, blocked_reason="Bakery closed")
        self.client.post(reverse("cart_add"), {"slug": self.product.slug})
        resp = self.client.post(
            reverse("checkout"),
            {
                "name": "Mutale",
                "phone": "0977123456",
                "needed_on": self.needed_on.isoformat(),
                "needed_time": "12:00",
                "pickup": "1",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Bakery closed")
        self.assertEqual(Order.objects.count(), 0)

    def test_delivery_slot_capacity_is_enforced(self):
        BakeryCapacity.objects.create(
            date=self.needed_on,
            morning_capacity=1,
            max_deliveries=10,
        )
        Order.objects.create(
            name="Existing delivery",
            phone="0977123456",
            needed_on=self.needed_on,
            delivery_slot="morning",
            pickup=False,
            items=[{"name": "Classic Vanilla", "note": ""}],
            total=Decimal("180.00"),
        )
        with self.assertRaises(CapacityUnavailable):
            reserve_capacity(self.needed_on, pickup=False, delivery_slot="morning")

    def test_cart_update_changes_quantity_and_note(self):
        session = self.client.session
        session["cart"] = [{"name": "Classic Vanilla", "price": "180.00", "qty": 1, "note": ""}]
        session.save()
        resp = self.client.post(reverse("cart_update", args=[0]), {"qty": "3", "note": "Happy birthday"})
        self.assertRedirects(resp, reverse("cart"))
        item = self.client.session["cart"][0]
        self.assertEqual(item["qty"], 3)
        self.assertEqual(item["note"], "Happy birthday")

    def test_customer_can_request_cancellation_and_change(self):
        order = Order.objects.create(
            name="Mutale",
            phone="0977123456",
            needed_on=self.needed_on,
            items=[{"name": "Classic Vanilla", "note": ""}],
            total=Decimal("180.00"),
        )
        cancel_resp = self.client.post(
            reverse("cancel_order"),
            {"number": order.number, "phone": order.phone, "reason": "Event cancelled"},
        )
        self.assertEqual(cancel_resp.status_code, 302)
        change_resp = self.client.post(
            reverse("change_order"),
            {"number": order.number, "phone": order.phone, "request": "Change inscription"},
        )
        self.assertEqual(change_resp.status_code, 302)
        order.refresh_from_db()
        self.assertTrue(order.cancellation_requested)
        self.assertEqual(order.cancellation_reason, "Event cancelled")
        self.assertTrue(order.change_requested)
        self.assertEqual(order.change_request, "Change inscription")

    def test_production_dashboard_requires_staff(self):
        resp = self.client.get(reverse("production"))
        self.assertEqual(resp.status_code, 302)

    @override_settings(LENCO_API_KEY="test-key", LENCO_API_URL="https://api.lenco.co/access/v2")
    def test_lenco_sends_airtel_deposit_prompt(self):
        order = Order.objects.create(
            name="Mutale",
            phone="0977123456",
            needed_on=self.needed_on,
            items=[{"name": "Classic Vanilla", "note": ""}],
            subtotal=Decimal("180.00"),
            total=Decimal("180.00"),
            deposit_amount=Decimal("90.00"),
            priced=True,
        )
        post_response = MagicMock()
        post_response.json.return_value = {
            "status": True,
            "message": "Collection initiated",
            "data": {"status": "pay-offline"},
        }
        get_response = MagicMock()
        get_response.json.return_value = {
            "status": True,
            "data": {"status": "pay-offline"},
        }
        with patch("shop.views.requests.post", return_value=post_response), patch(
            "shop.views.requests.get", return_value=get_response
        ):
            resp = self.client.post(
                f"{reverse('pay', args=[order.number])}?mode=deposit",
                {"operator": "airtel", "phone": "0977123456"},
            )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Payment prompt sent")
        order.refresh_from_db()
        self.assertEqual(order.lenco_status, "pay-offline")
        self.assertEqual(order.lenco_mode, "deposit")
        self.assertEqual(order.lenco_amount, Decimal("90.00"))

    @override_settings(LENCO_API_KEY="test-key", LENCO_API_URL="https://api.lenco.co/access/v2")
    def test_lenco_success_marks_deposit_paid(self):
        order = Order.objects.create(
            name="Mutale",
            phone="0977123456",
            needed_on=self.needed_on,
            items=[{"name": "Classic Vanilla", "note": ""}],
            subtotal=Decimal("180.00"),
            total=Decimal("180.00"),
            deposit_amount=Decimal("90.00"),
            priced=True,
            lenco_reference="CK-DEPOSIT-TEST",
            lenco_mode="deposit",
            lenco_amount=Decimal("90.00"),
        )
        get_response = MagicMock()
        get_response.json.return_value = {
            "status": True,
            "data": {"status": "successful"},
        }
        with patch("shop.views.requests.get", return_value=get_response):
            resp = self.client.get(f"{reverse('pay', args=[order.number])}?mode=deposit")
        self.assertEqual(resp.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "deposit_paid")
        self.assertEqual(order.balance_due, Decimal("90.00"))


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SMS_BACKEND="console",
    SITE_URL="https://cakes.example.com",
)
class InspoOrderQuoteFlowTests(TestCase):
    def setUp(self):
        self.tmp_media = tempfile.mkdtemp()
        self.zone = DeliveryZone.objects.create(
            name="Kabulonga & Woodlands",
            fee=Decimal("75.00"),
            active=True,
        )
        self.needed_on = (datetime.date.today() + datetime.timedelta(days=4)).isoformat()

    def tearDown(self):
        shutil.rmtree(self.tmp_media, ignore_errors=True)

    def test_inspo_submission_quote_then_pay_flow(self):
        with override_settings(MEDIA_ROOT=self.tmp_media):
            photo = SimpleUploadedFile("inspo.gif", TINY_GIF, content_type="image/gif")
            resp = self.client.post(
                reverse("inspo"),
                {
                    "name": "Natasha",
                    "phone": "0977555111",
                    "email": "natasha@example.com",
                    "inspo_image": photo,
                    "cake_details": "2-tier sage green floral cake, vanilla sponge",
                    "needed_on": self.needed_on,
                    "needed_time": "11:30",
                    "delivery_zone": str(self.zone.id),
                    "address": "14 Leopard's Hill Rd",
                },
            )
            self.assertEqual(resp.status_code, 302)
            order = Order.objects.get()
            self.assertTrue(order.is_quote_request)
            self.assertFalse(order.priced)
            self.assertEqual(order.status, "quote_requested")
            self.assertEqual(order.needed_time, datetime.time(11, 30))
            self.assertEqual(order.delivery_fee, Decimal("75.00"))
            self.assertEqual(order.subtotal, Decimal("0.00"))
            self.assertTrue(bool(order.inspo_image))

            # Payment is blocked until baker prices the cake
            pay_resp = self.client.get(reverse("pay", args=[order.number]), follow=True)
            self.assertContains(pay_resp, "Awaiting quote")
            self.assertNotContains(pay_resp, "Online payment is not configured yet")

            # Baker prices the custom cake -> moves to 'quoted' and notifies customer
            price_quote_order(order, Decimal("450.00"))
            order.refresh_from_db()
            self.assertTrue(order.priced)
            self.assertEqual(order.status, "quoted")
            self.assertEqual(order.subtotal, Decimal("450.00"))
            self.assertEqual(order.total, Decimal("525.00"))
            self.assertEqual(len(mail.outbox), 1)
            self.assertIn("525.00", mail.outbox[0].body)

            # Now customer can proceed to payment
            pay_ready_resp = self.client.get(reverse("pay", args=[order.number]))
            self.assertEqual(pay_ready_resp.status_code, 200)
            self.assertContains(pay_ready_resp, "K525.00")

    def test_inspo_requires_photo_or_description(self):
        resp = self.client.post(
            reverse("inspo"),
            {
                "name": "Natasha",
                "phone": "0977555111",
                "needed_on": self.needed_on,
                "needed_time": "11:30",
                "pickup": "1",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertContains(resp, "upload an inspo photo or describe")


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SMS_BACKEND="console",
    SITE_URL="https://cakes.example.com",
)
class OrderNotificationTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(
            name="Chileshe",
            phone="0977123456",
            email="chileshe@example.com",
            address="Kabulonga",
            delivery_zone_name="Kabulonga & Woodlands",
            subtotal=Decimal("380.00"),
            delivery_fee=Decimal("75.00"),
            needed_on=datetime.date.today() + datetime.timedelta(days=3),
            items=[{"name": "Chocolate Tower", "note": ""}],
            total=Decimal("455.00"),
        )

    def test_no_notification_on_create_or_non_status_save(self):
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

        self.order.paid = True
        self.order.save(update_fields=["paid"])
        self.order.address = "Updated address"
        self.order.save()

        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

    def test_status_change_sends_email_and_console_sms(self):
        self.order.status = "baking"
        self.order.save()

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(self.order.number, mail.outbox[0].subject)
        self.assertIn("Baking", mail.outbox[0].subject)
        self.assertIn("Messack Bakes", mail.outbox[0].subject)
        self.assertIn("https://cakes.example.com/track/", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["chileshe@example.com"])

        logs = {log.channel: log for log in self.order.notifications.all()}
        self.assertEqual(logs["email"].result, "sent")
        self.assertEqual(logs["sms"].result, "sent")
        self.assertEqual(logs["sms"].recipient, "+260977123456")
        self.assertEqual(logs["sms"].status_to, "baking")

    def test_home_displays_messack_bakes_branding(self):
        resp = self.client.get(reverse("home"))
        self.assertContains(resp, "Messack Bakes")
        self.assertNotContains(resp, "Crumb &amp; Tier")
        self.assertNotContains(resp, "Crumb & Tier")

    def test_blank_email_skips_email_but_sends_sms(self):
        self.order.email = ""
        self.order.save(update_fields=["email"])
        self.order.status = "ready"
        self.order.save()

        self.assertEqual(len(mail.outbox), 0)
        logs = {log.channel: log for log in self.order.notifications.all()}
        self.assertEqual(logs["email"].result, "skipped")
        self.assertEqual(logs["sms"].result, "sent")

    @override_settings(
        SMS_BACKEND="twilio",
        TWILIO_ACCOUNT_SID="AC123",
        TWILIO_AUTH_TOKEN="secret",
        TWILIO_FROM_NUMBER="+15005550006",
    )
    @patch("shop.notifications.requests.post")
    def test_twilio_sms_backend(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"sid": "SM999"}
        mock_post.return_value = mock_resp

        self.order.status = "ready"
        self.order.save()

        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertIn("AC123", args[0])
        self.assertEqual(kwargs["data"]["To"], "+260977123456")
        self.assertIn("Ready", kwargs["data"]["Body"])
        sms_log = self.order.notifications.get(channel="sms")
        self.assertEqual(sms_log.result, "sent")
        self.assertEqual(sms_log.detail, "twilio:SM999")

    @override_settings(
        SMS_BACKEND="webhook",
        SMS_WEBHOOK_URL="https://sms.example.com/send",
        SMS_WEBHOOK_TOKEN="tok",
    )
    @patch("shop.notifications.requests.post", side_effect=OSError("network down"))
    def test_sms_failure_does_not_break_order_save(self, mock_post):
        self.order.status = "delivered"
        self.order.save()

        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "delivered")
        sms_log = self.order.notifications.get(channel="sms")
        self.assertEqual(sms_log.result, "failed")
        self.assertIn("network down", sms_log.detail)

    def test_format_phone_e164(self):
        self.assertEqual(format_phone_e164("0977123456"), "+260977123456")
        self.assertEqual(format_phone_e164("977123456"), "+260977123456")
        self.assertEqual(format_phone_e164("260977123456"), "+260977123456")
        self.assertEqual(format_phone_e164("+447911123456"), "+447911123456")


class AboutAndGalleryTests(TestCase):
    def setUp(self):
        self.tmp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp_media, ignore_errors=True)
        with override_settings(MEDIA_ROOT=self.tmp_media):
            img1 = SimpleUploadedFile("corp.gif", TINY_GIF, content_type="image/gif")
            img2 = SimpleUploadedFile("wed.gif", TINY_GIF, content_type="image/gif")
            self.corp = GalleryItem.objects.create(
                title="Annual Corporate Gala",
                category="corporate",
                client_or_event="Executive Summit",
                image=img1,
                featured=True,
            )
            self.wed = GalleryItem.objects.create(
                title="Garden Wedding Cake",
                category="wedding",
                client_or_event="Chilanga Reception",
                image=img2,
                featured=False,
            )

    def test_about_page_renders(self):
        DeliveryZone.objects.create(name="Lusaka Central", fee=Decimal("50.00"))
        resp = self.client.get(reverse("about"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "About Messack Bakes")
        self.assertContains(resp, "Corporate &amp; Executive Events")
        self.assertContains(resp, "Lusaka Central")
        self.assertContains(resp, "Messack Bakes is a bespoke cake Entity")

    def test_gallery_page_and_category_filter(self):
        resp_all = self.client.get(reverse("gallery"))
        self.assertContains(resp_all, "Annual Corporate Gala")
        self.assertContains(resp_all, "Garden Wedding Cake")

        resp_corp = self.client.get(reverse("gallery"), {"category": "corporate"})
        self.assertContains(resp_corp, "Annual Corporate Gala")
        self.assertNotContains(resp_corp, "Garden Wedding Cake")

    def test_home_shows_featured_gallery_only(self):
        resp = self.client.get(reverse("home"))
        self.assertContains(resp, "Annual Corporate Gala")
        self.assertNotContains(resp, "Garden Wedding Cake")


class SeedCommandTests(TestCase):
    def test_seed_creates_products_with_sample_images_and_delivery_zones(self):
        tmp_media = tempfile.mkdtemp()
        try:
            with override_settings(MEDIA_ROOT=tmp_media):
                DeliveryZone.objects.create(
                    name="Lusaka Central",
                    fee=Decimal("50.00"),
                    description="Old catchment",
                )
                call_command("seed")
                self.assertEqual(Product.objects.count(), 6)
                for product in Product.objects.all():
                    self.assertTrue(bool(product.image), f"Missing sample image for {product.slug}")
                self.assertGreaterEqual(DeliveryZone.objects.count(), 4)
                self.assertTrue(DeliveryZone.objects.filter(name="4 Ways", active=True).exists())
                self.assertTrue(DeliveryZone.objects.filter(name="Novora Mall", active=True).exists())
                self.assertTrue(DeliveryZone.objects.filter(name="Mungule", active=True).exists())
                self.assertFalse(DeliveryZone.objects.get(name="Lusaka Central").active)
                self.assertGreaterEqual(GalleryItem.objects.count(), 4)
        finally:
            shutil.rmtree(tmp_media, ignore_errors=True)
