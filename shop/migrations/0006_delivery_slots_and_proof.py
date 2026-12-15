from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shop", "0005_order_workflow_capacity")]

    operations = [
        migrations.AddField(model_name="bakerycapacity", name="morning_capacity", field=models.PositiveSmallIntegerField(default=2)),
        migrations.AddField(model_name="bakerycapacity", name="afternoon_capacity", field=models.PositiveSmallIntegerField(default=2)),
        migrations.AddField(model_name="bakerycapacity", name="evening_capacity", field=models.PositiveSmallIntegerField(default=2)),
        migrations.AddField(model_name="order", name="delivery_slot", field=models.CharField(blank=True, choices=[("morning", "Morning"), ("afternoon", "Afternoon"), ("evening", "Evening")], max_length=10)),
        migrations.AddField(model_name="order", name="driver_name", field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name="order", name="proof_of_delivery", field=models.ImageField(blank=True, null=True, upload_to="delivery-proof/")),
    ]
