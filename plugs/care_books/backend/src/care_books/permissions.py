import enum

from care.security.permissions.constants import Permission, PermissionContext
from care.security.roles.role import (
    ADMIN_ROLE,
    ADMINISTRATOR,
    FACILITY_ADMIN_ROLE,
)

ADMINS = [ADMIN_ROLE, FACILITY_ADMIN_ROLE, ADMINISTRATOR]


class BooksPermissions(enum.Enum):
    can_view_books = Permission(
        "Can see the hospital's accounts",
        "Income, expenses, the cash book and the accountant's file",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_enter_books_expense = Permission(
        "Can enter expenses, suppliers and supplier payments",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_approve_books_expense = Permission(
        "Can approve large expenses",
        "Nobody can approve an expense they entered or changed",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_close_books_cash_day = Permission(
        "Can count the cash and close the day",
        "Also money taken to or from the bank. A second person must confirm the count",
        PermissionContext.FACILITY,
        ADMINS,
    )
    can_manage_books = Permission(
        "Can change the accounts settings and reopen a closed day",
        "",
        PermissionContext.FACILITY,
        ADMINS,
    )
