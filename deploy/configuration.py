"""Deployment configuration for the S3 static website.

Everything here is plain Python data (strings, dicts, a Path). deploy.py imports
this module and feeds these values straight into boto3 calls. Change values here;
you shouldn't need to touch deploy.py.
"""

from pathlib import Path


PROFILE = "demo"
REGION = "us-east-1"
BUCKET_NAME = "devops-fundamentals-demo-20260701"

SITE_DIR = Path(__file__).resolve().parent.parent / "website"

INDEX_DOCUMENT = "index.html"
ERROR_DOCUMENT = "error.html"

WEBSITE_URL = f"http://{BUCKET_NAME}.s3-website-{REGION}.amazonaws.com"

HEALTH_CHECK_MARKER = "s3 demo"

SANITY_CHECK_ATTEMPTS = 10
SANITY_CHECK_DELAY_SECONDS = 3
SANITY_CHECK_TIMEOUT_SECONDS = 10

PUBLIC_ACCESS_BLOCK = {
    "BlockPublicAcls": False,
    "IgnorePublicAcls": False,
    "BlockPublicPolicy": False,
    "RestrictPublicBuckets": False,
}

WEBSITE_CONFIGURATION = {
    "IndexDocument": {"Suffix": INDEX_DOCUMENT},
    "ErrorDocument": {"Key": ERROR_DOCUMENT},
}

BUCKET_POLICY = {
    "Version": "2012-10-17",
    "Statement": [
        {
            # Anyone can download objects (the website files and the images).
            "Sid": "PublicReadGetObject",
            "Effect": "Allow",
            "Principal": "*",
            "Action": "s3:GetObject",
            "Resource": f"arn:aws:s3:::{BUCKET_NAME}/*",
        },
        {
            # Anyone can list objects under img/ so the gallery pages can
            # discover which images exist (limited to the img/ prefix).
            "Sid": "PublicListImages",
            "Effect": "Allow",
            "Principal": "*",
            "Action": "s3:ListBucket",
            "Resource": f"arn:aws:s3:::{BUCKET_NAME}",
            "Condition": {"StringLike": {"s3:prefix": "img/*"}},
        },
    ],
}

# Let the gallery pages call the S3 REST API (to list images) from the browser.
CORS_CONFIGURATION = {
    "CORSRules": [
        {
            "AllowedMethods": ["GET"],
            "AllowedOrigins": ["*"],
            "AllowedHeaders": ["*"],
        }
    ],
}

CONTENT_TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


# --- Image feature: prefixes and JPG->PNG Lambda ----------------------------
# S3 "folders" for the image feature. Uploads to JPG_PREFIX trigger the Lambda,
# which writes the converted PNG to PNG_PREFIX in the same bucket.
IMG_PREFIX = "img/"
JPG_PREFIX = "img/jpg/"
PNG_PREFIX = "img/png/"

LAMBDA_FUNCTION_NAME = "devops-demo-jpg-to-png"
LAMBDA_ROLE_NAME = "devops-demo-jpg-to-png-role"
LAMBDA_RUNTIME = "python3.12"
LAMBDA_HANDLER = "lambda_handler.handler"
LAMBDA_TIMEOUT_SECONDS = 120
LAMBDA_MEMORY_MB = 2048  # more memory = more CPU; big images need both

# Who is allowed to assume the Lambda's execution role.
LAMBDA_TRUST_POLICY = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }
    ],
}

# What the Lambda may do: read JPGs, write PNGs, and write its logs.
LAMBDA_ROLE_POLICY = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "s3:GetObject",
            "Resource": f"arn:aws:s3:::{BUCKET_NAME}/{JPG_PREFIX}*",
        },
        {
            "Effect": "Allow",
            "Action": "s3:PutObject",
            "Resource": f"arn:aws:s3:::{BUCKET_NAME}/{PNG_PREFIX}*",
        },
        {
            "Effect": "Allow",
            "Action": [
                "logs:CreateLogGroup",
                "logs:CreateLogStream",
                "logs:PutLogEvents",
            ],
            "Resource": "arn:aws:logs:*:*:*",
        },
    ],
}

# S3 event that fires the Lambda (new object under img/jpg/ ending in .jpg).
LAMBDA_NOTIFICATION_EVENTS = ["s3:ObjectCreated:*"]


# --- Upload feature: "fetch a JPG from a URL" Lambda + public Function URL ----
# The website's "Upload JPG" panel POSTs a URL to this Lambda's public Function
# URL; the Lambda downloads it and writes it to JPG_PREFIX (which then triggers
# the jpg-to-png Lambda above). No authentication — fine only for this demo.
UPLOAD_LAMBDA_FUNCTION_NAME = "devops-demo-url-to-jpg"
UPLOAD_LAMBDA_ROLE_NAME = "devops-demo-url-to-jpg-role"
UPLOAD_LAMBDA_HANDLER = "url_to_jpg.handler"
UPLOAD_LAMBDA_TIMEOUT_SECONDS = 60
UPLOAD_LAMBDA_MEMORY_MB = 512
UPLOAD_MAX_BYTES = 10 * 1024 * 1024  # reject remote files larger than 10 MB

# The Lambda may only write JPGs into img/jpg/ and write its logs.
UPLOAD_LAMBDA_ROLE_POLICY = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": "s3:PutObject",
            "Resource": f"arn:aws:s3:::{BUCKET_NAME}/{JPG_PREFIX}*",
        },
        {
            "Effect": "Allow",
            "Action": [
                "logs:CreateLogGroup",
                "logs:CreateLogStream",
                "logs:PutLogEvents",
            ],
            "Resource": "arn:aws:logs:*:*:*",
        },
    ],
}

# CORS for the Function URL so the browser (any origin) may POST to it.
FUNCTION_URL_CORS = {
    "AllowOrigins": ["*"],
    "AllowMethods": ["POST"],
    "AllowHeaders": ["content-type"],
}

# Small runtime config object uploaded to the bucket root; the site fetches it
# to learn the Function URL to POST uploads to.
CONFIG_KEY = "config.json"
