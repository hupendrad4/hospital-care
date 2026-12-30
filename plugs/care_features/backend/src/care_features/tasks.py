from celery import current_app, shared_task
from celery.schedules import crontab

from care_features import features


@shared_task(ignore_result=True)
def fetch_plan():
    features.fetch()


@current_app.on_after_finalize.connect
def setup_periodic_tasks(sender, **kwargs):
    # A minute later there is a newer question, so one that waited is dropped.
    sender.add_periodic_task(
        crontab(minute="*"), fetch_plan.s(), name="features_plan", expires=50
    )
