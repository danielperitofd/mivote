from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("billing", "0004_commercialaudit_justification_and_more")]

    operations = [
        migrations.AddField(
            model_name="socialproof",
            name="logo_processed",
            field=models.BooleanField(default=False),
        ),
    ]
