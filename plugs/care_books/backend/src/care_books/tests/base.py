from datetime import datetime, time, timedelta

from care.emr.models import Account, Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from django.utils.timezone import localdate, make_aware
from model_bakery import baker

from care.security.permissions.invoice import InvoicePermissions

from care_books.models import Category, Supplier
from care_books.permissions import BooksPermissions

VIEW, ENTER, APPROVE, CLOSE, MANAGE = (p.name for p in BooksPermissions)
EVERYTHING = [VIEW, ENTER, APPROVE, CLOSE, MANAGE]


def day(ago=0):
    return localdate() - timedelta(days=ago)


def at(date, hour=12, minute=0):
    return make_aware(datetime.combine(date, time.min)) + timedelta(
        hours=hour, minutes=minute
    )


class BooksFixtures:
    def build(self):
        self.facility = self.create_facility(user=self.create_user())
        self.facility.refresh_from_db()
        self.boss = self.member(EVERYTHING)
        self.second = self.member(EVERYTHING)
        self.clerk = self.member([VIEW, ENTER, CLOSE])
        self.biller = self.member([InvoicePermissions.can_read_invoice.name])
        self.nobody = self.member([])
        self.rent = self.category("Rent")
        self.food = self.category("Food")
        self.shop = Supplier.objects.create(facility=self.facility, name="Test Shop")
        self.account = self.new_account()

    def member(self, permissions, facility=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            (facility or self.facility).default_internal_organization,
            user,
            self.create_role_with_permissions(permissions),
        )
        return user

    def category(self, name):
        return Category.objects.create(facility=self.facility, name=name)

    def new_account(self, facility=None):
        return baker.make(
            Account,
            facility=facility or self.facility,
            patient=self.create_patient(name="Private Name", year_of_birth=1980),
        )

    def bill(self, number="INV-7"):
        return baker.make(
            Invoice,
            facility=self.facility,
            account=self.account,
            patient=self.account.patient,
            status="issued",
            total_gross=1000,
            number=number,
            title="Private Name",
        )

    def receive(self, amount, when=None, **kwargs):
        """A payment as CARE stores it."""
        return baker.make(
            PaymentReconciliation,
            **{
                "facility": self.facility,
                "account": self.account,
                "status": "active",
                "outcome": "complete",
                "reconciliation_type": "payment",
                "method": "cash",
                "issuer_type": "patient",
                "amount": amount,
                "payment_datetime": when or at(day()),
                "note": "Private Name",
                **kwargs,
            },
        )

    def url(self, path):
        return f"/api/care_books/facility/{self.facility.external_id}/{path}"

    def send(self, user, method, path, data=None, code=200):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(
            self.url(path), data, **({} if method == "get" else {"format": "json"})
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def body(self, amount=100, **extra):
        return {
            "date": str(day()),
            "category": str(self.rent.external_id),
            "amount": str(amount),
            **extra,
        }

    def spend(self, amount=100, by=None, code=200, **extra):
        return self.send(
            by or self.clerk, "post", "expenses/", self.body(amount, **extra), code
        )

    def act(self, expense, step, by=None, code=200, **data):
        return self.send(
            by or self.clerk, "post", f"expenses/{expense['id']}/{step}/", data, code
        )

    def pay(self, expense, amount, code=200, **extra):
        return self.act(
            expense, "pay", code=code, **{"amount": amount, "method": "bank", **extra}
        )

    def set_up(self, code=200, limit=None, start=None, opening=1000):
        return self.send(
            self.boss,
            "post",
            "config/settings/",
            {
                "approval_limit": limit,
                "cash_start": str(start or day(10)),
                "opening_cash": opening,
            },
            code,
        )

    def cash(self, **params):
        return self.send(self.clerk, "get", "cash/", params)

    def count(self, last=None, total=None, by=None, code=200, **extra):
        last = str(last or day())
        expected = self.cash(last=last).get("open")
        expected = expected["expected"] if expected else 0
        return self.send(
            by or self.clerk,
            "post",
            "cash/count/",
            {
                "last": last,
                "expected": expected,
                "total": expected if total is None else total,
                **extra,
            },
            code,
        )

    def confirm(self, count, by=None, code=200):
        return self.send(
            by or self.boss, "post", f"cash/{count['id']}/confirm/", {}, code
        )

    def close(self, last=None, **kwargs):
        return self.confirm(self.count(last, **kwargs))

    def reopen(self, count, by=None, code=200, reason="Wrong"):
        return self.send(
            by or self.boss,
            "post",
            f"cash/{count['id']}/reopen/",
            {"reason": reason},
            code,
        )
