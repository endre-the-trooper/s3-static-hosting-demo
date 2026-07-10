"""AWS Lambda handler: fetch a JPG from a user-supplied URL into the bucket.

Invoked over a public Lambda Function URL by the website's "Upload JPG" panel.
The browser POSTs {"url": "https://.../pic.jpg"} and this function:
  1. validates the URL (http/https only),
  2. downloads it with a timeout and a maximum-size cap,
  3. validates the bytes are really a JPEG (with Pillow), and
  4. writes the file to the img/jpg/ prefix of the website bucket.

That put fires the existing S3 -> jpg-to-png trigger, so an uploaded JPG also
appears as a PNG shortly afterwards. No authentication: this endpoint is open,
which is acceptable only for this throwaway demo bucket.

This file is deployed to AWS Lambda by deploy.py. It runs there, not locally, so
it uses the plain boto3 client with the function's own execution role and reads
the target bucket from the BUCKET_NAME environment variable.
"""

import io
import json
import os
import re
import time
import urllib.request
from urllib.parse import unquote_plus, urlparse

import boto3
from PIL import Image

s3 = boto3.client("s3")

BUCKET_NAME = os.environ["BUCKET_NAME"]
JPG_PREFIX = "img/jpg/"
# Read at most this many bytes from the remote URL, then give up. Keeps a single
# open request from exhausting the function's memory/time.
MAX_BYTES = int(os.environ.get("UPLOAD_MAX_BYTES", 10 * 1024 * 1024))
DOWNLOAD_TIMEOUT_SECONDS = 20


def _response(status, message, **extra):
    """Build the Function URL JSON response with a human-readable message."""
    body = {"ok": 200 <= status < 300, "message": message}
    body.update(extra)
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _safe_name(url):
    """Derive a safe, unique img/jpg/ key from the URL's basename."""
    basename = os.path.basename(urlparse(url).path)
    stem = os.path.splitext(unquote_plus(basename))[0]
    # Keep only friendly characters; fall back to a fixed stem if nothing's left.
    stem = re.sub(r"[^A-Za-z0-9_-]", "-", stem).strip("-")[:64] or "upload"
    # time.time() gives a per-request token so repeated uploads don't collide.
    return f"{JPG_PREFIX}{int(time.time())}-{stem}.jpg"


def _download(url):
    """Fetch the URL, enforcing the size cap. Returns the raw bytes."""
    request = urllib.request.Request(url, headers={"User-Agent": "s3-demo-uploader"})
    with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as resp:
        # Read one byte past the cap so we can tell "exactly at cap" from "over".
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"file is larger than the {MAX_BYTES // (1024 * 1024)} MB limit")
    return data


def handler(event, context):
    # Function URL delivers the POST body as a string (base64 when binary).
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode("utf-8", errors="replace")

    try:
        url = (json.loads(raw or "{}").get("url") or "").strip()
    except (ValueError, AttributeError):
        return _response(400, "Request body must be JSON like {\"url\": \"...\"}.")

    if not url:
        return _response(400, "Please provide a 'url'.")
    if urlparse(url).scheme not in ("http", "https"):
        return _response(400, "URL must start with http:// or https://.")

    try:
        data = _download(url)
    except ValueError as err:
        return _response(400, str(err))
    except Exception as err:  # network / DNS / HTTP errors
        return _response(502, f"Could not download the URL: {err}")

    try:
        image = Image.open(io.BytesIO(data))
    except Exception:
        return _response(400, "The downloaded file is not a readable image.")
    if image.format != "JPEG":
        return _response(400, f"The URL is not a JPEG (detected {image.format or 'unknown'}).")

    key = _safe_name(url)
    try:
        s3.put_object(Bucket=BUCKET_NAME, Key=key, Body=data, ContentType="image/jpeg")
    except Exception as err:
        return _response(500, f"Could not save the image to S3: {err}")

    print(f"Uploaded {url} -> s3://{BUCKET_NAME}/{key}")
    return _response(
        201,
        "Uploaded. It will appear on the JPG page, and a PNG will follow shortly.",
        key=key,
    )
