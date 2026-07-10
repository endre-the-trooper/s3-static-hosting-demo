"""Deploy the static website to Amazon S3 using boto3.

Reads settings from configuration.py, then creates and configures every AWS
resource needed to host the site directly from S3 and to convert uploaded JPGs
to PNGs with a Lambda function. Read it top to bottom.

Before running, install the Lambda's dependencies into deploy/build/ (see the
README). Then run from the project root:
    deploy/.venv/Scripts/python.exe deploy/deploy.py
"""

import io
import json
import mimetypes
import shutil
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from configuration import *  # noqa: F401,F403  (all deployment settings)
import sanity_check

HERE = Path(__file__).resolve().parent
BUILD_DIR = HERE / "build"

session = boto3.Session(profile_name=PROFILE, region_name=REGION)
s3 = session.client("s3")
iam = session.client("iam")
_lambda = session.client("lambda")

# --- 1. Create the bucket ---------------------------------------------------
print(f"Creating bucket '{BUCKET_NAME}' in {REGION} ...")
try:
    if REGION == "us-east-1":
        s3.create_bucket(Bucket=BUCKET_NAME)
    else:
        s3.create_bucket(
            Bucket=BUCKET_NAME,
            CreateBucketConfiguration={"LocationConstraint": REGION},
        )
except s3.exceptions.BucketAlreadyOwnedByYou:
    print("  bucket already exists — reusing it")

# --- 2. Allow public access -------------------------------------------------
print("Disabling Block Public Access ...")
s3.put_public_access_block(
    Bucket=BUCKET_NAME,
    PublicAccessBlockConfiguration=PUBLIC_ACCESS_BLOCK,
)

# --- 3. Enable static website hosting ---------------------------------------
print("Enabling static website hosting ...")
s3.put_bucket_website(
    Bucket=BUCKET_NAME,
    WebsiteConfiguration=WEBSITE_CONFIGURATION,
)

# --- 4. Public-read policy + CORS + image folders ---------------------------
print("Applying public-read bucket policy ...")
s3.put_bucket_policy(
    Bucket=BUCKET_NAME,
    Policy=json.dumps(BUCKET_POLICY),
)

print("Setting CORS (lets the gallery pages list images) ...")
s3.put_bucket_cors(
    Bucket=BUCKET_NAME,
    CORSConfiguration=CORS_CONFIGURATION,
)

print("Creating the img/jpg/ and img/png/ folders ...")
for prefix in (JPG_PREFIX, PNG_PREFIX):
    s3.put_object(Bucket=BUCKET_NAME, Key=prefix)

# --- 5. Upload the site files -----------------------------------------------
print("Uploading files ...")
for path in SITE_DIR.rglob("*"):
    if not path.is_file():
        continue
    key = path.relative_to(SITE_DIR).as_posix()
    content_type = CONTENT_TYPES.get(
        path.suffix.lower()
    ) or mimetypes.guess_type(key)[0] or "application/octet-stream"
    s3.upload_file(
        str(path),
        BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type},
    )
    print(f"  uploaded {key} ({content_type})")

# --- 6. Package the Lambda (its deps must already be installed in build/) ----
print("\nPackaging the Lambda (Pillow + handler) ...")
if not (BUILD_DIR / "PIL").exists():
    sys.exit(
        "Lambda dependencies are missing. Install them first (see README):\n"
        "    deploy/.venv/Scripts/python.exe -m pip install -r deploy/requirements.txt \\\n"
        "        --target deploy/build --platform manylinux2014_x86_64 \\\n"
        "        --python-version 3.12 --only-binary=:all:"
    )
shutil.copy(HERE / "lambda_handler.py", BUILD_DIR / "lambda_handler.py")
shutil.copy(HERE / "url_to_jpg.py", BUILD_DIR / "url_to_jpg.py")
zip_buffer = io.BytesIO()
with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as archive:
    for item in BUILD_DIR.rglob("*"):
        if item.is_file():
            archive.write(item, item.relative_to(BUILD_DIR))
