"""Create the hospital roles, or put back anything missing from them. Safe to repeat."""

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from care.security.models import PermissionModel, RoleModel, RolePermission
from care.security.models.role import (
    ROLE_PERMISSION_SK_CACHE_KEY,
    ROLE_PERMISSIONS_CACHE_KEY,
)
from care.security.roles.role import RoleContext
from care_hospital_roles.roles import ROLES


class Command(BaseCommand):
    help = "Create or repair the job-specific hospital roles. Run after sync_permissions_roles."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Also remove permissions an administrator added to these roles.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        needed = {slug for role in ROLES for slug in role.permissions}
        found = {p.slug: p for p in PermissionModel.objects.filter(slug__in=needed)}
        if missing := sorted(needed - found.keys()):
            msg = (
                f"CARE does not know these permissions: {', '.join(missing)}. Check that every "
                "plug is loaded and run sync_permissions_roles first. Nothing was changed."
            )
            raise CommandError(msg)
        for spec in ROLES:
            self.apply(spec, found, reset=options["reset"])

    def apply(self, spec, found, *, reset):
        role = RoleModel.objects.filter(name__iexact=spec.name).first()
        if role and role.is_system:
            msg = f"CARE already has a built-in role named {spec.name}. Nothing was changed."
            raise CommandError(msg)
        created = role is None
        role = role or RoleModel(name=spec.name)
        role.description = spec.description
        role.is_system = False
        role.contexts = [RoleContext.FACILITY.value]
        role.save()

        links = RolePermission.objects.filter(role=role)
        current = set(links.values_list("permission__slug", flat=True))
        added = sorted(spec.permissions - current)
        for slug in added:
            RolePermission.objects.create(role=role, permission=found[slug])
        extra = sorted(current - spec.permissions)
        if reset and extra:
            links.filter(permission__slug__in=extra).delete()
        for key in (ROLE_PERMISSIONS_CACHE_KEY, ROLE_PERMISSION_SK_CACHE_KEY):
            cache.delete(key.format(role.id))

        note = f"{len(added)} added"
        if extra:
            note += f", {len(extra)} extra {'removed' if reset else 'kept'}: {', '.join(extra)}"
        self.stdout.write(f"{spec.name}: {'created' if created else 'checked'}, {note}")
