from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.exceptions import Throttled

from care.emr.utils.mfa import check_mfa_ip_rate_limit, check_mfa_user_rate_limit


@override_settings(DISABLE_RATELIMIT=False)
class MFARateLimitTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def request(self, **extra):
        request = RequestFactory().post("/", **extra)
        request.data = {}
        return request

    def test_a_hospital_behind_one_address_can_sign_in(self):
        for user in range(30):
            check_mfa_ip_rate_limit(self.request())
            check_mfa_user_rate_limit(self.request(), f"user-{user}")

    def test_one_person_is_stopped(self):
        with self.assertRaises(Throttled):
            for _ in range(10):
                check_mfa_user_rate_limit(self.request(), "user")

    @override_settings(RATELIMIT_IP_META_KEY="HTTP_X_REAL_IP")
    def test_a_flood_from_one_address_does_not_stop_another(self):
        with self.assertRaises(Throttled):
            for _ in range(110):
                check_mfa_ip_rate_limit(self.request(HTTP_X_REAL_IP="203.0.113.1"))
        check_mfa_ip_rate_limit(self.request(HTTP_X_REAL_IP="203.0.113.2"))
