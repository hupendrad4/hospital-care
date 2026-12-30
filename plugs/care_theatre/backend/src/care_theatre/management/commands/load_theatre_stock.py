import datetime
from decimal import Decimal

from care.emr.models import (
    ChargeItemDefinition,
    FacilityLocation,
    FacilityLocationOrganization,
)
from care.emr.models.product import Product
from care.emr.models.product_knowledge import ProductKnowledge
from care.emr.models.supply_delivery import DeliveryOrder, SupplyDelivery
from care.emr.resources.inventory.inventory_item.create_inventory_item import (
    create_inventory_item,
)
from care.emr.resources.inventory.inventory_item.sync_inventory_item import (
    sync_inventory_item,
)
from care.facility.models import Facility
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

STORE = "Theatre Store"
# name, price, lot number, days until it expires, quantity. Sample prices.
ITEMS = (
    ("Hernia mesh, polypropylene 15 x 15 cm", 4500, "DEMO-MESH-01", 700, 12),
    ("Absorbable suture 2-0, 75 cm", 380, "DEMO-SUT-01", 500, 60),
    ("Titanium bone screw 3.5 mm", 1200, "DEMO-SCR-01", 1500, 40),
    ("Surgical drain set", 650, "DEMO-DRN-01", 400, 20),
    ("Sterile surgical gloves, pair", 60, "DEMO-GLV-01", 25, 150),
    ("Laparotomy sponge, pack of 5", None, "DEMO-SPG-01", 600, 80),
)


class Command(BaseCommand):
    help = "Adds a fictional theatre store with sample surgical items and prices"

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="Facility id")

    @transaction.atomic
    def handle(self, *args, facility, **options):
        facility = get_object_or_404(Facility, external_id=facility)
        sample = (
            Product.objects.filter(
                facility=facility,
                product_knowledge__product_type="consumable",
                charge_item_definition__isnull=False,
            )
            .select_related("product_knowledge", "charge_item_definition")
            .first()
        )
        room = FacilityLocation.objects.filter(
            facility=facility, name="Operation Theatre"
        ).first()
        if not sample or not room:
            raise CommandError("Load CARE's demo data for this facility first")
        store = FacilityLocation.objects.filter(facility=facility, name=STORE).first()
        if not store:
            store = FacilityLocation.objects.create(
                facility=facility,
                name=STORE,
                description="Items for surgery (demo)",
                status="active",
                operational_status="U",
                system_availability_status="available",
                form="ro",
                mode="kind",
                parent=room.parent,
            )
            for link in FacilityLocationOrganization.objects.filter(location=room):
                FacilityLocationOrganization.objects.create(
                    location=store, organization=link.organization
                )
        order, _ = DeliveryOrder.objects.get_or_create(
            name="Demo theatre stock", destination=store, status="completed"
        )
        added = sum(self.add(facility, sample, store, order, *row) for row in ITEMS)
        self.stdout.write(f"{STORE} at {facility.name}: {added} items added")

    def add(self, facility, sample, store, order, name, price, lot, days, quantity):
        slug = f"f-{facility.external_id}-demo-{slugify(name)}"[:250]
        if ProductKnowledge.objects.filter(slug=slug).exists():
            return 0
        definition = None
        if price is not None:
            definition = ChargeItemDefinition.objects.create(
                facility=facility,
                slug=slug,
                title=name,
                status="active",
                category=sample.charge_item_definition.category,
                price_components=[
                    {"monetary_component_type": "base", "amount": str(price)}
                ],
            )
        product = Product.objects.create(
            facility=facility,
            product_knowledge=ProductKnowledge.objects.create(
                facility=facility,
                slug=slug,
                name=name,
                status="active",
                product_type="consumable",
                category=sample.product_knowledge.category,
                base_unit=sample.product_knowledge.base_unit,
                code=None,
            ),
            charge_item_definition=definition,
            status="active",
            product_type="consumable",
            batch={"lot_number": lot},
            expiration_date=care_now() + datetime.timedelta(days=days),
        )
        stock = create_inventory_item(product, store)
        # Stock counts only what was delivered, so it is not simply set to a number.
        SupplyDelivery.objects.create(
            status="completed",
            supplied_item=product,
            supplied_inventory_item=stock,
            supplied_item_quantity=Decimal(quantity),
            supplied_item_condition="normal",
            delivery_type="product",
            order=order,
        )
        sync_inventory_item(inventory_item=stock)
        return 1
