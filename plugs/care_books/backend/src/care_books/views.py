from decimal import Decimal

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.timezone import localdate
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_books import specs
from care_books.books import (
    DAY,
    ZERO,
    Conflict,
    bill_key,
    books_of,
    cancel_movement,
    cash_book,
    cash_day,
    changed_since,
    counts,
    expenses,
    last_count,
    lock_books,
    paise,
    same_bill,
    summary,
    unpaid,
)
from care_books.export import day_book, to_csv, totals
from care_books.models import (
    BankMove,
    CashCount,
    Category,
    Expense,
    ExpenseEvent,
    ExpensePayment,
    Supplier,
)

MOST = 500
COMMON = (
    "Rent",
    "Electricity and water",
    "Medicines and supplies",
    "Repairs and maintenance",
    "Salaries",
    "Cleaning and laundry",
    "Food",
    "Phone and internet",
    "Other",
)
# Payments the law asks for, and things that last for years.
PAYING = (
    ("Salaries", "salaries_due"),
    ("Provident fund (PF)", "pf_due"),
    ("ESI", "esi_due"),
    ("Professional tax", "pt_due"),
    ("Income tax of staff (TDS)", "tds_due"),
    ("GST payment", "gst_out"),
    ("Equipment and furniture", "equipment"),
)
# What a change to an expense records, and how each value is written down.
RECORDED = (
    "date",
    "category",
    "supplier",
    "amount",
    "tax_amount",
    "bill_number",
    "due_date",
    "note",
)


def name_of(user):
    return user and (user.get_full_name() or user.username)


def item(row):
    return row and {"id": str(row.external_id), "name": row.name}


def supplier_data(supplier):
    return {**item(supplier), "phone": supplier.phone, "gstin": supplier.gstin}


def category_data(category):
    return {
        **item(category),
        "posts_to": category.posts_to,
        "gst_credit": category.gst_credit,
    }


def expense_data(expense):
    return {
        "id": str(expense.external_id),
        "number": expense.number,
        "date": expense.date,
        "category": item(expense.category),
        "supplier": item(expense.supplier),
        "amount": expense.amount,
        "tax_amount": expense.tax_amount,
        "paid": expense.paid,
        "bill_number": expense.bill_number,
        "due_date": expense.due_date,
        "note": expense.note,
        "status": expense.status,
        "version": expense.version,
        "entered_by": name_of(expense.created_by),
    }


def movement_data(entry):
    return {
        "id": str(entry.external_id),
        "date": entry.date,
        "entered_date": entry.entered_date,
        "amount": entry.amount,
        "reference": entry.reference,
        "by": name_of(entry.created_by),
        "cancelled": entry.cancelled_at is not None,
        "cancelled_by": name_of(entry.cancelled_by),
        "cancel_reason": entry.cancel_reason,
        "reversed_on": entry.reversed_on,
    }


def count_data(count, changed=ZERO):
    return {
        "id": str(count.external_id),
        **{
            key: getattr(count, key)
            for key in (
                "first",
                "last",
                "opening",
                "received",
                "late",
                "spent",
                "to_bank",
                "from_bank",
                "expected",
                "counted",
                "difference",
                "notes",
                "explanation",
                "status",
                "confirmed_at",
                "reopened_at",
                "reopen_reason",
            )
        },
        "counted_by": name_of(count.created_by),
        "counted_at": count.created_date,
        "confirmed_by": name_of(count.confirmed_by),
        "reopened_by": name_of(count.reopened_by),
        # What CARE changed in these days since the count. The snapshot stays.
        "changed": changed,
    }


class BooksViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "view": "can_view_books_in_facility",
        "enter": "can_enter_books_expense_in_facility",
        "approve": "can_approve_books_expense_in_facility",
        "close": "can_close_books_cash_day_in_facility",
        "manage": "can_manage_books_in_facility",
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def may(self, key):
        return bool(
            AuthorizationController.call(
                self.PERMISSIONS[key], self.request.user, self.facility
            )
        )

    def require(self, *keys):
        """Any one of these is enough."""
        if not any(self.may(key) for key in keys):
            raise PermissionDenied("You do not have permission to do this")

    def find(self, queryset, external_id):
        return get_object_or_404(queryset, external_id=external_id)

    def mine(self, model):
        return model.objects.filter(facility=self.facility)

    def dates(self):
        params = self.request.query_params
        return specs.DatesSpec.model_validate(
            {key: params[key] for key in ("first", "last") if key in params}
        )

    def signed(self, **extra):
        user = self.request.user
        return {
            "facility": self.facility,
            "created_by": user,
            "updated_by": user,
        } | extra


