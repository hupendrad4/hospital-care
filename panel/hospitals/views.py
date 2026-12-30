import json

from care_features.catalogue import PACKAGES, PARTS, complete, package_of, without
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from hospitals.models import Change, Hospital, digest

TRIES, WAIT = 10, 15 * 60


@method_decorator(login_not_required, name="dispatch")
class Login(LoginView):
    """After ten wrong passwords for a name, that name waits a quarter of an hour."""

    template_name = "hospitals/login.html"
    redirect_authenticated_user = True

    def key(self):
        return "login-" + digest(self.request.POST.get("username", "").lower())

    def post(self, request, *args, **kwargs):
        if cache.get(self.key(), 0) >= TRIES:
            form = self.get_form_class()(request)
            text = "Too many wrong passwords. Try again in 15 minutes."
            return render(
                request, self.template_name, {"form": form, "problem": text}, status=429
            )
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        cache.add(self.key(), 0, WAIT)
        cache.incr(self.key())
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self.key())
        return super().form_valid(form)


class HospitalForm(forms.ModelForm):
    package = forms.ChoiceField(
        choices=[(key, name) for key, (name, _) in PACKAGES.items()], initial="clinic"
    )

    class Meta:
        model = Hospital
        fields = ("name", "place")


def names(keys):
    return ", ".join(part.name for key, part in PARTS.items() if key in keys)


def log(hospital, request, text):
    Change.objects.create(
        hospital=hospital, who=request.user.get_username(), text=text[:500]
    )


@require_GET
def hospitals(request):
    rows = list(Hospital.objects.all())
    return render(request, "hospitals/list.html", {"rows": rows, "total": len(PARTS)})


@transaction.atomic
def new(request):
    form = HospitalForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        hospital = form.save(commit=False)
        package, parts = PACKAGES[form.cleaned_data["package"]]
        hospital.put(parts)
        code = hospital.connect()
        hospital.save()
        log(hospital, request, f"Added with the package {package}")
        request.session["code"] = [str(hospital.pk), code]
        return redirect("hospital", pk=hospital.pk)
    packages = [
        (key, name, names(parts), key == form["package"].value())
        for key, (name, parts) in PACKAGES.items()
    ]
    return render(request, "hospitals/new.html", {"form": form, "packages": packages})


def page(request, hospital, code=None):
    on = set(hospital.parts)
    current = package_of(on)
    return render(
        request,
        "hospitals/hospital.html",
        {
            "hospital": hospital,
            "parts": [
                {
                    "key": key,
                    "name": part.name,
                    "about": part.about,
                    "on": key in on,
                    "asked": key in hospital.asked,
                    "needs": names(part.needs),
                }
                for key, part in PARTS.items()
            ],
            "packages": [
                (key, name, len(parts), key == current)
                for key, (name, parts) in PACKAGES.items()
            ],
            "changes": hospital.changes.all()[:50],
            "code": code,
        },
    )


@require_GET
def hospital(request, pk):
    hospital = get_object_or_404(Hospital, pk=pk)
    # A new connection code is shown once, on the first look after it was made.
    kept = request.session.pop("code", None)
    code = kept[1] if kept and kept[0] == str(pk) else None
    return page(request, hospital, code)


def change(request, hospital, parts, text):
    """Save the new list, and say what else came along or went with it."""
    before = set(hospital.parts)
    hospital.put(parts)
    if set(hospital.parts) == before:
        return
    hospital.save()
    log(hospital, request, text)


@require_POST
@transaction.atomic
def set_part(request, pk):
    hospital, key = get_object_or_404(Hospital, pk=pk), request.POST.get("part")
    if key in PARTS:
        before, part = set(hospital.parts), PARTS[key]
        if request.POST.get("on") == "1":
            after, word = complete(before | {key}), "on"
            others, why = after - before - {key}, "it is needed for this"
        else:
            after, word = without(before, key), "off"
            others, why = before - after - {key}, "it cannot work without this"
        text = f"Switched {word}: {part.name}"
        if others:
            text += f". Also {word}: {names(others)}"
            messages.info(request, f"{names(others)} went {word} too, because {why}.")
        change(request, hospital, after, text)
    return redirect("hospital", pk=pk)


@require_POST
@transaction.atomic
def set_package(request, pk):
    hospital = get_object_or_404(Hospital, pk=pk)
    name, parts = PACKAGES.get(request.POST.get("package"), ("", None))
    if parts:
        before = set(hospital.parts)
        text = f"Package {name}"
        if on := parts - before:
            text += f". On: {names(on)}"
        if gone := before - parts:
            text += f". Off: {names(gone)}"
        change(request, hospital, parts, text)
    return redirect("hospital", pk=pk)


@require_POST
@transaction.atomic
def new_code(request, pk):
    hospital = get_object_or_404(Hospital, pk=pk)
    code = hospital.connect()
    hospital.save()
    log(
        hospital, request, "Made a new connection code. The earlier one stopped working"
    )
    request.session["code"] = [str(hospital.pk), code]
    return redirect("hospital", pk=pk)


@csrf_exempt
@login_not_required
@require_POST
def plan(request):
    """A hospital asks what it has, and says which list it uses now."""
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme != "Bearer" or not token:
        return JsonResponse({"detail": "No code"}, status=401)
    try:
        body = json.loads(request.body)
        applied, asked = int(body["serial"]), set(body["asked"])
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"detail": "Not understood"}, status=400)
    with transaction.atomic():
        hospital = Hospital.objects.filter(token=digest(token)).first()
        if not hospital:
            return JsonResponse({"detail": "Unknown code"}, status=401)
        wanted = [k for k in PARTS if k in asked and k not in hospital.parts]
        if fresh := [key for key in wanted if key not in hospital.asked]:
            Change.objects.create(
                hospital=hospital, who="Hospital", text=f"Asked for: {names(fresh)}"
            )
        hospital.asked, hospital.applied = wanted, applied
        hospital.seen_at = timezone.now()
        hospital.save(update_fields=["asked", "applied", "seen_at"])
    return JsonResponse(hospital.signed())
