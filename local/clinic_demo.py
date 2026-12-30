"""Fills the demo clinic with a doctor, a receptionist, working hours and a fee, then checks what its package allows.
python3 local/clinic_demo.py      Safe to run again.
"""
import datetime, json, sys, urllib.request as u, urllib.error
U = "http://localhost:9020"; bad = 0
def call(p, d=None, t=None, m=None):
    r = u.Request(U + p, None if d is None else json.dumps(d).encode(), {"Content-Type": "application/json", **({"Authorization": "Bearer " + t} if t else {})}, method=m)
    try:
        a = u.urlopen(r, timeout=30); b = a.read(); return a.status, json.loads(b) if b[:1] in b"{[" and b else b
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:400]
def ok(name, answer):
    global bad
    if answer[0] not in (200, 201, 204): bad += 1; print("WRONG", name, *answer)
    else: print("ok   ", name)
    return answer[1]
login = lambda n, p: call("/api/v1/auth/login/", {"username": n, "password": p})[1]["access"]
own = login("clinic", "Ohcn@12345")
f = call("/api/v1/facility/", t=own)[1]["results"][0]["id"]; F = f"/api/v1/facility/{f}/"
root = next(x["id"] for x in call(F + "organizations/?limit=100", t=own)[1]["results"] if x.get("org_type") == "root")
roles = {x["name"]: x["id"] for x in call("/api/v1/role/?limit=200", t=own)[1]["results"]}
have = {x["username"]: x["id"] for x in call("/api/v1/users/?limit=50", t=own)[1]["results"]}
for name, role, first, last, n in (("clinic-doctor", "Doctor", "Meera", "Kulkarni", 1), ("clinic-reception", "Receptionist", "Ravi", "Pawar", 2)):
    if name not in have:
        have[name] = ok(f"adds {role}", call("/api/v1/users/", {"username": name, "password": "Ohcn@123", "first_name": first, "last_name": last, "email": f"{name}@example.com", "phone_number": f"+91900000020{n}", "gender": "female" if n == 1 else "male", "prefix": "Dr" if n == 1 else None, "role_orgs": []}, own))["id"]
        ok("  gives the job", call(F + f"organizations/{root}/users/", {"user": have[name], "role": roles[role]}, own))
now = datetime.datetime.now(datetime.timezone.utc)
if not call(F + f"schedule/?resource_type=practitioner&resource_id={have['clinic-doctor']}", t=own)[1]["results"]:
    ok("doctor's hours", call(F + "schedule/", {"facility": f, "name": "OPD", "resource_type": "practitioner", "resource_id": have["clinic-doctor"], "is_public": True, "valid_from": now.isoformat(), "valid_to": (now + datetime.timedelta(365)).isoformat(),
        "availabilities": [{"name": name, "slot_type": "appointment", "slot_size_in_minutes": 20, "tokens_per_slot": 1, "create_tokens": False, "reason": "", "availability": [{"day_of_week": n, "start_time": start, "end_time": end} for n in range(7)]} for name, start, end in (("Morning", "09:00:00", "14:00:00"), ("Evening", "15:00:00", "20:00:00"))]}, own))
off = set(call("/api/care_features/state/")[1]["off"]); print("off:", ", ".join(sorted(off)))
# Every address of every add-on, as with an old link: refused exactly when its part is off.
import re, subprocess, uuid
from concurrent.futures import ThreadPoolExecutor
listing = """import re
from django.urls import get_resolver
def walk(r, pre=""):
    for p in r.url_patterns:
        s = pre + str(p.pattern)
        if hasattr(p, "url_patterns"): yield from walk(p, s)
        else: yield s
for s in sorted(set(walk(get_resolver()))):
    if s.startswith("api/care_") and "format" not in s: print("ROUTE", s)"""
