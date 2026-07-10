"""AWS Lambda handler: convert an uploaded JPG into a PNG.

S3 triggers this function whenever a .jpg file is uploaded under the img/jpg/
prefix. For each uploaded file it:
  1. reads the object from S3,
  2. validates that the content really is a JPEG,
  3. converts it to PNG, and
  4. writes the result to the img/png/ prefix in the same bucket.

This file is deployed to AWS Lambda by deploy.py. It runs there, not locally,
so it uses the plain boto3 client with the Lambda's own execution role.
"""

import io
from urllib.parse import unquote_plus

import boto3
from PIL import Image

s3 = boto3.client("s3")


def handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        # S3 event keys are URL-encoded (spaces become "+", etc.), so decode.
        key = unquote_plus(record["s3"]["object"]["key"])

        data = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        image = Image.open(io.BytesIO(data))

        if image.format != "JPEG":
            print(f"Skipping {key}: not a JPEG (detected {image.format}).")
            continue

        buffer = io.BytesIO()
        image.convert("RGB").save(buffer, format="PNG")

        png_key = key.replace("img/jpg/", "img/png/").rsplit(".", 1)[0] + ".png"
        s3.put_object(
            Bucket=bucket,
            Key=png_key,
            Body=buffer.getvalue(),
            ContentType="image/png",
        )
        print(f"Converted {key} -> {png_key}")
