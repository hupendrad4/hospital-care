from care.emr.models import EMRBaseModel
from django.db import models
from django.db.models import Q

ONLY_LIVE = Q(deleted=False)


def staff(**extra):
    return models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", **extra
    )


def hospital():
    return models.ForeignKey(
        "facility.Facility", on_delete=models.PROTECT, related_name="+"
    )


class PayrollSettings(EMRBaseModel):
    """One row per hospital. Changes to a month's pay lock it, so they happen in turn."""

    facility = hospital()
    # How long before a shift "I have arrived" can be pressed.
    early_minutes = models.PositiveSmallIntegerField(default=60)
    # Arriving or leaving within this many minutes is still on time.
    grace_minutes = models.PositiveSmallIntegerField(default=10)
    # See `StatutorySpec`. The month each legal deduction starts in, and numbers.
    statutory = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility"], condition=ONLY_LIVE, name="payroll_settings_once"
            )
        ]

    def __str__(self):
        return f"settings {self.external_id}"


class Attendance(EMRBaseModel):
    """What happened on one shift. No row means "not marked", which is never a guess.

    `history["changes"]` keeps every step: who, when, what and why.
    """

    WORKED, HALF, ABSENT = "worked", "half", "absent"

    duty = models.ForeignKey(
        "care_shifts.Duty", on_delete=models.PROTECT, related_name="+"
    )
    outcome = models.CharField(max_length=10, default=WORKED)
    late = models.BooleanField(default=False)
    left_early = models.BooleanField(default=False)
    # Only from the person's own button.
    arrived_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    # Empty until a manager marks or corrects it.
    marked_by = staff(null=True, blank=True)
    marked_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["duty"], condition=ONLY_LIVE, name="payroll_attendance_once"
            )
        ]

    def __str__(self):
        return f"attendance {self.external_id}"


class LeaveAllowance(EMRBaseModel):
    """Days per year of one kind of leave, from `year` on until a newer row."""

    facility = hospital()
    # Empty for the hospital's default.
    user = staff(null=True, blank=True)
    kind = models.CharField(max_length=20)
    year = models.PositiveSmallIntegerField()
    # Empty: no limit set or, for a person, back to the hospital's default.
    days = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "user", "kind", "year"],
                condition=ONLY_LIVE,
                nulls_distinct=False,
                name="payroll_allowance_once",
            )
        ]

    def __str__(self):
        return f"allowance {self.external_id}"


class Salary(EMRBaseModel):
    """Monthly salary from a date until the next row. Zero means pay has stopped."""

    facility = hospital()
    user = staff()
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    start = models.DateField()
    # The basic part with dearness allowance. Empty: the hospital's usual part.
    basic_percent = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "user", "start"],
                condition=ONLY_LIVE,
                name="payroll_salary_once",
            ),
            models.CheckConstraint(
                condition=Q(amount__gte=0), name="payroll_salary_not_negative"
            ),
        ]

    def __str__(self):
        return f"salary {self.external_id}"


class PayLine(EMRBaseModel):
    """An addition or deduction the hospital names and sets.

    PF, ESI, professional tax and income tax are built in: see statutory.py.
    """

    ADD, DEDUCT = "add", "deduct"

    facility = hospital()
    name = models.CharField(max_length=60)
    direction = models.CharField(max_length=10)
    # Percent of the salary left after unpaid days; otherwise a fixed amount.
    is_percent = models.BooleanField(default=False)
    value = models.DecimalField(max_digits=12, decimal_places=3)
    for_everyone = models.BooleanField(default=False)
    # Only for additions. Travel costs paid back are not income.
    is_taxable = models.BooleanField(default=True)
    # Counts like basic pay, for PF and ESI.
    is_wages = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "name"],
                condition=ONLY_LIVE,
                name="payroll_line_name_once",
            )
        ]

    def __str__(self):
        return self.name


class PersonLine(EMRBaseModel):
    """Where one person differs from the line's own setting."""

    line = models.ForeignKey(PayLine, on_delete=models.PROTECT, related_name="+")
    user = staff()
    applies = models.BooleanField(default=True)
    value = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["line", "user"],
                condition=ONLY_LIVE,
                name="payroll_person_line_once",
            )
        ]

    def __str__(self):
        return f"person line {self.external_id}"


