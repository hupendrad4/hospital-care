"""Gets the online demo's file storage ready: the two buckets, uploads from the site's own address, the blank demo papers.

Runs beside the server each time it starts. When all is there it changes nothing."""

import os
import sys

import boto3
from botocore.config import Config

E = os.environ
s3 = boto3.client(
    "s3",
    endpoint_url=E["BUCKET_ENDPOINT"],
    region_name=E["BUCKET_REGION"],
    aws_access_key_id=E["BUCKET_KEY"],
    aws_secret_access_key=E["BUCKET_SECRET"],
    config=Config(s3={"addressing_style": "path"}, connect_timeout=5, read_timeout=20),
)
RULE = {
    "AllowedOrigins": [E["CURRENT_DOMAIN"]],
    "AllowedMethods": ["GET", "PUT", "HEAD"],
    "AllowedHeaders": ["*"],
    "MaxAgeSeconds": 3600,
}


def step(name, work):
    try:
        return work()
    except Exception as e:  # the server must go on without file storage
        print(f"file storage: {name} failed: {type(e).__name__}: {e}", file=sys.stderr)
        return None


have = step("list", lambda: {b["Name"] for b in s3.list_buckets()["Buckets"]})
if have is None:
    sys.exit()
patients, facility = E["FILE_UPLOAD_BUCKET"], E["FACILITY_S3_BUCKET"]
for name in (patients, facility):
    if name not in have:
        step(f"make {name}", lambda name=name: s3.create_bucket(Bucket=name))
        step(
            f"allow the site on {name}",
            lambda name=name: s3.put_bucket_cors(
                Bucket=name, CORSConfiguration={"CORSRules": [RULE]}
            ),
        )
found = step("look", lambda: s3.list_objects_v2(Bucket=patients, MaxKeys=1))
if found is not None and not found.get("KeyCount"):
    paper = (
        b'%PDF-1.4\n'
        b'1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n'
        b'2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n'
        b'3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\n'
        b'trailer<</Root 1 0 R>>\n'
        b'%%EOF\n'
    )
    with open("/server/vercel-files.txt") as f:
        for key in f.read().split():
            step(
                "copy",
                lambda key=key: s3.put_object(
                    Bucket=patients, Key=key, Body=paper, ContentType="application/pdf"
                ),
            )
print("file storage: ready", file=sys.stderr)
