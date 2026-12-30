"""GST on what the hospital bills and buys, one month at a time.

The tax is only ever read from the bills. A bill without tax shows no tax here, and an
item nobody has sorted yet is listed, so that a wrong price is found and not hidden.

Rates and rules are the hospital's own choice for each item: an accountant decides.
"""

import csv
import io
import re
from collections import defaultdict
from decimal import Decimal

from care.emr.models import ChargeItemDefinition, Invoice
from care.emr.models.resource_category import merge_monetary_components
from care.utils.evaluators.evaluation_metric.base import EvaluationMetricBase
from care.utils.registries.evaluation_metric import (
    AllowedOperations,
    EvaluatorMetricsRegistry,
)
from care_reports.activity import bounds
from django.conf import settings
from django.db import connection
from django.db.models import F, Q
from django.db.models.functions import Coalesce

from care_books.books import ZERO, books_of, paise
from care_books.export import number, safe
from care_books.models import Category, Expense, GstItem

GST_CODES = ("cgst", "sgst", "utgst", "igst", "gst")
# Union territories without a legislature: UTGST in place of SGST.
TERRITORIES = ("04", "26", "31", "35", "38")
# Rule 46: at most 16 letters, digits, dashes and slashes.
BILL_NUMBER = re.compile(r"[A-Za-z0-9/-]{1,16}")
NOT_ADMITTED = "gst_not_admitted"
# The part an admitted patient pays in place of the tax inside a price.
SAME_PRICE = {
    "system": "http://hospital-manager.example/price",
    "code": "gst-inside",
    "display": "Same price as at the counter",
}


class NotAdmittedMetric(EvaluationMetricBase):
    """Medicine for an admitted patient is part of the treatment, which has no tax.

    A sale without a visit is at the counter, so it counts as not admitted.
    """

    context = "encounter"
    name = NOT_ADMITTED
    verbose_name = "Patient is not admitted (GST)"
    allowed_operations = [AllowedOperations.equality.value]

    def apply_rule(self, operation, rule):
        admitted = bool(
            self.context_object and self.context_object.encounter_class == "imp"
        )
        return admitted != (rule == "yes")


EvaluatorMetricsRegistry.register(NotAdmittedMetric)


# --- The tax in a price ---------------------------------------------------------


def is_gst(component):
    return (
        component.get("monetary_component_type") == "tax"
        and (component.get("code") or {}).get("code") in GST_CODES
    )


def is_same_price(component):
    return (component.get("code") or {}).get("code") == SAME_PRICE["code"]


def effective(definition):
    """The price parts with those of its category."""
    if not definition.category:
        return definition.price_components
    return merge_monetary_components(
        definition.category.calculated_monetary_components, definition.price_components
    )


def gst_rate(components):
    return sum(
        (Decimal(str(c.get("factor") or 0)) for c in components if is_gst(c)), ZERO
    )


def base_price(components):
    return next(
        (
            Decimal(str(c["amount"]))
            for c in components
            if c.get("monetary_component_type") == "base"
        ),
        None,
    )


def tax_parts(rate, state, *, not_admitted):
    """Half for the centre and half for the state: patients are treated here."""
    second = "utgst" if state in TERRITORIES else "sgst"
    codes = {code["code"]: code for code in settings.TAX_CODES.model_dump(mode="json")}
    condition = {"metric": NOT_ADMITTED, "operation": "equality", "value": "yes"}
    return [
        {
            "monetary_component_type": "tax",
            "code": codes[code],
            "factor": str((rate / 2).normalize()),
            "conditions": [condition] if not_admitted else [],
        }
        for code in ("cgst", second)
    ]


