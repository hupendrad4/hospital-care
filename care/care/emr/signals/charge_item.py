from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from care.emr.models.charge_item import ChargeItem
from care.emr.resources.account.sync_items import rebalance_account_task
from care.utils.lock import ObjectLocked

RETRY_AFTER_SECONDS = 5


def refresh_account_totals(account_id):
    try:
        rebalance_account_task(account_id)
    except ObjectLocked:
        # The charge is already saved, so do not fail the request over the total.
        rebalance_account_task.apply_async((account_id,), countdown=RETRY_AFTER_SECONDS)


@receiver(post_save, sender=ChargeItem)
def update_account_on_charge_change(sender, instance, **kwargs):
    """Charges are saved from many places; keep the account's unbilled total right."""
    account_id = instance.account_id
    transaction.on_commit(lambda: refresh_account_totals(account_id), robust=True)
