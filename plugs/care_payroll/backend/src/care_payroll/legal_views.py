"""Settings for PF, ESI, professional tax and income tax, and each person's details."""

import datetime
import re
from decimal import Decimal
from typing import Literal

from care.utils.time_util import care_now
from care_shifts.roster import Conflict, person
from django.db import transaction
from django.utils.timezone import localdate
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from care_payroll import statutory as law
from care_payroll.legal import ITEMS, USUAL_BASIC, rate_rows
from care_payroll.models import PayLine, RateRow, StaffDetails, TaxYear
from care_payroll.payroll import lock_payroll, pay_people, settings_for
from care_payroll.views import PayrollViewSet, YearSpec

MONTH = r"^(|20\d\d-(0[1-9]|1[0-2]))$"
# Lines a hospital may have made itself before these were built in.
LIKE = {
    "pf": r"\b(e?pf|provident)\b",
    "esi": r"\besic?\b|state insurance",
    "pt": r"\bpt\b|prof\w*\.? tax",
    "tds": r"\btds\b|income tax",
}
Share = Field(ge=0, le=100, max_digits=6, decimal_places=3)
Amount = Field(ge=0, max_digits=12, decimal_places=2)


class LegalSpec(BaseModel):
    """Empty means off. Otherwise the first month it is taken, as 2026-12."""

    pf: str = Field("", pattern=MONTH)
    esi: str = Field("", pattern=MONTH)
    pt: str = Field("", pattern=MONTH)
    tds: str = Field("", pattern=MONTH)
    basic_percent: Decimal = Field(Decimal(50), gt=0, le=100, decimal_places=2)
    state: Literal["", "MH"] = ""
    pf_code: str = Field("", max_length=30)
    esi_code: str = Field("", max_length=30)
    pt_number: str = Field("", max_length=30)
    tan: str = Field("", max_length=10)
    # "We have looked at our own lines with such names."
    lines_checked: bool = False

    @model_validator(mode="after")
    def check(self):
        if self.tds and self.tds < f"{law.FIRST_TAX_YEAR}-04":
            raise ValueError("Income tax can start from April 2025")
        if self.tan and not re.fullmatch(r"[A-Z]{4}\d{5}[A-Z]", self.tan):
            raise ValueError("A TAN looks like ABCD12345E")
        return self


class RateData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PfRates(RateData):
    ceiling: Decimal = Amount
    employee: Decimal = Share
    employer: Decimal = Share
    pension: Decimal = Share
    insurance: Decimal = Share
    admin: Decimal = Share
    admin_least: Decimal = Amount

    @model_validator(mode="after")
    def check(self):
        if self.pension > self.employer:
            raise ValueError("The pension part is inside the hospital's share")
        return self


class EsiRates(RateData):
    ceiling: Decimal = Amount
    ceiling_disabled: Decimal = Amount
    employee: Decimal = Share
    employer: Decimal = Share
    free_daily: Decimal = Amount


class Slab(RateData):
    who: Literal["all", "men", "women"]
    up_to: Decimal | None = Field(None, gt=0, max_digits=12, decimal_places=2)
    amount: Decimal = Amount
    special: Decimal = Amount


class PtRates(RateData):
    special_month: int | None = Field(None, ge=1, le=12)
    slabs: list[Slab] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def check(self):
        for who in {slab.who for slab in self.slabs}:
            limits = [slab.up_to for slab in self.slabs if slab.who == who]
            if limits.count(None) != 1 or len(set(limits)) != len(limits):
                raise ValueError("Each group needs one last row without an upper limit")
        groups = {slab.who for slab in self.slabs}
        if groups not in ({"all"}, {"men", "women"}):
            raise ValueError("Use one list for all, or one for men and one for women")
        return self


RATES = {"pf": PfRates, "esi": EsiRates, "pt": PtRates}


class RateSpec(BaseModel):
    kind: Literal["pf", "esi", "pt"]
    start: datetime.date
    data: dict


NUMBERS = {
    "pan": (r"[A-Z]{5}\d{4}[A-Z]", "A PAN looks like ABCDE1234F"),
    "uan": (r"\d{12}", "A UAN has 12 digits"),
    "esi_number": (r"\d{10}|\d{17}", "An ESI number has 10 digits"),
    "bank_account": (r"\d{6,18}", "A bank account number has 6 to 18 digits"),
    "ifsc": (r"[A-Z]{4}0[A-Z0-9]{6}", "An IFSC looks like ABCD0123456"),
}


