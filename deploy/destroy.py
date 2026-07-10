"""Tear down everything created by deploy.py.

Removes the Lambda function, its IAM role, and the S3 trigger, then empties and
deletes the bucket. Reads settings from configuration.py.

Run from the project root:
    deploy/.venv/Scripts/python.exe deploy/destroy.py
"""

import sys

import boto3
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound

from configuration import *  # noqa: F401,F403  (all deployment settings)


def fail(message):
    """Print an error and exit with a non-zero status."""
    sys.exit(f"\nError: {message}")


# --- Basic, mandatory preprocessing -----------------------------------------
try:
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    s3 = session.client("s3")
    iam = session.client("iam")
    _lambda = session.client("lambda")
except ProfileNotFound:
    fail(f"AWS profile '{PROFILE}' was not found in ~/.aws/credentials.")

# --- 1. Remove the S3 trigger, the Lambda function, and its role ------------
print("Removing the image-conversion Lambda ...")
try:
    s3.put_bucket_notification_configuration(
        Bucket=BUCKET_NAME, NotificationConfiguration={}
    )
except ClientError:
    pass  # bucket may already be gone — nothing to detach

try:
    _lambda.delete_function(FunctionName=LAMBDA_FUNCTION_NAME)
except _lambda.exceptions.ResourceNotFoundException:
    print("  function did not exist")

try:
    iam.delete_role_policy(RoleName=LAMBDA_ROLE_NAME, PolicyName="s3-and-logs")
    iam.delete_role(RoleName=LAMBDA_ROLE_NAME)
except iam.exceptions.NoSuchEntityException:
    print("  role did not exist")

# --- 1b. Remove the URL-to-JPG upload Lambda and its role -------------------
# Deleting the function also removes its public Function URL config.
print("Removing the URL-to-JPG upload Lambda ...")
try:
    _lambda.delete_function(FunctionName=UPLOAD_LAMBDA_FUNCTION_NAME)
except _lambda.exceptions.ResourceNotFoundException:
    print("  function did not exist")

try:
    iam.delete_role_policy(RoleName=UPLOAD_LAMBDA_ROLE_NAME, PolicyName="put-jpg-and-logs")
    iam.delete_role(RoleName=UPLOAD_LAMBDA_ROLE_NAME)
except iam.exceptions.NoSuchEntityException:
    print("  role did not exist")

# --- 2. Empty the bucket ----------------------------------------------------
print(f"Emptying bucket '{BUCKET_NAME}' ...")
try:
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET_NAME):
        objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
        if objects:
            s3.delete_objects(Bucket=BUCKET_NAME, Delete={"Objects": objects})
            for obj in objects:
                print(f"  deleted {obj['Key']}")
except s3.exceptions.NoSuchBucket:
    fail(f"Bucket '{BUCKET_NAME}' does not exist — nothing to destroy.")
except NoCredentialsError:
    fail(f"No valid credentials for profile '{PROFILE}'.")
except ClientError as err:
    fail(f"Could not empty the bucket: {err}")

# --- 3. Delete the bucket ---------------------------------------------------
print("Deleting bucket ...")
try:
    s3.delete_bucket(Bucket=BUCKET_NAME)
except s3.exceptions.NoSuchBucket:
    fail(f"Bucket '{BUCKET_NAME}' does not exist — nothing to destroy.")
except ClientError as err:
    fail(f"Could not delete the bucket: {err}")

print(f"\nDone. Bucket '{BUCKET_NAME}' has been removed.")