def priced(definition, rate, state, *, not_admitted, same_total):
    """New price parts. `same_total`: the patient pays the same, tax included.

    An admitted patient pays no tax, so without `SAME_PRICE` the bill would shrink by it.
    """
    parts = [
        dict(c)
        for c in definition.price_components
        if not (is_gst(c) or is_same_price(c))
    ]
    before = gst_rate(definition.price_components)
    if same_total:
        for part in parts:
            if part.get("monetary_component_type") == "base":
                whole = Decimal(str(part["amount"])) * (100 + before) / (100 + rate)
                part["amount"] = str(whole.quantize(Decimal("0.000001")).normalize())
                part["amount"] = format(Decimal(part["amount"]), "f")
                part.pop("tax_included_amount", None)
    if not rate:
        return parts
    if same_total and not_admitted:
        condition = {"metric": NOT_ADMITTED, "operation": "equality", "value": "no"}
        parts.append(
            {
                "monetary_component_type": "surcharge",
                "code": SAME_PRICE,
                "factor": str(Decimal(rate).normalize()),
                "conditions": [condition],
            }
        )
    return parts + tax_parts(rate, state, not_admitted=not_admitted)


def item_data(definition, own):
    parts = effective(definition)
    rate, base = gst_rate(parts), base_price(parts)
    return {
        "id": str(definition.external_id),
        "title": definition.title,
        "category": definition.category.title if definition.category else "",
        "price": base,
        "total": None if base is None else paise(base * (100 + rate) / 100),
        "rate": rate,
        "not_admitted": any(is_gst(c) and c.get("conditions") for c in parts),
        "treatment": own.treatment if own else "",
        "code": own.code if own else "",
    }


# --- What was billed --------------------------------------------------------------

# The lines of bills that are final, with their tax. The saved parts of the price hold
# the rate ("factor") and the rupees ("amount").
SOLD = """
SELECT (coalesce(i.issue_date, i.created_date) AT TIME ZONE %(zone)s)::date AS day,
       i.is_refund, c.charge_item_definition_id, coalesce(k.title, '') AS category,
       coalesce(t.rate, 0) AS rate, sum(c.total_price) AS total,
       sum(coalesce(t.cgst, 0)) AS cgst, sum(coalesce(t.sgst, 0)) AS sgst,
       sum(coalesce(t.igst, 0)) AS igst, sum(c.quantity) AS quantity
FROM emr_chargeitem c
JOIN emr_invoice i ON i.id = c.paid_invoice_id
LEFT JOIN emr_chargeitemdefinition d ON d.id = c.charge_item_definition_id
LEFT JOIN emr_resourcecategory k ON k.id = d.category_id
LEFT JOIN LATERAL (
    SELECT sum((p->>'factor')::numeric) AS rate,
           sum((p->>'amount')::numeric * CASE p->'code'->>'code'
               WHEN 'cgst' THEN 1 WHEN 'gst' THEN 0.5 ELSE 0 END) AS cgst,
           sum((p->>'amount')::numeric * CASE p->'code'->>'code'
               WHEN 'sgst' THEN 1 WHEN 'utgst' THEN 1 WHEN 'gst' THEN 0.5
               ELSE 0 END) AS sgst,
           sum((p->>'amount')::numeric * CASE p->'code'->>'code'
               WHEN 'igst' THEN 1 ELSE 0 END) AS igst
    FROM jsonb_array_elements(CASE WHEN jsonb_typeof(c.total_price_components) = 'array'
                              THEN c.total_price_components ELSE '[]'::jsonb END) AS p
    WHERE p->>'monetary_component_type' = 'tax'
      AND p->'code'->>'code' = ANY(%(codes)s)
) t ON true
WHERE i.facility_id = %(facility)s AND NOT i.deleted AND NOT c.deleted
  AND i.status IN ('issued', 'balanced')
  AND coalesce(i.issue_date, i.created_date) >= %(start)s
  AND coalesce(i.issue_date, i.created_date) < %(end)s
GROUP BY 1, 2, 3, 4, 5
"""


