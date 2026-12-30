from django.core.management.base import BaseCommand, CommandError

from hospitals.models import Change, Hospital


class Command(BaseCommand):
    help = "Print a new connection code for a hospital, to pass on to its server."

    def add_arguments(self, parser):
        parser.add_argument("name")

    def handle(self, *args, **options):
        found = Hospital.objects.filter(name=options["name"])
        if len(found) != 1:
            msg = f"{len(found)} hospitals have this name"
            raise CommandError(msg)
        hospital = found[0]
        code = hospital.connect()
        hospital.save()
        Change.objects.create(
            hospital=hospital, who="Server", text="Made a new connection code"
        )
        self.stdout.write(code)