class Adjustment(EMRBaseModel):
    """A one-off addition or deduction in one month. `month` is its first day."""

    facility = hospital()
    user = staff()
    month = models.DateField()
    direction = models.CharField(max_length=10)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200)
    is_taxable = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="payroll_adjustment_above_zero"
            )
        ]

    def __str__(self):
        return f"adjustment {self.external_id}"


class PayRun(EMRBaseModel):
    """A finalised month. Reopening ends this row; finalising again makes a new one."""

    facility = hospital()
    month = models.DateField()
    finalised_by = staff(null=True, blank=True)
    finalised_at = models.DateTimeField()
    # Shifts nobody had marked, paid as worked because someone agreed to it.
    accepted_unmarked = models.PositiveIntegerField(default=0)
    accepted_note = models.CharField(max_length=500, blank=True, default="")
    reopened_by = staff(null=True, blank=True)
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "month"],
                condition=Q(deleted=False, reopened_at__isnull=True),
                name="payroll_month_final_once",
            )
        ]

    def __str__(self):
        return f"pay run {self.external_id}"


class Payslip(EMRBaseModel):
    """What one person was due. `data` is a copy and is never worked out again."""

    run = models.ForeignKey(PayRun, on_delete=models.PROTECT, related_name="slips")
    user = staff()
    net = models.DecimalField(max_digits=12, decimal_places=2)
    data = models.JSONField()
    # A record only. No money is moved.
    paid_on = models.DateField(null=True, blank=True)
    paid_method = models.CharField(max_length=20, blank=True, default="")
    paid_by = staff(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["run", "user"],
                condition=ONLY_LIVE,
                name="payroll_one_slip_each",
            ),
            models.CheckConstraint(
                condition=Q(net__gte=0), name="payroll_net_not_negative"
            ),
        ]

    def __str__(self):
        return f"payslip {self.external_id}"


class RateRow(EMRBaseModel):
    """A hospital's own rates from a date on, instead of the built-in ones."""

    facility = hospital()
    # "pf", "esi" or "pt".
    kind = models.CharField(max_length=10)
    start = models.DateField()
    data = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "kind", "start"],
                condition=ONLY_LIVE,
                name="payroll_rate_once",
            )
        ]

    def __str__(self):
        return f"rate {self.external_id}"


class StaffDetails(EMRBaseModel):
    """What the law and the bank need to know about one person.

    Private: only for those who manage pay, and hidden in the audit log (apps.py).
    `history["changes"]` says which fields changed, never what was in them.
    """

    PRIVATE = ("pan", "uan", "esi_number", "bank_account", "ifsc", "bank_holder")

    facility = hospital()
    user = staff()
    pf = models.BooleanField(default=True)
    # The pension scheme. Not everyone in the fund is in it.
    pension = models.BooleanField(default=True)
    pf_full = models.BooleanField(default=False)
    esi_disabled = models.BooleanField(default=False)
    age_group = models.CharField(max_length=10, default="under_60")
    pan = models.CharField(max_length=10, blank=True, default="")
    uan = models.CharField(max_length=12, blank=True, default="")
    esi_number = models.CharField(max_length=17, blank=True, default="")
    bank_account = models.CharField(max_length=18, blank=True, default="")
    ifsc = models.CharField(max_length=11, blank=True, default="")
    bank_holder = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "user"],
                condition=ONLY_LIVE,
                name="payroll_details_once",
            )
        ]

    def __str__(self):
        return f"details {self.external_id}"


class TaxYear(EMRBaseModel):
    """One person's income tax facts from April of `year` to the next March."""

    facility = hospital()
    user = staff()
    year = models.PositiveSmallIntegerField()
    regime = models.CharField(max_length=3, default="new")
    # Only the old rules use these two.
    section_80c = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    other_deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Pay and tax from another employer this year.
    other_income = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    other_tds = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Paid by this hospital this year before this program did, to the end of a month.
    before_until = models.DateField(null=True, blank=True)
    before_income = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    before_tds = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # The accountant's own amount for each month, instead of the calculation.
    fixed_tds = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "user", "year"],
                condition=ONLY_LIVE,
                name="payroll_tax_year_once",
            )
        ]

    def __str__(self):
        return f"tax year {self.external_id}"
