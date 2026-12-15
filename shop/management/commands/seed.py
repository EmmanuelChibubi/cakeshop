import datetime
from pathlib import Path
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from shop.models import Product, DeliveryZone, GalleryItem


STATIC_DIR = Path(__file__).resolve().parents[2] / "static"
SAMPLE_DIR = STATIC_DIR / "cakes"


class Command(BaseCommand):
    def handle(self, *a, **k):
        rows = [
            ("Classic Vanilla Dream", "classic-vanilla", "Soft vanilla sponge, buttercream swirl.", 180, 1, "#f3e5ab", "#ffffff", "candles", "classic-vanilla.jpg"),
            ("Chocolate Tower", "chocolate-tower", "Two rich cocoa tiers with ganache.", 380, 2, "#5a3825", "#3b2418", "berries", "chocolate-tower.jpg"),
            ("Strawberry Garden", "strawberry-garden", "Three tiers of strawberry cream and sugar flowers.", 620, 3, "#f4a6b7", "#fff0f5", "flowers", "strawberry-garden.jpg"),
            ("Red Velvet Romance", "red-velvet", "Velvet crimson crumb with cream cheese frosting.", 340, 2, "#9b1c2e", "#fffaf0", "berries", "red-velvet.jpg"),
            ("Salted Caramel Drip", "salted-caramel", "Caramel buttercream with golden drip and toasted hazelnuts.", 420, 2, "#d49b5a", "#f5deb3", "none", "salted-caramel.jpg"),
            ("Lemon Blossom", "lemon-blossom", "Zesty lemon sponge with whipped citrus buttercream.", 220, 1, "#f7e98e", "#fffbe0", "flowers", "lemon-blossom.jpg"),
        ]
        for n, s, d, p, t, sp, fr, tp, img_name in rows:
            prod, _ = Product.objects.get_or_create(
                slug=s,
                defaults=dict(name=n, description=d, price=p, tiers=t, sponge_color=sp, frosting_color=fr, topper=tp),
            )
            sample_path = SAMPLE_DIR / img_name
            if not prod.image and sample_path.exists():
                with sample_path.open("rb") as fh:
                    prod.image.save(img_name, File(fh), save=True)

        zones = [
            ("4 Ways", 50, "Nearest catchment area", 1),
            ("SOS", 50, "Nearest catchment area", 2),
            ("Novora Mall", 50, "Nearest catchment area", 3),
            ("6 Miles", 75, "Nearest catchment area", 4),
            ("Kabangwe", 75, "Nearest catchment area", 5),
            ("Zanimuone", 75, "Nearest catchment area", 6),
            ("9 Miles", 90, "Nearest catchment area", 7),
            ("10 Miles", 90, "Nearest catchment area", 8),
            ("15 Miles", 140, "Nearest catchment area", 9),
            ("Mungule", 140, "Nearest catchment area", 10),
        ]
        for name, fee, desc, order in zones:
            zone, created = DeliveryZone.objects.get_or_create(
                name=name,
                defaults=dict(fee=fee, description=desc, sort_order=order),
            )
            if not created:
                zone.fee = fee
                zone.description = desc
                zone.sort_order = order
                zone.active = True
                zone.save(update_fields=["fee", "description", "sort_order", "active"])
        DeliveryZone.objects.exclude(name__in=[zone[0] for zone in zones]).update(active=False)

        gallery_rows = [
            (
                "Annual Corporate Gala Centerpiece",
                "corporate",
                "Lusaka Executive Summit · 180 Guests",
                "Three-tier vanilla bean and dark chocolate ganache cake finished in crisp ivory fondant, navy ribbon trim, and hand-applied gold leaf.",
                "gallery/corporate-gala.jpg",
                datetime.date(2026, 10, 18),
                1,
            ),
            (
                "Ivory Rose & Gold Leaf Wedding Cake",
                "wedding",
                "Chilanga Garden Reception · 140 Guests",
                "Three-tier lemon and almond sponge layered with Swiss meringue buttercream, fresh white roses, and eucalyptus foliage.",
                "gallery/ivory-wedding.jpg",
                datetime.date(2026, 11, 2),
                2,
            ),
            (
                "Quarter-End Launch & Executive Briefing",
                "corporate",
                "Corporate Office Catering · 45 Guests",
                "Rich double-tier cocoa ganache centerpiece delivered ahead of morning presentations.",
                "cakes/chocolate-tower.jpg",
                datetime.date(2026, 11, 21),
                3,
            ),
            (
                "Botanical Three-Tier Jubilee Cake",
                "birthday",
                "Private Milestone Celebration · 80 Guests",
                "Blush strawberry cream tiers finished with piped sugar blossoms and fresh seasonal berries.",
                "cakes/strawberry-garden.jpg",
                datetime.date(2026, 12, 1),
                4,
            ),
        ]
        for title, cat, client, desc, rel_path, ev_date, order in gallery_rows:
            item, created = GalleryItem.objects.get_or_create(
                title=title,
                defaults=dict(
                    category=cat,
                    client_or_event=client,
                    description=desc,
                    event_date=ev_date,
                    featured=True,
                    sort_order=order,
                ),
            )
            src = STATIC_DIR / rel_path
            if (created or not item.image) and src.exists():
                with src.open("rb") as fh:
                    item.image.save(src.name, File(fh), save=True)

        self.stdout.write("seeded")