"""Daily books of a hospital. Income is never stored here: CARE's payments have it."""

from care.emr.models import EMRBaseModel
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower


def rupees(**kwargs):
    return models.DecimalField(max_digits=14, decimal_places=2, **kwargs)


def person(**kwargs):
    return models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", **kwargs
    )


class Books(EMRBaseModel):
    """One row for each hospital: its settings, and the lock that every step takes."""

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    # Above this an expense needs a second person. None: no expense does.
    approval_limit = rupees(null=True, blank=True)
    # The cash book starts with this much cash, before the first entry of this day.
    cash_start = models.DateField(null=True, blank=True)
    opening_cash = rupees(default=0)
    last_number = models.PositiveIntegerField(default=0)
    # Where patients pay by phone. It is on every unpaid bill as a QR code.
    upi_id = models.CharField(max_length=100, blank=True, default="")
    upi_name = models.CharField(max_length=60, blank=True, default="")
    # Empty: the hospital is not registered for GST, and no tax credit is counted.
    gstin = models.CharField(max_length=15, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility"],
                condition=Q(deleted=False),
                name="books_one_per_hospital",
            )
        ]

    def __str__(self):
        return f"books {self.external_id}"


class Category(EMRBaseModel):
    NO_CREDIT, SHARED, FULL = "none", "shared", "full"

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    name = models.CharField(max_length=60)
    # Empty: a cost. Otherwise the account it goes to, such as "salaries_due": the
    # payslips already made the cost, and this only pays it. See ledger.PAYS.
    posts_to = models.CharField(max_length=20, blank=True, default="")
    # GST on these bills: not claimed, claimed for the taxed part of what the hospital
    # sells (rule 42), or claimed in full because it is only for taxed sales.
    gst_credit = models.CharField(max_length=10, default=NO_CREDIT)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                F("facility"),
                Lower("name"),
                condition=Q(deleted=False),
                name="books_category_name_once",
            )
        ]

    def __str__(self):
        return self.name


class Supplier(EMRBaseModel):
    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20, blank=True, default="")
    gstin = models.CharField(max_length=15, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                F("facility"),
                Lower("name"),
                condition=Q(deleted=False),
                name="books_supplier_name_once",
            )
        ]

    def __str__(self):
        return self.name


class Expense(EMRBaseModel):
    """One bill, or one expense without a bill. What was paid is in the payments."""

    WAITING, APPROVED = "waiting", "approved"
    REFUSED, CANCELLED = "refused", "cancelled"

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    number = models.PositiveIntegerField()
    date = models.DateField(db_index=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="+")
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # The whole bill. The tax is the part of it printed on the bill, never worked out.
    amount = rupees()
    tax_amount = rupees(null=True, blank=True)
    bill_number = models.CharField(max_length=60, blank=True, default="")
    # The bill number without spaces, dashes and small letters, to find repeats.
    bill_key = models.CharField(max_length=60, blank=True, default="", db_index=True)
    due_date = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=20, default=APPROVED, db_index=True)
    # Goes up with each change, so nobody approves or changes what they did not see.
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "number"],
                condition=Q(deleted=False),
                name="books_expense_number_once",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="books_expense_above_zero"
            ),
            models.CheckConstraint(
                condition=Q(tax_amount__isnull=True)
                | Q(tax_amount__gte=0, tax_amount__lte=F("amount")),
                name="books_tax_within_amount",
            ),
        ]

    def __str__(self):
        return f"expense {self.number}"


class ExpenseEvent(EMRBaseModel):
    """What was done to an expense, by whom and when. Only ever added to."""

    expense = models.ForeignKey(
        Expense, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=20)
    reason = models.CharField(max_length=500, blank=True, default="")
    changes = models.JSONField(default=list)

    def __str__(self):
        return f"{self.action} {self.external_id}"


class Movement(EMRBaseModel):
    """Money that moved. Mistakes are cancelled, never changed.

    `date` is the day in the books. When cash of a closed day is cancelled that day
    stays as it was, and the money comes back on `reversed_on`.
    """

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    date = models.DateField(db_index=True)
    # The day the person entered, if that day's cash was already closed.
    entered_date = models.DateField()
    amount = rupees()
    reference = models.CharField(max_length=100, blank=True, default="")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = person(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, default="")
    reversed_on = models.DateField(null=True, blank=True, db_index=True)

    class Meta:
        abstract = True
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="%(class)s_books_above_zero"
            )
        ]


class ExpensePayment(Movement):
    CASH = "cash"

    expense = models.ForeignKey(
        Expense, on_delete=models.PROTECT, related_name="payments"
    )
    method = models.CharField(max_length=10)

    @property
    def is_cash(self):
        return self.method == self.CASH

    def __str__(self):
        return f"payment {self.external_id}"


class BankMove(Movement):
    """Cash taken to the bank, or brought from it."""

    TO_BANK, FROM_BANK = "to_bank", "from_bank"
    is_cash = True

    kind = models.CharField(max_length=10)

    def __str__(self):
        return f"{self.kind} {self.external_id}"


