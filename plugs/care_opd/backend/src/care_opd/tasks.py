from celery import current_app, shared_task
from celery.schedules import crontab

from care_opd import messages


@shared_task(ignore_result=True)
def send_message(pk):
    messages.send(pk)


@shared_task(ignore_result=True)
def send_waiting_messages():
    messages.send_waiting()


@shared_task(ignore_result=True)
def remind_patients():
    messages.remind()


@current_app.on_after_finalize.connect
def setup_periodic_tasks(sender, **kwargs):
    sender.add_periodic_task(
        crontab(minute="*/10"), send_waiting_messages.s(), name="opd_waiting_messages"
    )
    sender.add_periodic_task(
        crontab(hour="18", minute="0"), remind_patients.s(), name="opd_reminders"
    )
