"""Sample GST settings: medicines at the counter 5%, treatment exempt. Safe to repeat.

The prices patients pay stay the same. Which rate is right is for an accountant.
"""

from decimal import Decimal

from care.emr.models.facility_config import FacilityMonetoryConfig
from care.facility.models import Facility
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from care_books import gst
from care_books.books import lock_books
from care_books.models import Category, GstItem, Supplier
from care_books.views import PAYING

GSTIN = "27AAAAA0000A1Z5"
SUPPLIER_GSTIN = "27BBBBB0000B1Z5"
MEDICINES = ("medication", "medicine", "pharmacy", "consumable")
BILL_NUMBER = "f'INV/{current_year_yy}/{invoice_count + 100}'"


class Command(BaseCommand):
    help = "Add sample GST settings to the demo hospital."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("No hospital has this id")
        books = lock_books(facility)
        books.gstin = books.gstin or GSTIN
        books.save()
        for name, place in PAYING:
            Category.objects.update_or_create(
                facility=facility, name=name, defaults={"posts_to": place}
            )
        Category.objects.filter(
            facility=facility, name="Medicines and supplies"
        ).update(gst_credit=Category.SHARED)
        Supplier.objects.filter(
            facility=facility, name__startswith="Sample", gstin=""
        ).update(gstin=SUPPLIER_GSTIN)
        config = FacilityMonetoryConfig.get_monetory_config(facility.pk)
        config.invoice_number_expression = BILL_NUMBER
        config.save()
        done = 0
        for row in gst.definitions(facility).select_related("category"):
            if GstItem.objects.filter(definition=row).exists():
                continue
            title = (row.category.title if row.category else "").lower()
            medicine = any(word in title for word in MEDICINES)
            # Tax for everyone, on top of the price: a room above Rs 5,000, not intensive care.
            room = title.startswith("bed") and "icu" not in row.title.lower()
            costly = room and (gst.base_price(row.price_components) or 0) > 5000  # noqa: PLR2004
            if medicine or costly:
                row.price_components = gst.priced(
                    row,
                    Decimal(5),
                    books.gstin[:2],
                    not_admitted=medicine,
                    same_total=medicine,
                )
                row.save()
            GstItem.objects.create(
                facility=facility,
                definition=row,
                treatment=GstItem.TAXED if medicine or costly else GstItem.EXEMPT,
                code="3004" if medicine else "9993",
            )
            done += 1
        self.stdout.write(f"{done} prices sorted, bills numbered like {BILL_NUMBER}")