zip_bytes = zip_buffer.getvalue()

# --- 7. Create the Lambda execution role ------------------------------------
print("Ensuring the Lambda execution role ...")
try:
    role_arn = iam.create_role(
        RoleName=LAMBDA_ROLE_NAME,
        AssumeRolePolicyDocument=json.dumps(LAMBDA_TRUST_POLICY),
    )["Role"]["Arn"]
except iam.exceptions.EntityAlreadyExistsException:
    role_arn = iam.get_role(RoleName=LAMBDA_ROLE_NAME)["Role"]["Arn"]
iam.put_role_policy(
    RoleName=LAMBDA_ROLE_NAME,
    PolicyName="s3-and-logs",
    PolicyDocument=json.dumps(LAMBDA_ROLE_POLICY),
)

# --- 8. Create or update the Lambda function --------------------------------
print("Creating or updating the Lambda function ...")
try:
    function_arn = _lambda.get_function(
        FunctionName=LAMBDA_FUNCTION_NAME
    )["Configuration"]["FunctionArn"]
    # Apply settings (memory, timeout, ...), wait, then update the code.
    _lambda.update_function_configuration(
        FunctionName=LAMBDA_FUNCTION_NAME,
        Runtime=LAMBDA_RUNTIME,
        Role=role_arn,
        Handler=LAMBDA_HANDLER,
        Timeout=LAMBDA_TIMEOUT_SECONDS,
        MemorySize=LAMBDA_MEMORY_MB,
    )
    _lambda.get_waiter("function_updated").wait(FunctionName=LAMBDA_FUNCTION_NAME)
    _lambda.update_function_code(
        FunctionName=LAMBDA_FUNCTION_NAME, ZipFile=zip_bytes
    )
except _lambda.exceptions.ResourceNotFoundException:
    for _ in range(10):
        try:
            function_arn = _lambda.create_function(
                FunctionName=LAMBDA_FUNCTION_NAME,
                Runtime=LAMBDA_RUNTIME,
                Role=role_arn,
                Handler=LAMBDA_HANDLER,
                Code={"ZipFile": zip_bytes},
                Timeout=LAMBDA_TIMEOUT_SECONDS,
                MemorySize=LAMBDA_MEMORY_MB,
            )["FunctionArn"]
            break
        except _lambda.exceptions.InvalidParameterValueException:
            time.sleep(3)
    else:
        sys.exit("The new IAM role did not become usable in time.")

# --- 9. Wire S3 -> Lambda ---------------------------------------------------
print("Allowing S3 to invoke the Lambda ...")
try:
    _lambda.add_permission(
        FunctionName=LAMBDA_FUNCTION_NAME,
        StatementId="AllowS3Invoke",
        Action="lambda:InvokeFunction",
        Principal="s3.amazonaws.com",
        SourceArn=f"arn:aws:s3:::{BUCKET_NAME}",
    )
except _lambda.exceptions.ResourceConflictException:
    pass

print("Configuring the S3 -> Lambda trigger ...")
notification = {
    "LambdaFunctionConfigurations": [
        {
            "LambdaFunctionArn": function_arn,
            "Events": LAMBDA_NOTIFICATION_EVENTS,
            "Filter": {
                "Key": {
                    "FilterRules": [
                        {"Name": "prefix", "Value": JPG_PREFIX},
                        {"Name": "suffix", "Value": ".jpg"},
                    ]
                }
            },
        }
    ]
}

for _ in range(10):
    try:
        s3.put_bucket_notification_configuration(
            Bucket=BUCKET_NAME, NotificationConfiguration=notification
        )
        break
    except ClientError:
        time.sleep(3)
else:
    sys.exit("Could not configure the S3 -> Lambda trigger.")

