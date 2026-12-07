from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sis", "0002_studentrecord_registration_nonce"),
    ]

    operations = [
        migrations.AddField(
            model_name="studentrecord",
            name="recovery_nonce",
            field=models.CharField(blank=True, editable=False, max_length=64),
        ),
    ]
