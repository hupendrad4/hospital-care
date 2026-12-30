from celery import current_app, shared_task
from celery.schedules import crontab

from care_beds.billing import charge_everyone


@shared_task
def charge_bed_days():
    return charge_everyone()


@current_app.on_after_finalize.connect
def setup_bed_charges(sender, **kwargs):
    # Every hour, not only at midnight: repeating is harmless, and a server that
    # was off at midnight still catches up.
    sender.add_periodic_task(
        crontab(minute="5"), charge_bed_days.s(), name="care_beds_charge_bed_days"
    )
