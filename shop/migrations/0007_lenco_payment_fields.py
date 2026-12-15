from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shop", "0006_delivery_slots_and_proof")]

    operations = [
        migrations.AddField(model_name="order", name="lenco_reference", field=models.CharField(blank=True, max_length=100)),
        migrations.AddField(model_name="order", name="lenco_status", field=models.CharField(blank=True, max_length=30)),
        migrations.AddField(model_name="order", name="lenco_message", field=models.CharField(blank=True, max_length=255)),
        migrations.AddField(model_name="order", name="lenco_amount", field=models.DecimalField(decimal_places=2, default=0, max_digits=9)),
        migrations.AddField(model_name="order", name="lenco_mode", field=models.CharField(blank=True, max_length=20)),
        migrations.AddField(model_name="order", name="lenco_updated_at", field=models.DateTimeField(blank=True, null=True)),
    ]
