from celery import current_app, shared_task
from celery.schedules import crontab

from care_books import gateway


@shared_task(ignore_result=True)
def watch_online_payments():
    gateway.watch()


@current_app.on_after_finalize.connect
def setup_periodic_tasks(sender, **kwargs):
    sender.add_periodic_task(
        crontab(minute="*/2"), watch_online_payments.s(), name="books_online_payments"
    )