class UpiViewSet(BooksViewSet):
    """For the bill page: whoever may read a bill may see where it is paid."""

    def list(self, request, *args, **kwargs):
        if not AuthorizationController.call(
            "can_read_invoice_in_facility", request.user, self.facility
        ):
            raise PermissionDenied("You do not have permission to do this")
        books = books_of(self.facility)
        return Response(
            {
                "id": books.upi_id,
                "name": books.upi_name or self.facility.name,
                "gstin": books.gstin,
            }
        )


class ConfigViewSet(BooksViewSet):
    def list(self, request, *args, **kwargs):
        self.require(*self.PERMISSIONS)
        books = books_of(self.facility)
        return Response(
            {
                "permissions": {key: self.may(key) for key in self.PERMISSIONS},
                "today": localdate(),
                "approval_limit": books.approval_limit,
                "cash_start": books.cash_start,
                "opening_cash": books.opening_cash,
                "upi_id": books.upi_id,
                "upi_name": books.upi_name,
                "gstin": books.gstin,
                "cash_started": counts(self.facility).exists(),
                "changes": books.history.get("settings", [])[:-21:-1]
                if self.may("manage")
                else [],
                "categories": [
                    category_data(row) for row in self.mine(Category).order_by("name")
                ],
                "suppliers": [
                    supplier_data(row) for row in self.mine(Supplier).order_by("name")
                ],
            }
        )

    @staticmethod
    def written(books):
        limit = books.approval_limit
        return {
            "approval_limit": None if limit is None else str(paise(limit)),
            "cash_start": books.cash_start and str(books.cash_start),
            "opening_cash": str(paise(books.opening_cash)),
            "upi_id": books.upi_id,
            "upi_name": books.upi_name,
        }

    # Not named "settings": Django REST framework keeps its own there.
    @action(detail=False, methods=["POST"], url_path="settings")
    def save_settings(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.SettingsSpec.model_validate(request.data)
        with transaction.atomic():
            books = lock_books(self.facility)
            before = self.written(books)
            start = (data.cash_start, data.opening_cash)
            if start != (books.cash_start, books.opening_cash):
                if last_count(self.facility):
                    raise Conflict(
                        "Cash has already been counted, so the start cannot change"
                    )
                books.cash_start, books.opening_cash = start
            books.approval_limit = data.approval_limit
            if data.upi_id is not None:
                books.upi_id = data.upi_id
            if data.upi_name is not None:
                books.upi_name = data.upi_name
            after = self.written(books)
            if after != before:
                # Kept for good: a limit lifted for one expense must leave a trace.
                books.history = {
                    "settings": [
                        *books.history.get("settings", []),
                        {
                            "by": name_of(request.user),
                            "user": str(request.user.external_id),
                            "at": care_now().isoformat(),
                            "from": before,
                            "to": after,
                        },
                    ]
                }
            books.created_by = books.created_by or request.user
            books.updated_by = request.user
            books.save()
        return Response({})


class SummaryViewSet(BooksViewSet):
    def list(self, request, *args, **kwargs):
        self.require("view")
        dates = self.dates()
        return Response(
            {
                "first": dates.first,
                "last": dates.last,
                **summary(self.facility, dates.first, dates.last),
                "waiting": self.mine(Expense).filter(status=Expense.WAITING).count(),
            }
        )

    @action(detail=False, methods=["GET"])
    def export(self, request, *args, **kwargs):
        self.require("view")
        dates = self.dates()
        rows = day_book(self.facility, dates.first, dates.last)
        return Response(
            {
                "file": f"day-book-{dates.first}-to-{dates.last}.csv",
                "csv": to_csv(rows),
                "rows": len(rows),
                **totals(rows),
            }
        )


class ExpenseBase(BooksViewSet):
    """What the expense and payment addresses share."""

    SEE = ("view", "enter", "approve")

    def details(self, expense):
        return {
            **expense_data(expense),
            "own": self.changed_by(expense, self.request.user),
            "payments": [
                {**movement_data(p), "method": p.method}
                for p in expense.payments.select_related(
                    "created_by", "cancelled_by"
                ).order_by("pk")
            ],
            "events": [
                {
                    "action": e.action,
                    "reason": e.reason,
                    "changes": e.changes,
                    "by": name_of(e.created_by),
                    "at": e.created_date,
                }
                for e in expense.events.select_related("created_by").order_by("pk")
            ],
        }

    def done(self, expense, **extra):
        fresh = expenses(self.facility).get(pk=expense.pk)
        return Response({**self.details(fresh), **extra})

    @staticmethod
    def changed_by(expense, user):
        """Whether this person entered or changed it, so may not approve it."""
        return expense.events.filter(
            action__in=("entered", "changed"), created_by=user
        ).exists()

    def undo(self, payment, reason):
        cancel_movement(payment, self.request.user, reason)


class ExpenseViewSet(ExpenseBase):
    def list(self, request, *args, **kwargs):
        self.require(*self.SEE)
        dates, params = self.dates(), request.query_params
        rows = expenses(self.facility).filter(date__range=(dates.first, dates.last))
        if params.get("status"):
            rows = rows.filter(status=params["status"])
        return self.page(rows.order_by("-date", "-number"))

    def page(self, rows):
        found = list(rows[: MOST + 1])
        return Response(
            {
                "expenses": [expense_data(row) for row in found[:MOST]],
                "more": len(found) > MOST,
            }
        )

    @action(detail=False, methods=["GET"])
    def unpaid(self, request, *args, **kwargs):
        self.require(*self.SEE)
        return self.page(unpaid(self.facility).order_by("due_date", "date", "number"))

    @action(detail=False, methods=["GET"])
    def waiting(self, request, *args, **kwargs):
        self.require(*self.SEE)
        rows = expenses(self.facility).filter(status=Expense.WAITING)
        return self.page(rows.order_by("date", "number"))

    @action(detail=False, methods=["GET"])
    def duplicate(self, request, *args, **kwargs):
        """Asked while the person types, to warn before they save."""
        self.require("enter")
        params = request.query_params
        supplier = self.find(self.mine(Supplier), params.get("supplier"))
        but = params.get("but")
        found = same_bill(
            self.facility,
            supplier,
            params.get("bill_number", ""),
            but and self.find(self.mine(Expense), but),
        )
        return Response(
            {
                "found": found
                and {
                    "number": found.number,
                    "date": found.date,
                    "amount": found.amount,
                }
            }
        )

    def retrieve(self, request, *args, **kwargs):
        self.require(*self.SEE)
        expense = self.find(expenses(self.facility), kwargs["external_id"])
        return Response(self.details(expense))

    def note(self, expense, what, reason="", changes=()):
        ExpenseEvent.objects.create(
            expense=expense,
            action=what,
            reason=reason,
            changes=list(changes),
            created_by=self.request.user,
            updated_by=self.request.user,
        )

    def locked(self):
        """The books, then the expense as it is now. Needs a transaction."""
        books = lock_books(self.facility)
        expense = self.find(
            self.mine(Expense).select_for_update(no_key=True, of=("self",)),
            self.kwargs["external_id"],
        )
        return books, expense

    def fill(self, books, expense, data):
        """Set what was typed, and decide whether a second person must approve."""
        categories, suppliers = self.mine(Category), self.mine(Supplier)
        if expense.pk:
            # One that is no longer used may stay on an old expense.
            everything = Q(facility=self.facility)
            keep = Q(deleted=False)
            categories = Category._base_manager.filter(  # noqa: SLF001
                everything, keep | Q(pk=expense.category_id)
            )
            suppliers = Supplier._base_manager.filter(  # noqa: SLF001
                everything, keep | Q(pk=expense.supplier_id)
            )
        expense.category = self.find(categories, data.category)
        expense.supplier = data.supplier and self.find(suppliers, data.supplier)
        for key in ("date", "amount", "tax_amount", "bill_number", "due_date", "note"):
            setattr(expense, key, getattr(data, key))
        expense.bill_key = bill_key(data.bill_number)
        limit = books.approval_limit
        above = limit is not None and data.amount > limit
        expense.status = Expense.WAITING if above else Expense.APPROVED
        if not data.duplicate_ok:
            same = same_bill(self.facility, expense.supplier, data.bill_number, expense)
            if same:
                message = (
                    f"This supplier's bill {data.bill_number} is already entered as "
                    f"E-{same.number}"
                )
                raise ValidationError(message)

    def create(self, request, *args, **kwargs):
        self.require("enter")
        data = specs.NewExpenseSpec.model_validate(request.data)
        with transaction.atomic():
            books = lock_books(self.facility)
            expense = Expense(**self.signed())
            self.fill(books, expense, data)
            if expense.status == Expense.WAITING and data.method:
                raise ValidationError(
                    "This amount needs approval first. Save it as not paid yet, and "
                    "enter the payment after someone approves it"
                )
            books.last_number += 1
            books.save(update_fields=["last_number", "modified_date"])
            expense.number = books.last_number
            expense.save()
            self.note(expense, "entered")
            moved_to = data.method and self.add_payment(
                expense,
                data.amount,
                data.method,
                data.paid_on or data.date,
                data.reference,
            )
        return self.done(expense, moved_to=moved_to)

    def update(self, request, *args, **kwargs):
        self.require("enter")
        data = specs.ExpenseChangeSpec.model_validate(request.data)
        with transaction.atomic():
            books, expense = self.locked()
            self.check_version(expense, data.version)
            if expense.status == Expense.CANCELLED:
                raise Conflict("This expense was cancelled")
            before = self.written(expense)
            self.fill(books, expense, data)
            changes = [
                {"field": key, "from": before[key], "to": value}
                for key, value in self.written(expense).items()
                if value != before[key]
            ]
            if not changes:
                raise ValidationError("Nothing was changed")
            if expense.amount < self.paid(expense):
                raise ValidationError(
                    "More than this is already paid. Cancel a payment first"
                )
            expense.version += 1
            expense.updated_by = request.user
            expense.save()
            self.note(expense, "changed", data.reason, changes)
        return self.done(expense)

    @staticmethod
    def written(expense):
        def text(value):
            if value is None:
                return None
            return str(paise(value) if isinstance(value, Decimal) else value)

        return {key: text(getattr(expense, key)) for key in RECORDED}

    @staticmethod
    def check_version(expense, version):
        if expense.version != version:
            raise Conflict("Someone has changed this expense. Look at it again")

    @staticmethod
    def paid(expense):
        return sum(
            expense.payments.filter(cancelled_at__isnull=True).values_list(
                "amount", flat=True
            ),
            ZERO,
        )

    def add_payment(self, expense, amount, method, day, reference):
        """Returns the day cash was moved to, if its own day is closed."""
        is_cash = method == ExpensePayment.CASH
        date = cash_day(self.facility, day) if is_cash else day
        ExpensePayment.objects.create(
            **self.signed(
                expense=expense,
                amount=amount,
                method=method,
                date=date,
                entered_date=day,
                reference=reference,
            )
        )
        return date if date != day else None

    @action(detail=True, methods=["POST"])
    def pay(self, request, *args, **kwargs):
        self.require("enter")
        data = specs.PaymentSpec.model_validate(request.data)
        with transaction.atomic():
            _, expense = self.locked()
            if expense.status == Expense.WAITING:
                raise Conflict("Someone must approve this expense before it is paid")
            if expense.status != Expense.APPROVED:
                raise Conflict("This expense was refused or cancelled")
            left = expense.amount - self.paid(expense)
            if data.amount > left:
                raise Conflict(
                    f"Only {left} is left to pay on this bill"
                    if left
                    else "This bill is already fully paid"
                )
            moved_to = self.add_payment(
                expense, data.amount, data.method, data.date, data.reference
            )
        return self.done(expense, moved_to=moved_to)

    @action(detail=True, methods=["POST"])
    def decide(self, request, *args, **kwargs):
        self.require("approve")
        data = specs.DecisionSpec.model_validate(request.data)
        with transaction.atomic():
            _, expense = self.locked()
            if self.changed_by(expense, request.user):
                raise PermissionDenied(
                    "Someone else must decide an expense you entered or changed"
                )
            if expense.status != Expense.WAITING:
                raise Conflict("This expense is not waiting for approval")
            self.check_version(expense, data.version)
            if not data.approve and self.paid(expense):
                raise Conflict(
                    "Part of this is already paid. Cancel the expense instead"
                )
            expense.status = Expense.APPROVED if data.approve else Expense.REFUSED
            expense.updated_by = request.user
            expense.save()
            self.note(expense, expense.status, data.reason)
        return self.done(expense)

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        """Cancels its payments too. All of it stays in the history."""
        self.require("enter")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            _, expense = self.locked()
            if expense.status == Expense.CANCELLED:
                raise Conflict("This expense was already cancelled")
            for payment in expense.payments.filter(cancelled_at__isnull=True):
                self.undo(payment, data.reason)
            expense.status = Expense.CANCELLED
            expense.version += 1
            expense.updated_by = request.user
            expense.save()
            self.note(expense, "cancelled", data.reason)
        return self.done(expense)


class PaymentViewSet(ExpenseBase):
    """Only cancelling: a payment is made on its expense and read there."""

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require("enter")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            lock_books(self.facility)
            payment = self.find(
                self.mine(ExpensePayment).select_related("expense"),
                kwargs["external_id"],
            )
            if payment.cancelled_at:
                raise Conflict("This payment was already cancelled")
            self.undo(payment, data.reason)
        return self.done(payment.expense, moved_to=payment.reversed_on)


class CashViewSet(BooksViewSet):
    SEE = ("view", "close")
    KEPT = 60

    def list(self, request, *args, **kwargs):
        """The open day, and the days closed before it."""
        self.require(*self.SEE)
        books = books_of(self.facility)
        if not books.cash_start:
            return Response({"started": False})
        before = last_count(self.facility)
        today = localdate()
        history = list(
            self.mine(CashCount)
            .select_related("created_by", "confirmed_by", "reopened_by")
            .order_by("-last", "-pk")[: self.KEPT]
        )
        standing = [c for c in history if c.status != CashCount.REOPENED]
        changed = changed_since(self.facility, standing)
        first = before.last + DAY if before else books.cash_start
        result = {
            "started": True,
            "first": first,
            "today": today,
            "open": None,
            "counts": [count_data(c, changed.get(c.pk, ZERO)) for c in history],
        }
        waiting = before and before.status == CashCount.COUNTED
        if waiting:
            result["own_count"] = before.created_by_id == request.user.pk
        if not waiting and first <= today:
            last = self.last_day(request.query_params.get("last"), first, today)
            result["open"] = cash_book(books, last)
        since = (first, max(first, today))
        moves = self.mine(BankMove).select_related("created_by", "cancelled_by")
        result["moves"] = [
            {**movement_data(move), "kind": move.kind}
            for move in moves.filter(
                Q(date__range=since) | Q(reversed_on__range=since)
            ).order_by("-date", "-pk")[:MOST]
        ]
        return Response(result)

    @staticmethod
    def last_day(text, first, today):
        """The end of the count. An older choice than the open days falls back."""
        day = specs.DatesSpec.model_validate(
            {"first": text or today, "last": text or today}
        ).last
        return day if first <= day <= today else today

    @action(detail=False, methods=["POST"])
    def count(self, request, *args, **kwargs):
        """Closes the days up to `last`. From here on their cash entries are locked."""
        self.require("close")
        data = specs.CountSpec.model_validate(request.data)
        with transaction.atomic():
            books = lock_books(self.facility)
            if not books.cash_start:
                raise ValidationError("Set the first day of the cash book first")
            before = last_count(self.facility)
            if before and before.status == CashCount.COUNTED:
                raise Conflict("The last count is still waiting for a second person")
            if before and data.last <= before.last:
                raise Conflict("This day is already closed")
            if not books.cash_start <= data.last <= localdate():
                raise ValidationError("Choose a day between the start and today")
            figures = cash_book(books, data.last)
            if paise(data.expected) != figures["expected"]:
                raise Conflict(
                    "The expected cash has just changed. Look at the new amount"
                )
            if data.counted != figures["expected"] and not data.explanation:
                raise ValidationError("Explain why the cash is different")
            figures.pop("refunds")
            count = CashCount.objects.create(
                **self.signed(
                    **figures,
                    counted=data.counted,
                    notes={
                        **{note: n for note, n in (data.notes or {}).items() if n},
                        **(
                            {"other": str(data.other)}
                            if data.notes is not None and data.other
                            else {}
                        ),
                    },
                    explanation=data.explanation,
                )
            )
        return Response(count_data(count))

    def latest(self, external_id):
        """Only the latest count can change: later days start from its cash."""
        lock_books(self.facility)
        count = self.find(self.mine(CashCount), external_id)
        latest = last_count(self.facility)
        if not latest or latest.pk != count.pk:
            raise Conflict("Only the latest closed day can be changed")
        return count

    @action(detail=True, methods=["POST"])
    def confirm(self, request, *args, **kwargs):
        self.require("close")
        with transaction.atomic():
            count = self.latest(kwargs["external_id"])
            if count.status != CashCount.COUNTED:
                raise Conflict("This count was already confirmed")
            if count.created_by_id == request.user.pk:
                raise PermissionDenied("Someone else must confirm your count")
            count.status = CashCount.CONFIRMED
            count.confirmed_by = count.updated_by = request.user
            count.confirmed_at = care_now()
            count.save()
        return Response(count_data(count))

    @action(detail=True, methods=["POST"])
    def reopen(self, request, *args, **kwargs):
        """Before it is confirmed a count can be sent back; after that, a manager."""
        self.require("close", "manage")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            count = self.latest(kwargs["external_id"])
            if count.status == CashCount.CONFIRMED:
                self.require("manage")
            count.status = CashCount.REOPENED
            count.reopened_by = count.updated_by = request.user
            count.reopened_at = care_now()
            count.reopen_reason = data.reason
            count.save()
        return Response(count_data(count))


class BankMoveViewSet(BooksViewSet):
    def create(self, request, *args, **kwargs):
        self.require("close")
        data = specs.BankMoveSpec.model_validate(request.data)
        with transaction.atomic():
            lock_books(self.facility)
            date = cash_day(self.facility, data.date)
            move = BankMove.objects.create(
                **self.signed(
                    kind=data.kind,
                    amount=data.amount,
                    date=date,
                    entered_date=data.date,
                    reference=data.reference,
                )
            )
        moved_to = date if date != data.date else None
        return Response({**movement_data(move), "moved_to": moved_to})

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require("close")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            lock_books(self.facility)
            move = self.find(self.mine(BankMove), kwargs["external_id"])
            if move.cancelled_at:
                raise Conflict("This was already cancelled")
            cancel_movement(move, request.user, data.reason)
        return Response({**movement_data(move), "moved_to": move.reversed_on})


class NamedViewSet(BooksViewSet):
    """A short list the hospital keeps: categories or suppliers."""

    KEY = MODEL = SPEC = None

    def save_row(self, row):
        data = self.SPEC.model_validate(self.request.data)
        for name, value in data.model_dump(exclude_none=True).items():
            setattr(row, name, value)
        row.updated_by = self.request.user
        try:
            with transaction.atomic():
                row.save()
        except IntegrityError as error:
            raise Conflict("This name is already in the list") from error
        return Response(item(row))

    def create(self, request, *args, **kwargs):
        self.require(self.KEY)
        return self.save_row(self.MODEL(**self.signed()))

    def update(self, request, *args, **kwargs):
        self.require(self.KEY)
        return self.save_row(self.find(self.mine(self.MODEL), kwargs["external_id"]))

    def destroy(self, request, *args, **kwargs):
        """Expenses already entered keep it."""
        self.require(self.KEY)
        row = self.find(self.mine(self.MODEL), kwargs["external_id"])
        row.deleted = True
        row.updated_by = request.user
        row.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


class CategoryViewSet(NamedViewSet):
    KEY, MODEL, SPEC = "manage", Category, specs.CategorySpec

    def add_missing(self, model, rows):
        have = {
            name.lower() for name in self.mine(model).values_list("name", flat=True)
        }
        for name, place in rows:
            if name.lower() in have:
                self.mine(model).filter(name__iexact=name).update(posts_to=place)
            else:
                model.objects.create(**self.signed(name=name, posts_to=place))

    @action(detail=False, methods=["POST"])
    def common(self, request, *args, **kwargs):
        """Fills an empty list with names most hospitals use, and adds the payments."""
        self.require("manage")
        with transaction.atomic():
            lock_books(self.facility)
            if not self.mine(Category).exists():
                self.add_missing(Category, [(name, "") for name in COMMON])
            self.add_missing(Category, PAYING)
        return Response({})


class SupplierViewSet(NamedViewSet):
    KEY, MODEL, SPEC = "enter", Supplier, specs.SupplierSpec