out = subprocess.run(["docker", "exec", "clinic-backend-1", "python", "manage.py", "shell", "-c", listing], capture_output=True, text=True).stdout
def address(r):
    r = re.sub(r"\(\?P<facility[^>]*>[^()]*\)|<uuid:facility[^>]*>", f, r)
    r = re.sub(r"\(\?P<[^>]*>[^()]*(?:\([^()]*\)[^()]*)*\)|<[^>]*>", str(uuid.UUID(int=1)), r)
    return "/" + r.replace("^", "").replace("$", "").replace("\\Z", "")
routes = [x[6:].strip() for x in out.splitlines() if x.startswith("ROUTE")]
part = lambda r: r.split("/")[1][5:]
known = off | {"opd", "reports"}
stays = lambda r: "online/message" in r or r.endswith(("/upi/", "/upi/$"))  # money on its way, and the UPI ID on a bill
with ThreadPoolExecutor(8) as x: answers = list(x.map(lambda r: call(address(r), t=own), routes))
count = {}
for r, (s, b) in zip(routes, answers):
    if part(r) not in known: continue
    shut = s == 403 and "feature" in str(b); want = part(r) in off and not stays(r)
    n = count.setdefault(part(r), [0, 0]); n[0] += shut; n[1] += 1
    if shut != want: bad += 1; print("WRONG", r, address(r), s, str(b)[:120])
for name, (shut, all_) in sorted(count.items()): print("ok   " if name not in off or shut else "WRONG", f"{name}: {shut} of {all_} addresses refused")
print(len(routes), "addresses tried")
if "--visit" in sys.argv:  # a whole clinic visit: seen by the doctor, billed, paid; and no way to admit
    doc = login("clinic-doctor", "Ohcn@123"); stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    n = str(datetime.datetime.now().timestamp()).replace(".", "")[-8:].rjust(8, "0")
    area = next(x["id"] for x in call("/api/v1/organization/?org_type=govt&name=Pune", t=own)[1]["results"] if x["name"] == "Pune")
    pt = ok("patient registered", call("/api/v1/patient/", {"name": f"Clinic Visit {n}", "gender": "female", "phone_number": "+9191" + n, "age": 40, "geo_organization": area}, own))
    visit = lambda kind: call("/api/v1/encounter/", {"patient": pt["id"], "facility": f, "status": "in_progress", "encounter_class": kind, "priority": "routine", "organizations": [root]}, doc)
    e = ok("doctor opens an OPD visit", visit("amb"))
    s_, b_ = visit("imp"); bad += s_ < 400; print("ok   " if s_ >= 400 else "WRONG", "admission refused:", s_, str(b_)[:150])
    a = ok("account", call(F + "account/", {"status": "active", "billing_status": "open", "name": "Visit", "service_period": {"start": stamp}, "patient": pt["id"]}, own))
    i = ok("consultation 300", call(F + "charge_item/", {"title": "Consultation", "status": "billable", "quantity": "1", "unit_price_components": [{"monetary_component_type": "base", "amount": "300"}], "account": a["id"], "patient": pt["id"]}, own))
    v = ok("bill", call(F + "invoice/", {"status": "draft", "account": a["id"], "charge_items": [i["id"]]}, own)); ok("bill issued", call(F + f"invoice/{v['id']}/", {"status": "issued"}, own, "PATCH"))
    ok("cash paid", call(F + "payment_reconciliation/", {"reconciliation_type": "payment", "status": "active", "kind": "deposit", "issuer_type": "patient", "outcome": "complete", "method": "cash", "account": a["id"], "target_invoice": v["id"], "amount": "300", "tendered_amount": "300", "returned_amount": "0", "payment_datetime": stamp}, own))
    x = call(F + f"invoice/{v['id']}/", t=own)[1]; paid = float(x["total_payments"]) == 300; bad += not paid; print("ok   " if paid else "WRONG", "paid in full"); print("bill", f"/facility/{f}/billing/invoices/{v['id']}")
print("PROBLEMS:", bad); sys.exit(bool(bad))
