import datetime
import re
from decimal import Decimal
from typing import Annotated, Literal

from django.utils.timezone import localdate
from pydantic import UUID4, BaseModel, ConfigDict, Field, StringConstraints
from pydantic import field_validator, model_validator

# What an expense category can pay instead of being a cost. Names are in ledger.py.
PAYS = (
    "equipment",
    "salaries_due",
    "pf_due",
    "esi_due",
    "pt_due",
    "tds_due",
    "staff_due",
    "gst_out",
)
A_YEAR = datetime.timedelta(days=366)
# Rule 10 of the CGST Rules, 2017: two characters for the State, ten for the PAN or the
# number of a tax deductor or collector, two for the entity and one check character.
# https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter3/rule10_v1.00.html
# This only checks the shape. It does not say the number exists.
GSTIN = re.compile(r"[0-9]{2}[0-9A-Z]{13}")
# Notes and coins of a rupee or more: https://www.rbi.org.in/commonman/Upload/English/FAQs/PDFs/INDIANCURRENCY15042025.pdf
# 50 paise coins, 2000 rupee notes and anything else go into "other".
NOTES = ("500", "200", "100", "50", "20", "10", "5", "2", "1")

Rupees = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
RupeesOrNone = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


def words(longest, shortest=0):
    return Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=shortest, max_length=longest
        ),
    ]


Text = words(500)
Reason = words(500, 1)
Method = Literal["cash", "bank", "card", "upi"]


def not_future(day):
    if day > localdate():
        raise ValueError("The date is in the future")
    if localdate() - day > 2 * A_YEAR:
        raise ValueError("The date is more than two years ago")
    return day


class DatesSpec(BaseModel):
    first: datetime.date = Field(default_factory=lambda: localdate().replace(day=1))
    last: datetime.date = Field(default_factory=localdate)

    @model_validator(mode="after")
    def check_order(self):
        if self.first > self.last:
            raise ValueError("The first day must not be after the last day")
        if self.last - self.first >= A_YEAR:
            raise ValueError("Choose at most one year")
        return self


class ExpenseSpec(BaseModel):
    date: datetime.date
    category: UUID4
    supplier: UUID4 | None = None
    amount: Rupees
    tax_amount: RupeesOrNone | None = None
    bill_number: words(60) = ""
    due_date: datetime.date | None = None
    note: Text = ""
    # The person has seen that this supplier's bill number is already here.
    duplicate_ok: bool = False

    _date = field_validator("date")(not_future)

    @model_validator(mode="after")
    def check(self):
        if self.tax_amount is not None and self.tax_amount > self.amount:
            raise ValueError("The tax cannot be more than the whole amount")
        if self.due_date and self.due_date < self.date:
            raise ValueError("The due date is before the bill date")
        return self


class NewExpenseSpec(ExpenseSpec):
    # None: not paid yet.
    method: Method | None = None
    paid_on: datetime.date | None = None
    reference: words(100) = ""

    @field_validator("paid_on")
    @classmethod
    def check_paid_on(cls, value):
        return value and not_future(value)


class ExpenseChangeSpec(ExpenseSpec):
    version: int
    reason: Reason


class PaymentSpec(BaseModel):
    amount: Rupees
    method: Method
    date: datetime.date = Field(default_factory=localdate)
    reference: words(100) = ""

    _date = field_validator("date")(not_future)


class DecisionSpec(BaseModel):
    approve: bool
    version: int
    reason: Text = ""

    @model_validator(mode="after")
    def check(self):
        if not self.approve and not self.reason:
            raise ValueError("Say why the expense is refused")
        return self


class ReasonSpec(BaseModel):
    reason: Reason


class BankMoveSpec(BaseModel):
    kind: Literal["to_bank", "from_bank"]
    amount: Rupees
    date: datetime.date = Field(default_factory=localdate)
    reference: words(100) = ""

    _date = field_validator("date")(not_future)


class CountSpec(BaseModel):
    last: datetime.date
    # What the person saw, so they never explain a difference that has changed.
    expected: Decimal
    # Either notes and coins, or only the total.
    notes: dict[Literal[NOTES], Annotated[int, Field(ge=0, le=100_000)]] | None = None
    other: RupeesOrNone = Decimal(0)
    total: RupeesOrNone | None = None
    explanation: Text = ""

    @model_validator(mode="after")
    def check(self):
        if (self.notes is None) == (self.total is None):
            raise ValueError("Enter the notes and coins, or only the total")
        return self

    @property
    def counted(self):
        if self.notes is None:
            return self.total
        return self.other + sum(int(note) * n for note, n in self.notes.items())


