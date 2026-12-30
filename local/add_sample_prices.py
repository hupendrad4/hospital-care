"""Adds sample bed, theatre and surgery prices through the app's own API. Safe to run again.
The amounts are placeholders. Set the hospital's own prices before real use."""
import json, urllib.request, urllib.error, sys
API = "http://localhost:9010/api/v1/"
def call(method, path, body=None, token=None):
    r = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(r, timeout=20) as x: return x.status, json.load(x)
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:400]
tok = call("POST", "auth/login/", {"username": "admin", "password": "admin"})[1]["access"]  # demo login
PRICES = {
 "Bed and Room Charges": [("General ward bed, per day", "bed-general-ward", 1500), ("Semi-private room, per day", "bed-semi-private", 2500), ("Private room, per day", "bed-private", 4000), ("ICU bed, per day", "bed-icu", 8000), ("Nursing care, per day", "nursing-per-day", 500)],
 "Surgery and Theatre": [("Minor surgery, surgeon fee", "surgery-minor", 5000), ("Major surgery, surgeon fee", "surgery-major", 25000), ("Anaesthetist fee", "anaesthetist-fee", 7000), ("Operation theatre charge, per hour", "theatre-per-hour", 4000), ("Appendix removal, surgeon fee", "surgery-appendix", 20000)],
}
bad = 0
for name in ("Demo General Hospital", "Demo Specialty Hospital"):
    fid = next(f["id"] for f in call("GET", "facility/?limit=50", token=tok)[1]["results"] if f["name"] == name)
    for cat, items in PRICES.items():
        slug = cat.lower().replace(" ", "-")
        full = f"f-{fid}-{slug}"
        if call("GET", f"facility/{fid}/resource_category/{full}/", token=tok)[0] != 200:
            s, r = call("POST", f"facility/{fid}/resource_category/", {"title": cat, "slug_value": slug, "resource_type": "charge_item_definition", "resource_sub_type": "other"}, tok)
            print(name, cat, s, r if s >= 400 else ""); bad += s >= 400
        for title, sl, amount in items:
            if call("GET", f"facility/{fid}/charge_item_definition/f-{fid}-{sl}/", token=tok)[0] == 200: print("  exists", title); continue
            s, r = call("POST", f"facility/{fid}/charge_item_definition/", {"title": title, "slug_value": sl, "status": "active", "category": full, "description": "Sample price. Replace with the hospital's own price.", "price_components": [{"monetary_component_type": "base", "amount": str(amount)}], "can_edit_charge_item": True, "discount_configuration": None}, tok)
            print("  ", s, title, amount, r if s >= 400 else ""); bad += s >= 400
sys.exit(bool(bad))
