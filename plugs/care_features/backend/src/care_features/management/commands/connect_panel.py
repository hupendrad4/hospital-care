from care.emr.models import Encounter
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from care_features import features
from care_features.catalogue import PARTS
from care_features.models import Plan
from care_features.signals import INPATIENT


class Command(BaseCommand):
    help = "Ask the provider's panel for this hospital's parts now, and say what came."

    def handle(self, *args, **options):
        if not settings.FEATURES_CODE:
            self.stdout.write("Not connected to a panel. Every part is on.")
            return
        features.fetch()
        problem = Plan.objects.get(pk=1).problem
        if problem and not features.current():
            raise CommandError(problem)
        if problem:
            self.stdout.write(f"{problem}. The last plan stays in use.")
        off = features.off()
        names = [part.name for key, part in PARTS.items() if key not in off]
        self.stdout.write(f"Switched on: {', '.join(names) or 'only the basic parts'}")
        staying = Encounter.objects.filter(
            encounter_class__in=INPATIENT, status__in=("in_progress", "on_hold")
        ).count()
        if "beds" in off and staying:
            self.stdout.write(f"Note: {staying} patients are still admitted.")