def sold(facility, first, last):
    start, end = bounds(first, last)
    with connection.cursor() as cursor:
        cursor.execute(
            SOLD,
            {
                "zone": settings.TIME_ZONE,
                "codes": list(GST_CODES),
                "facility": facility.pk,
                "start": start,
                "end": end,
            },
        )
        names = [column.name for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


# --- What was bought --------------------------------------------------------------


def bought(facility, first, last):
    """Approved bills with tax that may be claimed: registered seller, bill number."""
    return (
        Expense.objects.filter(
            facility=facility,
            date__range=(first, last),
            status=Expense.APPROVED,
            tax_amount__gt=0,
        )
        .exclude(bill_number="")
        .exclude(Q(supplier__isnull=True) | Q(supplier__gstin=""))
        .exclude(category__gst_credit=Category.NO_CREDIT)
        .select_related("supplier", "category")
        .order_by("date", "number")
    )


def not_claimed(facility, first, last):
    """Bills with tax that would count but lack something."""
    return (
        Expense.objects.filter(
            facility=facility,
            date__range=(first, last),
            status=Expense.APPROVED,
            tax_amount__gt=0,
        )
        .exclude(category__gst_credit=Category.NO_CREDIT)
        .filter(Q(bill_number="") | Q(supplier__isnull=True) | Q(supplier__gstin=""))
        .select_related("supplier", "category")
        .order_by("date", "number")
    )


# --- The month --------------------------------------------------------------------


def outward(rows, items):
    """Rows of `sold` by (treatment, rate) and by code."""
    by_rate, by_code, unsorted = defaultdict(Counter), defaultdict(Counter), {}
    for row in rows:
        own = items.get(row["charge_item_definition_id"])
        tax = row["cgst"] + row["sgst"] + row["igst"]
        if row["rate"]:
            treatment = GstItem.TAXED
        elif own and own.treatment == GstItem.NIL:
            treatment = GstItem.NIL
        else:
            treatment = GstItem.EXEMPT
            if not own:
                unsorted[row["charge_item_definition_id"]] = (
                    unsorted.get(row["charge_item_definition_id"], ZERO) + row["total"]
                )
        amounts = {
            "value": row["total"] - tax,
            "cgst": row["cgst"],
            "sgst": row["sgst"],
            "igst": row["igst"],
            "quantity": row["quantity"] or ZERO,
        }
        for found in (
            by_rate[treatment, row["rate"], row["is_refund"]],
            by_code[own.code if own else "", row["rate"]],
        ):
            found.add(amounts)
    return by_rate, by_code, unsorted


class Counter(dict):
    def add(self, amounts):
        for key, value in amounts.items():
            self[key] = self.get(key, ZERO) + value


def credit(facility, first, last, exempt, everything):
    """Tax on bills bought, and the part given back for untaxed sales (rule 42)."""
    full = shared = ZERO
    for expense in bought(facility, first, last):
        if expense.category.gst_credit == Category.FULL:
            full += expense.tax_amount
        else:
            shared += expense.tax_amount
    part = min(max(exempt / everything, ZERO), Decimal(1)) if everything > 0 else 1
    return {
        "full": full,
        "shared": shared,
        "exempt_share": Decimal(part).quantize(Decimal("0.0001")),
        "given_back": paise(shared * part),
    }


def report(facility, first, last):
    rows = sold(facility, first, last)
    items = {
        row.definition_id: row for row in GstItem.objects.filter(facility=facility)
    }
    by_rate, by_code, unsorted = outward(rows, items)
    totals = Counter()
    exempt = ZERO
    for (treatment, _, _), amounts in by_rate.items():
        totals.add(amounts)
        if treatment != GstItem.TAXED:
            exempt += amounts["value"]
    totals = {key: totals.get(key, ZERO) for key in ("value", "cgst", "sgst", "igst")}
    claimed = credit(facility, first, last, exempt, totals["value"])
    tax = paise(totals["cgst"] + totals["sgst"] + totals["igst"])
    usable = claimed["full"] + claimed["shared"] - claimed["given_back"]
    titles = dict(
        ChargeItemDefinition.objects.filter(
            pk__in=[pk for pk in unsorted if pk]
        ).values_list("pk", "title")
    )
    return {
        "sales": [
            {"treatment": treatment, "rate": rate, "refund": refund, **amounts}
            for (treatment, rate, refund), amounts in sorted(
                by_rate.items(), key=lambda row: (row[0][0] != "taxed", *row[0][1:])
            )
        ],
        "codes": [
            {"code": code, "rate": rate, **amounts}
            for (code, rate), amounts in sorted(by_code.items())
        ],
        "totals": {**totals, "tax": tax, "exempt": exempt},
        "credit": claimed,
        "to_pay": tax - usable,
        "bills": documents(facility, first, last),
        "unsorted": sorted(
            (
                {"title": titles.get(pk, ""), "value": value}
                for pk, value in unsorted.items()
            ),
            key=lambda row: -row["value"],
        )[:50],
        "not_claimed": [
            {
                "number": row.number,
                "date": row.date,
                "supplier": row.supplier.name if row.supplier else "",
                "tax": row.tax_amount,
            }
            for row in not_claimed(facility, first, last)[:50]
        ],
    }


def documents(facility, first, last):
    """Bills made in these dates: how many, first and last, and numbers GST refuses."""
    start, end = bounds(first, last)
    rows = (
        Invoice.objects.filter(facility=facility)
        .exclude(status="draft")
        .annotate(when=Coalesce("issue_date", "created_date"))
        .filter(when__gte=start, when__lt=end)
        .order_by("when", "pk")
        .values_list("number", "status", "is_refund")
    )
    found = {}
    wrong = []
    for bill, status, refund in rows:
        name = "refunds" if refund else "bills"
        kind = found.setdefault(
            name, {"first": bill, "last": bill, "count": 0, "cancelled": 0}
        )
        kind["last"] = bill
        kind["count"] += 1
        kind["cancelled"] += status not in ("issued", "balanced")
        if not BILL_NUMBER.fullmatch(bill or ""):
            wrong.append(bill or "")
    return {**found, "wrong_numbers": len(wrong), "wrong_example": (wrong or [""])[-1]}


def short(facility, first, last):
    """What a closed month keeps."""
    found = report(facility, first, last)
    return {
        "value": str(paise(found["totals"]["value"])),
        "tax": str(found["totals"]["tax"]),
        "to_pay": str(paise(found["to_pay"])),
    }


# --- Files for the accountant ---------------------------------------------------------


def write(columns, rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        writer.writerow(
            number(cell) if isinstance(cell, Decimal) else safe(cell) for cell in row
        )
    return out.getvalue()


def sales_file(found):
    names = {"taxed": "Taxable", "exempt": "Exempt", "nil": "Nil rated"}
    rows = [
        (
            "Refund" if row["refund"] else "Sale to patients",
            names[row["treatment"]],
            row["rate"],
            *(row[key] for key in ("value", "igst", "cgst", "sgst")),
        )
        for row in found["sales"]
    ]
    for name, kind in (("bills", "Bills"), ("refunds", "Refund bills")):
        if name in found["bills"]:
            row = found["bills"][name]
            rows.append(
                (
                    f"{kind} from {row['first']} to {row['last']}",
                    f"{row['count']} made, {row['cancelled']} cancelled",
                )
            )
    return write(
        ("type", "treatment", "rate", "taxable_value", "igst", "cgst", "sgst_utgst"),
        rows,
    )


def codes_file(found):
    return write(
        ("hsn_sac", "rate", "quantity", "taxable_value", "igst", "cgst", "sgst_utgst"),
        (
            tuple(
                row[key]
                for key in ("code", "rate", "quantity", "value", "igst", "cgst", "sgst")
            )
            for row in found["codes"]
        ),
    )


def purchase_file(facility, first, last):
    return write(
        ("bill_date", "gstin", "supplier", "bill_number", "bill_amount", "tax", "use"),
        (
            (
                row.date,
                row.supplier.gstin,
                row.supplier.name,
                row.bill_number,
                row.amount,
                row.tax_amount,
                "Only for taxed sales"
                if row.category.gst_credit == Category.FULL
                else "Shared (rule 42)",
            )
            for row in bought(facility, first, last)
        ),
    )


def registered(facility):
    return bool(books_of(facility).gstin)


def definitions(facility):
    return (
        ChargeItemDefinition.objects.filter(facility=facility)
        .exclude(status="retired")
        .select_related("category")
        .order_by(F("category__title").asc(nulls_last=True), "title")
    )