# --- 10. Upload feature: role + Lambda + public Function URL -----------------
print("\nEnsuring the URL-to-JPG upload role ...")
try:
    upload_role_arn = iam.create_role(
        RoleName=UPLOAD_LAMBDA_ROLE_NAME,
        AssumeRolePolicyDocument=json.dumps(LAMBDA_TRUST_POLICY),
    )["Role"]["Arn"]
except iam.exceptions.EntityAlreadyExistsException:
    upload_role_arn = iam.get_role(RoleName=UPLOAD_LAMBDA_ROLE_NAME)["Role"]["Arn"]
iam.put_role_policy(
    RoleName=UPLOAD_LAMBDA_ROLE_NAME,
    PolicyName="put-jpg-and-logs",
    PolicyDocument=json.dumps(UPLOAD_LAMBDA_ROLE_POLICY),
)

print("Creating or updating the upload Lambda ...")
upload_env = {"Variables": {"BUCKET_NAME": BUCKET_NAME, "UPLOAD_MAX_BYTES": str(UPLOAD_MAX_BYTES)}}
try:
    _lambda.get_function(FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME)
    _lambda.update_function_configuration(
        FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME,
        Runtime=LAMBDA_RUNTIME,
        Role=upload_role_arn,
        Handler=UPLOAD_LAMBDA_HANDLER,
        Timeout=UPLOAD_LAMBDA_TIMEOUT_SECONDS,
        MemorySize=UPLOAD_LAMBDA_MEMORY_MB,
        Environment=upload_env,
    )
    _lambda.get_waiter("function_updated").wait(FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME)
    _lambda.update_function_code(
        FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME, ZipFile=zip_bytes
    )
except _lambda.exceptions.ResourceNotFoundException:
    for _ in range(10):
        try:
            _lambda.create_function(
                FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME,
                Runtime=LAMBDA_RUNTIME,
                Role=upload_role_arn,
                Handler=UPLOAD_LAMBDA_HANDLER,
                Code={"ZipFile": zip_bytes},
                Timeout=UPLOAD_LAMBDA_TIMEOUT_SECONDS,
                MemorySize=UPLOAD_LAMBDA_MEMORY_MB,
                Environment=upload_env,
            )
            break
        except _lambda.exceptions.InvalidParameterValueException:
            time.sleep(3)
    else:
        sys.exit("The upload IAM role did not become usable in time.")

# --- 11. Public Function URL for the upload Lambda --------------------------
print("Creating the public Function URL ...")
try:
    upload_url = _lambda.create_function_url_config(
        FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME,
        AuthType="NONE",
        Cors=FUNCTION_URL_CORS,
    )["FunctionUrl"]
except _lambda.exceptions.ResourceConflictException:
    upload_url = _lambda.get_function_url_config(
        FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME
    )["FunctionUrl"]

print("Allowing public (unauthenticated) invokes of the Function URL ...")
try:
    _lambda.add_permission(
        FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME,
        StatementId="AllowPublicFunctionUrl",
        Action="lambda:InvokeFunctionUrl",
        Principal="*",
        FunctionUrlAuthType="NONE",
    )
except _lambda.exceptions.ResourceConflictException:
    pass

# --- 12. Publish the Function URL so the site can find it -------------------
print("Publishing config.json for the website ...")
s3.put_object(
    Bucket=BUCKET_NAME,
    Key=CONFIG_KEY,
    Body=json.dumps({"uploadUrl": upload_url}),
    ContentType="application/json",
)

print(f"\nDone. Your site is live at:\n    {WEBSITE_URL}")
print(f"Upload endpoint (Function URL):\n    {upload_url}")

# --- 13. Sanity check: confirm the site is actually reachable ---------------
print("\nRunning sanity check ...")
if not sanity_check.check(WEBSITE_URL):
    sys.exit(1)

try:
    print("Hello")
except Exception as err:
    print(f"Error occured: {err}")