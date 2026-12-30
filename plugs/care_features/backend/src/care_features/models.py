from django.db import models


class Plan(models.Model):
    """The last list the provider sent, exactly as it was signed. One row at most."""

    body = models.TextField(blank=True, default="")
    signature = models.TextField(blank=True, default="")
    serial = models.BigIntegerField(default=0)
    # When the provider last answered, and what was wrong if it did not.
    checked_at = models.DateTimeField(null=True, blank=True)
    problem = models.CharField(max_length=200, blank=True, default="")
    # Parts the hospital's administrator asked for, sent with the next check.
    asked = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"Plan {self.serial}"
