from decimal import Decimal

from care.emr.models import ChargeItemDefinition
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from care_books import gst, ledger, specs
from care_books.books import Conflict, books_of, lock_books, received
from care_books.models import ClosedMonth, GstItem, LedgerAccount, LedgerEntry
from care_books.views import BooksViewSet, name_of

MOST_LINES = 1000


class GstViewSet(BooksViewSet):
    def month(self):
        text = self.request.query_params.get("month") or f"{localdate():%Y-%m}"
        first = specs.MonthSpec.model_validate({"month": text}).first
        return first, ledger.month_end(first)

    def list(self, request, *args, **kwargs):
        self.require("view")
        first, last = self.month()
        return Response(
            {
                "month": f"{first:%Y-%m}",
                "gstin": books_of(self.facility).gstin,
                **gst.report(self.facility, first, last),
            }
        )

    @action(detail=False, methods=["GET"])
    def files(self, request, *args, **kwargs):
        self.require("view")
        first, last = self.month()
        found = gst.report(self.facility, first, last)
        key = f"{first:%Y-%m}"
        return Response(
            {
                "files": [
                    {"file": f"gst-sales-{key}.csv", "csv": gst.sales_file(found)},
                    {"file": f"gst-hsn-{key}.csv", "csv": gst.codes_file(found)},
                    {
                        "file": f"gst-purchases-{key}.csv",
                        "csv": gst.purchase_file(self.facility, first, last),
                    },
                ]
            }
        )

    @action(detail=False, methods=["POST"])
    def registration(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.GstSettingsSpec.model_validate(request.data)
        with transaction.atomic():
            books = lock_books(self.facility)
            if books.gstin != data.gstin:
                books.history = {
                    **books.history,
                    "gstin": [
                        *books.history.get("gstin", []),
                        {
                            "by": name_of(request.user),
                            "at": care_now().isoformat(),
                            "from": books.gstin,
                            "to": data.gstin,
                        },
                    ],
                }
                books.gstin = data.gstin
                books.updated_by = request.user
                books.save()
        return Response({})

    @action(detail=False, methods=["GET", "POST"])
    def items(self, request, *args, **kwargs):
        """What the hospital sells, with its tax. Setting it changes CARE's price."""
        if request.method == "POST":
            return self.save_items()
        self.require("view")
        own = {
            row.definition_id: row
            for row in GstItem.objects.filter(facility=self.facility)
        }
        return Response(
            {
                "items": [
                    gst.item_data(row, own.get(row.pk))
                    for row in gst.definitions(self.facility)
                ]
            }
        )

    def save_items(self):
        """Only new charges get the new price. Bills already made never change."""
        self.require("manage")
        data = specs.GstItemsSpec.model_validate(self.request.data)
        gstin = books_of(self.facility).gstin
        if data.treatment == GstItem.TAXED and not gstin:
            raise ValidationError(
                "Enter the GSTIN of the hospital first. Without one no GST may be taken"
            )
        user = self.request.user
        with transaction.atomic():
            lock_books(self.facility)
            wanted = set(data.ids)
            rows = list(
                ChargeItemDefinition.objects.select_for_update(
                    no_key=True, of=("self",)
                )
                .filter(facility=self.facility, external_id__in=wanted)
                .select_related("category")
                .order_by("pk")
            )
            if len(rows) != len(wanted):
                raise Conflict("The price list has changed. Look at it again")
            for row in rows:
                parts = gst.priced(
                    row,
                    data.rate,
                    gstin[:2],
                    not_admitted=data.not_admitted,
                    same_total=data.same_total,
                )
                if parts != row.price_components:
                    row.price_components = parts
                    row.version += 1
                    row.updated_by = user
                    row.save()
                own = GstItem.objects.filter(definition=row).first() or GstItem(
                    facility=self.facility, definition=row, created_by=user
                )
                own.treatment = data.treatment
                if data.code is not None:
                    own.code = data.code
                own.updated_by = user
                own.save()
        return Response({"saved": len(rows)})


class LedgerViewSet(BooksViewSet):
    def list(self, request, *args, **kwargs):
        """Every account in these dates. The screens make their reports from this."""
        self.require("view")
        dates = self.dates()
        rows = ledger.statement(self.facility, dates.first, dates.last)
        came = sum(
            received(self.facility, dates.first, dates.last).values_list(
                "signed", flat=True
            ),
            Decimal(0),
        )
        return Response(
            {
                "first": dates.first,
                "last": dates.last,
                "starts": ledger.starts(books_of(self.facility)),
                "accounts": rows,
                "received": came,
                "months": self.months(),
            }
        )

    def months(self):
        rows = (
            ClosedMonth.objects.filter(facility=self.facility)
            .select_related("created_by", "reopened_by")
            .order_by("-month", "-pk")[:24]
        )
        return [
            {
                "month": f"{row.month:%Y-%m}",
                "by": name_of(row.created_by),
                "at": row.created_date,
                "gst": row.gst,
                "reopened_by": name_of(row.reopened_by),
                "reopened_at": row.reopened_at,
                "reopen_reason": row.reopen_reason,
            }
            for row in rows
        ]

    @action(detail=False, methods=["GET"])
    def account(self, request, *args, **kwargs):
        """One account, line by line."""
        self.require("view")
        dates, key = self.dates(), request.query_params.get("key", "")
        known = ledger.accounts(self.facility)
        name, group = ledger.name_group(known, key)
        balance, lines = Decimal(0), []
        for row in ledger.entries(self.facility, dates.last):
            amount = row["lines"].get(key)
            if not amount:
                continue
            if row["date"] < dates.first:
                balance += amount
                continue
            lines.append(
                {
                    "date": row["date"],
                    "kind": row["kind"],
                    "note": row["note"],
                    "ref": "" if row["kind"] == "typed" else row["ref"],
                    "amount": amount,
                    "others": [
                        ledger.name_group(known, other)[0]
                        for other in row["lines"]
                        if other != key
                    ],
                }
            )
        opening = balance
        for line in lines:
            balance += line["amount"]
            line["balance"] = balance
        return Response(
            {
                "key": key,
                "name": name,
                "group": group,
                "opening": opening,
                "closing": balance,
                "lines": lines[-MOST_LINES:],
                "more": len(lines) > MOST_LINES,
            }
        )

    @action(detail=False, methods=["GET"])
    def journal(self, request, *args, **kwargs):
        self.require("view")
        dates = self.dates()
        return Response(
            {
                "file": f"journal-{dates.first}-to-{dates.last}.csv",
                "csv": ledger.journal_file(self.facility, dates.first, dates.last),
            }
        )

    @action(detail=False, methods=["GET"])
    def changed(self, request, *args, **kwargs):
        """What is different now from when this month was closed."""
        self.require("view")
        data = specs.MonthSpec.model_validate(request.query_params.dict())
        row = self.closed_month(data.first)
        return Response(ledger.changed_since(self.facility, row))

    def closed_month(self, month):
        row = ledger.closed(self.facility).filter(month=month).first()
        if not row:
            raise Conflict("This month is not closed")
        return row

    @action(detail=False, methods=["POST"], url_path="close-month")
    def close_month(self, request, *args, **kwargs):
        self.require("manage")
        month = specs.MonthSpec.model_validate(request.data).first
        if ledger.month_end(month) >= localdate():
            raise ValidationError("This month is not over yet")
        with transaction.atomic():
            books = lock_books(self.facility)
            if ledger.month_end(month) < ledger.starts(books):
                raise ValidationError("The accounts start after this month")
            if ledger.is_closed(self.facility, month):
                raise Conflict("This month is already closed")
            ClosedMonth.objects.create(
                **self.signed(month=month, **ledger.freeze(self.facility, month))
            )
        return Response({})

    @action(detail=False, methods=["POST"], url_path="reopen-month")
    def reopen_month(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.ReopenMonthSpec.model_validate(request.data)
        with transaction.atomic():
            lock_books(self.facility)
            row = self.closed_month(data.first)
            row.reopened_at = care_now()
            row.reopened_by = row.updated_by = request.user
            row.reopen_reason = data.reason
            row.save()
        return Response({})


class EntryViewSet(BooksViewSet):
    """Entries the accountant types."""

    def list(self, request, *args, **kwargs):
        self.require("view")
        dates = self.dates()
        known = ledger.accounts(self.facility)
        rows = (
            self.mine(LedgerEntry)
            .filter(date__range=(dates.first, dates.last))
            .select_related("created_by", "cancelled_by")
            .order_by("-date", "-pk")[:MOST_LINES]
        )
        return Response(
            {
                "entries": [
                    {
                        "id": str(row.external_id),
                        "date": row.date,
                        "note": row.note,
                        "by": name_of(row.created_by),
                        "cancelled": row.cancelled_at is not None,
                        "cancelled_by": name_of(row.cancelled_by),
                        "cancel_reason": row.cancel_reason,
                        "lines": [
                            {
                                "name": ledger.name_group(known, line["account"])[0],
                                "amount": Decimal(line["amount"]),
                            }
                            for line in row.lines
                        ],
                    }
                    for row in rows
                ],
                # For the form: every account an entry may use.
                "accounts": [
                    {"key": key, "name": name, "group": group}
                    for key, (name, group) in self.usable(known).items()
                ],
            }
        )

    def usable(self, known):
        """The cash book is counted by people, so cash only moves there."""
        gone = {
            f"own:{pk}"
            for pk in LedgerAccount._base_manager.filter(  # noqa: SLF001
                facility=self.facility, deleted=True
            ).values_list("external_id", flat=True)
        }
        return {
            key: value
            for key, value in known.items()
            if key != "cash" and key not in gone
        }

    def check_open(self, day):
        if day < ledger.starts(books_of(self.facility)):
            raise ValidationError("The accounts start after this day")
        if ledger.is_closed(self.facility, day):
            raise Conflict(
                "This month is closed. Use a later date, or reopen the month"
            )

    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.EntrySpec.model_validate(request.data)
        usable = self.usable(ledger.accounts(self.facility))
        for line in data.lines:
            if line.account not in usable:
                raise ValidationError(
                    "Use the cash book for cash, and accounts from the list"
                )
        with transaction.atomic():
            lock_books(self.facility)
            self.check_open(data.date)
            row = LedgerEntry.objects.create(
                **self.signed(
                    date=data.date,
                    note=data.note,
                    lines=[
                        {"account": x.account, "amount": str(x.debit - x.credit)}
                        for x in data.lines
                    ],
                )
            )
        return Response({"id": str(row.external_id)})

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            lock_books(self.facility)
            row = self.find(self.mine(LedgerEntry), kwargs["external_id"])
            if row.cancelled_at:
                raise Conflict("This was already cancelled")
            self.check_open(row.date)
            row.cancelled_at = care_now()
            row.cancelled_by = row.updated_by = request.user
            row.cancel_reason = data.reason
            row.save()
        return Response({})


class AccountViewSet(BooksViewSet):
    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.AccountSpec.model_validate(request.data)
        try:
            with transaction.atomic():
                row = LedgerAccount.objects.create(**self.signed(**data.model_dump()))
        except IntegrityError as error:
            raise Conflict("This name is already in the list") from error
        return Response({"key": f"own:{row.external_id}"})

    def destroy(self, request, *args, **kwargs):
        """Entries already made keep it."""
        self.require("manage")
        row = self.find(self.mine(LedgerAccount), kwargs["external_id"])
        row.deleted = True
        row.updated_by = request.user
        row.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})
