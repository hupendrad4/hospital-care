from care.security.authorization.base import AuthorizationHandler

from care_books.permissions import BooksPermissions


class BooksAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_books(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_books_in_facility(self, user, facility):
        return self.check_books(user, facility, BooksPermissions.can_view_books)

    def can_enter_books_expense_in_facility(self, user, facility):
        return self.check_books(
            user, facility, BooksPermissions.can_enter_books_expense
        )

    def can_approve_books_expense_in_facility(self, user, facility):
        return self.check_books(
            user, facility, BooksPermissions.can_approve_books_expense
        )

    def can_close_books_cash_day_in_facility(self, user, facility):
        return self.check_books(
            user, facility, BooksPermissions.can_close_books_cash_day
        )

    def can_manage_books_in_facility(self, user, facility):
        return self.check_books(user, facility, BooksPermissions.can_manage_books)
