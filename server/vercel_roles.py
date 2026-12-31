"""Once after each release on Vercel: brings the rights and roles in the database up to date.

A short question to Redis first, so that a normal start is not slowed down.
"""

import os
import subprocess
import sys

import redis

UPI = """
from care.facility.models import Facility
from care_books.models import Books
# Not a real bank: scanning shows how it works, but no money can go to anyone.
for f in Facility.objects.all():
    b = Books.objects.filter(facility=f).first() or Books(facility=f)
    if not b.upi_id:
        b.upi_id, b.upi_name = "arunatara@example", f.name[:60]
        b.save()
"""
release = os.environ.get("VERCEL_GIT_COMMIT_SHA") or os.environ.get("VERCEL_URL", "")
store = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=10)
key = f"roles-ready:{release}"
# Several copies of the server can start together: only one does the work.
if not release or not store.set(key, "working", nx=True, ex=600):
    sys.exit()
try:
    for step in (["sync_permissions_roles"], ["apply_hospital_roles"], ["shell", "-c", UPI]):
        subprocess.run([sys.executable, "manage.py", *step], check=True, stdout=subprocess.DEVNULL)
except subprocess.CalledProcessError as error:
    store.delete(key)
    sys.exit(f"roles were not brought up to date: {error.cmd[2]}")
store.set(key, "done", ex=60 * 60 * 24 * 90)
sys.stderr.write("roles are up to date\n")
