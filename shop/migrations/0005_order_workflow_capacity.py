from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shop", "0004_galleryitem")]

    operations = [
        migrations.CreateModel(
            name="BakeryCapacity",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("date", models.DateField(unique=True)),
                ("max_orders", models.PositiveSmallIntegerField(default=10)),
                ("max_deliveries", models.PositiveSmallIntegerField(default=6)),
                ("blocked", models.BooleanField(default=False)),
                ("blocked_reason", models.CharField(blank=True, max_length=160)),
            ],
            options={"ordering": ["date"], "verbose_name_plural": "bakery capacities"},
        ),
        migrations.AddField(model_name="order", name="production_status", field=models.CharField(choices=[("pending", "Pending confirmation"), ("confirmed", "Confirmed"), ("in_production", "In production"), ("quality_check", "Quality check"), ("ready", "Ready"), ("out_for_delivery", "Out for delivery"), ("delivered", "Delivered")], default="pending", max_length=20)),
        migrations.AddField(model_name="order", name="payment_status", field=models.CharField(choices=[("unpaid", "Unpaid"), ("deposit_paid", "Deposit paid"), ("paid", "Paid"), ("refunded", "Refunded")], default="unpaid", max_length=20)),
        migrations.AddField(model_name="order", name="deposit_amount", field=models.DecimalField(decimal_places=2, default=0, max_digits=9)),
        migrations.AddField(model_name="order", name="balance_due", field=models.DecimalField(decimal_places=2, default=0, max_digits=9)),
        migrations.AddField(model_name="order", name="deposit_paid_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="order", name="paid_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="order", name="quote_expires_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="order", name="serving_count", field=models.PositiveSmallIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="order", name="allergens", field=models.TextField(blank=True)),
        migrations.AddField(model_name="order", name="dietary_requirements", field=models.CharField(blank=True, max_length=160)),
        migrations.AddField(model_name="order", name="cake_message", field=models.CharField(blank=True, max_length=120)),
        migrations.AddField(model_name="order", name="delivery_instructions", field=models.TextField(blank=True)),
        migrations.AddField(model_name="order", name="recipient_name", field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name="order", name="recipient_phone", field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name="order", name="cancellation_requested", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="order", name="cancellation_reason", field=models.TextField(blank=True)),
        migrations.AddField(model_name="order", name="cancellation_approved", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="order", name="refund_status", field=models.CharField(choices=[("none", "No refund"), ("pending", "Pending"), ("approved", "Approved"), ("processed", "Processed")], default="none", max_length=20)),
        migrations.AddField(model_name="order", name="change_requested", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="order", name="change_request", field=models.TextField(blank=True)),
        migrations.AddField(model_name="order", name="change_approved", field=models.BooleanField(default=False)),
    ]
