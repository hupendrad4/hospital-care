from care.utils.sms import send_text_message
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from care_opd import sms

SAMPLES = {
    "login": ("12345",),
    "reset": ("12345",),
    "booked": ("Test hospital", "01 Jan 10:30 AM", "Dr Test"),
    "cancelled": ("Test hospital", "01 Jan 10:30 AM", "Dr Test"),
    "reminder": ("Test hospital", "01 Jan 10:30 AM", "Dr Test"),
}


class Command(BaseCommand):
    help = "Send one test SMS of every kind that is set up, to your own phone"

    def add_arguments(self, parser):
        parser.add_argument("phone")

    def handle(self, *args, phone, **options):
        if not settings.USE_SMS:
            raise CommandError("USE_SMS is False. Set it to True first.")
        failed = False
        for kind, values in SAMPLES.items():
            if not sms.ready(kind):
                self.stdout.write(f"{kind}: not set up, left out")
                continue
            try:
                send_text_message(sms.content(kind, *values), recipients=[phone])
                self.stdout.write(f"{kind}: accepted by the SMS service")
            except sms.SmsError as error:
                failed = True
                self.stdout.write(f"{kind}: {error}")
        if failed:
            raise CommandError("Not every SMS was accepted")
