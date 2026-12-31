from care.emr.models.patient import Patient
from care.users.models import User
from config.auth_views import TokenObtainPairSerializer
from config.patient_otp_token import PatientToken
from config.ratelimit import ratelimit
from rest_framework.exceptions import NotFound, Throttled
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

# Only these made-up people. The account that can do everything ("admin") must stay out of this list.
STAFF = {
    # Facility Admin: may also change rates, wards, beds, medicines and staff.
    "admin": "care-fac-admin",
    "doctor": "care-doctor",
    "nurse": "care-nurse",
    "reception": "care-reception",
    "billing": "care-billing",
    "pharmacy": "care-pharmacy",
    "lab": "care-lab",
    "store": "care-store",
    "accounts": "care-accounts",
    "payroll": "care-payroll",
    "insurance": "care-insurance",
    "kitchen": "care-kitchen",
    "ambulance": "care-ambulance",
    "blood_bank": "care-blood",
    "duty": "care-duty",
}
# From the range of numbers that is never given to a real person.
PATIENT_PHONE = "+447700900088"


class SignInView(APIView):
    """Signs in as one of the demo's people by role. Asks for no password."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def post(self, request):
        if ratelimit(request, "demo-sign-in", ["ip"], "60/10m"):
            raise Throttled(detail="Too many tries. Wait a few minutes.")
        role = request.data.get("demo_role")
        if role == "patient":
            if not Patient.objects.filter(phone_number=PATIENT_PHONE).exists():
                raise NotFound
            token = PatientToken()
            token["phone_number"] = PATIENT_PHONE
            return Response({"access": str(token), "phone_number": PATIENT_PHONE})
        user = User.objects.filter(
            username=STAFF.get(str(role)), is_active=True, is_superuser=False
        ).first()
        if not user:
            raise NotFound
        refresh = TokenObtainPairSerializer.get_token(user)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh)})