class CategorySpec(BaseModel):
    name: words(60, 1)
    # Left out by an older screen: these then stay as they are.
    posts_to: Literal[("", *PAYS)] | None = None
    gst_credit: Literal["none", "shared", "full"] | None = None


class SupplierSpec(BaseModel):
    name: words(120, 1)
    phone: words(20) = ""
    gstin: words(20) = ""

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value):
        if value and not re.fullmatch(r"\+?[0-9][0-9 \-]{4,18}", value):
            raise ValueError("Enter only the digits of the phone number")
        return value

    @field_validator("gstin")
    @classmethod
    def check_number(cls, value):
        return check_gstin(value)


class SettingsSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_limit: RupeesOrNone | None
    cash_start: datetime.date | None
    opening_cash: RupeesOrNone = Decimal(0)
    # Left out by an older screen: the hospital's UPI ID then stays as it is.
    upi_id: str | None = Field(default=None, max_length=100)
    upi_name: str | None = Field(default=None, max_length=60)

    @field_validator("upi_id")
    @classmethod
    def check_upi(cls, value):
        value = value and value.strip()
        if value and not re.fullmatch(
            r"[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9]+", value
        ):
            msg = "This is not a UPI ID. It looks like name@bank"
            raise ValueError(msg)
        return value

    @field_validator("upi_name")
    @classmethod
    def trim_name(cls, value):
        return value and value.strip()

    @field_validator("cash_start")
    @classmethod
    def check_start(cls, value):
        return value and not_future(value)


def check_gstin(value):
    value = value.replace(" ", "").upper()
    if value and not GSTIN.fullmatch(value):
        raise ValueError("A GSTIN has 15 letters and digits and starts with two digits")
    return value


class GstSettingsSpec(BaseModel):
    gstin: words(20) = ""

    _gstin = field_validator("gstin")(check_gstin)


class GstItemsSpec(BaseModel):
    ids: list[UUID4] = Field(min_length=1, max_length=500)
    treatment: Literal["taxed", "exempt", "nil"]
    rate: Decimal = Field(Decimal(0), ge=0, le=40, max_digits=5, decimal_places=2)
    # None: each keeps the code it has.
    code: words(8) | None = None
    # No tax for admitted patients: it is part of their treatment.
    not_admitted: bool = False
    # The patient pays the same as before, with the tax inside.
    same_total: bool = False

    @model_validator(mode="after")
    def check(self):
        if (self.treatment == "taxed") != (self.rate > 0):
            raise ValueError("Something taxed needs a rate, and nothing else has one")
        if self.code and not re.fullmatch(r"[0-9]{4,8}", self.code):
            raise ValueError("An HSN or SAC code has 4 to 8 digits")
        return self


class MonthSpec(BaseModel):
    month: str = Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")

    @property
    def first(self):
        return datetime.date.fromisoformat(f"{self.month}-01")


class ReopenMonthSpec(MonthSpec):
    reason: Reason


class AccountSpec(BaseModel):
    name: words(60, 1)
    group: Literal["asset", "liability", "capital", "income", "expense"]


class LineSpec(BaseModel):
    account: words(60, 1)
    debit: RupeesOrNone = Decimal(0)
    credit: RupeesOrNone = Decimal(0)

    @model_validator(mode="after")
    def check(self):
        if bool(self.debit) == bool(self.credit):
            raise ValueError("Each line has one amount, as debit or as credit")
        return self


class EntrySpec(BaseModel):
    date: datetime.date
    note: Reason
    lines: list[LineSpec] = Field(min_length=2, max_length=40)

    _date = field_validator("date")(not_future)

    @model_validator(mode="after")
    def check(self):
        if sum(x.debit for x in self.lines) != sum(x.credit for x in self.lines):
            raise ValueError("Debit and credit must be the same in total")
        names = [line.account for line in self.lines]
        if len(set(names)) != len(names):
            raise ValueError("Use each account once")
        return self
