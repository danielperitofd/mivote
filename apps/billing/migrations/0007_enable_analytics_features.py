from django.db import migrations


CODES = ("advanced_reports", "pdf_excel_export")


def enable_analytics(apps, schema_editor):
    Feature = apps.get_model("billing", "Feature")
    Feature.objects.filter(code__in=CODES).update(is_implemented=True)


def disable_analytics(apps, schema_editor):
    Feature = apps.get_model("billing", "Feature")
    Feature.objects.filter(code__in=CODES).update(is_implemented=False)


class Migration(migrations.Migration):
    dependencies = [("billing", "0006_billinginvoice_billingcustomer_billingevent_and_more")]

    operations = [migrations.RunPython(enable_analytics, disable_analytics)]