class DetailsSpec(BaseModel):
    pf: bool = True
    pension: bool = True
    pf_full: bool = False
    esi_disabled: bool = False
    age_group: Literal["under_60", "60_to_79", "80_up"] = "under_60"
    pan: str = Field("", max_length=20)
    uan: str = Field("", max_length=30)
    esi_number: str = Field("", max_length=30)
    bank_account: str = Field("", max_length=30)
    ifsc: str = Field("", max_length=20)
    bank_holder: str = Field("", max_length=100)

    @field_validator(*NUMBERS)
    @classmethod
    def check_number(cls, value, info):
        value = re.sub(r"[\s-]", "", value).upper()
        pattern, message = NUMBERS[info.field_name]
        if value and not re.fullmatch(pattern, value):
            raise ValueError(message)
        return value

    @field_validator("bank_holder")
    @classmethod
    def tidy(cls, value):
        return value.strip()


class TaxYearSpec(YearSpec):
    regime: Literal["new", "old"] = "new"
    section_80c: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    other_deductions: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    other_income: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    other_tds: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    before_until: str = Field("", pattern=MONTH)
    before_income: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    before_tds: Decimal = Field(Decimal(0), ge=0, max_digits=12, decimal_places=2)
    fixed_tds: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=2)

    @property
    def until(self):
        return (
            datetime.date.fromisoformat(f"{self.before_until}-01")
            if self.before_until
            else None
        )

    @model_validator(mode="after")
    def check(self):
        first = datetime.date(self.year, 4, 1)
        if self.until and not first <= self.until < first.replace(year=self.year + 1):
            raise ValueError("Choose a month of this tax year, April to March")
        if not self.until and (self.before_income or self.before_tds):
            raise ValueError("Say up to which month these amounts are")
        return self


def written(data):
    return data.model_dump(mode="json")


def similar_lines(facility):
    """{item: names of the hospital's own lines that may take the same money}"""
    names = PayLine.objects.filter(facility=facility, direction="deduct").values_list(
        "name", flat=True
    )
    found = {
        item: [name for name in names if re.search(pattern, name, re.IGNORECASE)]
        for item, pattern in LIKE.items()
    }
    return {item: names for item, names in found.items() if names}


def record(row, by, what):
    """Who changed what. Only field names: the values may be private."""
    row.history = {
        "changes": [
            *row.history.get("changes", []),
            {
                "at": care_now().isoformat(),
                "by": person(by)["name"],
                "by_id": str(by.external_id),
                "what": what,
            },
        ]
    }
    row.updated_by = by


class LegalViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        self.require_pay()
        settings = settings_for(self.facility)
        now = settings.statutory
        rows = rate_rows(self.facility, now.get("state"))
        own = {
            (row.kind, row.start): str(row.external_id)
            for row in RateRow.objects.filter(facility=self.facility)
        }
        today = localdate()
        return Response(
            {
                "settings": {
                    **{item: now.get(item, "") for item in ITEMS},
                    "basic_percent": now.get("basic_percent", USUAL_BASIC),
                    **{
                        key: now.get(key, "")
                        for key in ("state", "pf_code", "esi_code", "pt_number", "tan")
                    },
                },
                "states": {key: state["name"] for key, state in law.STATES.items()},
                "rates": [
                    {
                        "kind": kind,
                        "start": start,
                        "id": own.get((kind, start))
                        if data is law.row_on(found, start)
                        else None,
                        "now": data is law.row_on(found, today),
                        "data": {
                            key: value
                            for key, value in data.items()
                            if key not in ("name", "from")
                        },
                    }
                    for kind, found in rows.items()
                    for start, data in found
                ],
                "similar": similar_lines(self.facility),
                "tax_checked": law.tax_year(today) <= law.LAST_CHECKED_TAX_YEAR,
                "changes": settings.history.get("changes", [])[:-11:-1]
                if self.may("manage")
                else [],
            }
        )

    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = LegalSpec.model_validate(request.data)
        after = written(data)
        checked = after.pop("lines_checked")
        with transaction.atomic():
            row = lock_payroll(self.facility)
            before = row.statutory
            started = [i for i in ITEMS if after[i] and not before.get(i)]
            similar = similar_lines(self.facility)
            twice = [name for item in started for name in similar.get(item, [])]
            if twice and not checked:
                names = ", ".join(twice)
                message = (
                    f"You already have your own lines for this: {names}. "
                    "Stop using them, or the money is taken twice"
                )
                raise Conflict(message)
            if after["pt"] and not rate_rows(self.facility, after["state"])["pt"]:
                raise ValidationError(
                    "Choose the state for professional tax, or enter its amounts first"
                )
            what = [key for key, value in after.items() if before.get(key) != value]
            if what:
                record(row, request.user, what)
                row.statutory = after
                row.save()
        return Response({})