class CashCount(EMRBaseModel):
    """Cash counted at the end of `last`. It closes every open day up to then.

    The figures are what the books said at that moment and are never updated.
    `created_by` counted the cash.
    """

    COUNTED, CONFIRMED, REOPENED = "counted", "confirmed", "reopened"

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    first = models.DateField()
    last = models.DateField()
    opening = rupees()
    received = models.DecimalField(max_digits=20, decimal_places=6)
    # What CARE changed in earlier days after they were closed.
    late = models.DecimalField(max_digits=20, decimal_places=6)
    spent = rupees()
    to_bank = rupees()
    from_bank = rupees()
    expected = rupees()
    counted = rupees()
    # {"500": 12, ...}, or empty when only the total was entered.
    notes = models.JSONField(default=dict)
    explanation = models.CharField(max_length=500, blank=True, default="")
    # All cash CARE had recorded from the start of the books to `last`.
    care_total = models.DecimalField(max_digits=20, decimal_places=6)
    status = models.CharField(max_length=20, default=COUNTED, db_index=True)
    confirmed_by = person(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    reopened_by = person(null=True, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "last"],
                condition=Q(deleted=False) & ~Q(status="reopened"),
                name="books_day_closed_once",
            ),
            models.CheckConstraint(
                condition=Q(last__gte=F("first")), name="books_count_in_order"
            ),
        ]

    @property
    def difference(self):
        return self.counted - self.expected

    def __str__(self):
        return f"cash count {self.last}"


class GstItem(EMRBaseModel):
    """How the law treats one thing the hospital bills. The rate is in CARE's price."""

    TAXED, EXEMPT, NIL = "taxed", "exempt", "nil"

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    definition = models.ForeignKey(
        "emr.ChargeItemDefinition", on_delete=models.PROTECT, related_name="+"
    )
    treatment = models.CharField(max_length=10)
    # HSN for goods, SAC for services.
    code = models.CharField(max_length=8, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["definition"],
                condition=Q(deleted=False),
                name="books_gst_item_once",
            )
        ]

    def __str__(self):
        return f"gst {self.external_id}"


class LedgerAccount(EMRBaseModel):
    """An account the hospital adds itself, such as a bank loan."""

    GROUPS = ("asset", "liability", "capital", "income", "expense")

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    name = models.CharField(max_length=60)
    group = models.CharField(max_length=10)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                F("facility"),
                Lower("name"),
                condition=Q(deleted=False),
                name="books_account_name_once",
            )
        ]

    def __str__(self):
        return self.name


class LedgerEntry(EMRBaseModel):
    """An entry typed by the accountant. All others are worked out (ledger.py).

    `lines` is [{"account": key, "amount": "100.00"}], debit above zero, credit below.
    """

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    date = models.DateField(db_index=True)
    note = models.CharField(max_length=500)
    lines = models.JSONField()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = person(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, default="")

    def __str__(self):
        return f"entry {self.external_id}"


class ClosedMonth(EMRBaseModel):
    """What the accounts said when a month was given to the accountant.

    Bills in CARE can still change after that. The page then shows the difference.
    """

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    month = models.DateField()
    # {account key: balance at the end of the month}, and the GST totals.
    balances = models.JSONField()
    gst = models.JSONField()
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopened_by = person(null=True, blank=True)
    reopen_reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "month"],
                condition=Q(deleted=False, reopened_at__isnull=True),
                name="books_month_closed_once",
            )
        ]

    def __str__(self):
        return f"closed {self.month}"


class OnlinePayment(EMRBaseModel):
    """One request to pay a bill online, sent to a payment company (gateway.py).

    `payment` is what CARE recorded once the company confirmed the money. A row never
    records money twice: the payment is made while this row is locked.
    """

    NEW, OPEN, PAID = "new", "open", "paid"
    EXPIRED, CANCELLED, FAILED = "expired", "cancelled", "failed"

    facility = models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )
    invoice = models.ForeignKey(
        "emr.Invoice", on_delete=models.PROTECT, related_name="+"
    )
    amount = rupees()
    provider = models.CharField(max_length=20)
    # Made with the company's test keys: no real money.
    is_test = models.BooleanField(default=True)
    # Our own number for it, which the company knows it by.
    link_id = models.CharField(max_length=50, unique=True)
    url = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=10, default=NEW, db_index=True)
    expires_at = models.DateTimeField()
    by_patient = models.BooleanField(default=False)
    checked_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    provider_payment = models.CharField(max_length=100, blank=True, default="")
    payment = models.OneToOneField(
        "emr.PaymentReconciliation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # The bill was already paid another way, so this money is an advance to give back.
    is_extra = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_payment"],
                condition=~Q(provider_payment=""),
                name="books_online_payment_once",
            )
        ]

    def __str__(self):
        return f"online payment {self.link_id}"