class RateViewSet(PayrollViewSet):
    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = RateSpec.model_validate(request.data)
        rates = written(RATES[data.kind].model_validate(data.data))
        with transaction.atomic():
            lock_payroll(self.facility)
            RateRow.objects.filter(
                facility=self.facility, kind=data.kind, start=data.start
            ).update(deleted=True, updated_by=request.user, modified_date=care_now())
            RateRow.objects.create(
                facility=self.facility,
                kind=data.kind,
                start=data.start,
                data=rates,
                created_by=request.user,
                updated_by=request.user,
            )
        return Response({})

    def destroy(self, request, *args, **kwargs):
        """Back to the row before it. Final months keep what they used."""
        self.require("manage")
        with transaction.atomic():
            settings = lock_payroll(self.facility)
            row = self.find(
                RateRow.objects.filter(facility=self.facility), kwargs["external_id"]
            )
            row.deleted = True
            row.updated_by = request.user
            row.save(update_fields=["deleted", "updated_by", "modified_date"])
            now = settings.statutory
            if now.get("pt") and not rate_rows(self.facility, now["state"])["pt"]:
                raise ValidationError("Turn off professional tax first")
        return Response({})


class DetailsViewSet(PayrollViewSet):
    """The id in these addresses is the person's."""

    def list(self, request, *args, **kwargs):
        """Who still needs what. Never the numbers themselves."""
        self.require("manage")
        rows = StaffDetails.objects.filter(facility=self.facility).select_related(
            "user"
        )
        return Response(
            {
                "people": {
                    str(row.user.external_id): [
                        key for key in StaffDetails.PRIVATE if getattr(row, key)
                    ]
                    for row in rows
                }
            }
        )

    def retrieve(self, request, *args, **kwargs):
        self.require("manage")
        user = self.find(pay_people(self.facility), kwargs["external_id"])
        self.not_own(user)
        year = YearSpec.model_validate(
            {"year": request.query_params.get("year") or law.tax_year(localdate())}
        ).year
        row = StaffDetails.objects.filter(facility=self.facility, user=user).first()
        facts = TaxYear.objects.filter(
            facility=self.facility, user=user, year=year
        ).first()
        shown = row or StaffDetails()
        tax = facts or TaxYear(year=year)
        return Response(
            {
                "user": person(user),
                "gender": user.gender or "",
                "details": {
                    key: getattr(shown, key) for key in DetailsSpec.model_fields
                },
                "tax": {
                    **{key: getattr(tax, key) for key in TaxYearSpec.model_fields},
                    "before_until": f"{tax.before_until:%Y-%m}"
                    if tax.before_until
                    else "",
                },
                "changes": [
                    change
                    for found in (row, facts)
                    if found
                    for change in found.history.get("changes", [])[:-6:-1]
                ],
            }
        )

    def save_for(self, model, values, **key):
        user = self.find(pay_people(self.facility), self.kwargs["external_id"])
        self.not_own(user)
        with transaction.atomic():
            lock_payroll(self.facility)
            row = model.objects.filter(
                facility=self.facility, user=user, **key
            ).first() or model(
                facility=self.facility,
                user=user,
                created_by=self.request.user,
                **key,
            )
            what = [
                name for name, value in values.items() if getattr(row, name) != value
            ]
            for name, value in values.items():
                setattr(row, name, value)
            if what:
                record(row, self.request.user, what)
            row.save()
        return Response({})

    def update(self, request, *args, **kwargs):
        self.require("manage")
        data = DetailsSpec.model_validate(request.data)
        return self.save_for(StaffDetails, data.model_dump())

    @action(detail=True, methods=["POST"])
    def tax(self, request, *args, **kwargs):
        self.require("manage")
        data = TaxYearSpec.model_validate(request.data)
        values = data.model_dump(exclude={"year"})
        values["before_until"] = data.until
        return self.save_for(TaxYear, values, year=data.year)
