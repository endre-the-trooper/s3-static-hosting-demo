# Deployment

Deploys the static site in [`../website`](../website) to Amazon S3 using boto3,
and sets up a Lambda function that converts uploaded JPGs to PNGs.

Files:

- **`configuration.py`** — all the settings as plain Python values (bucket name,
  region, profile, image prefixes, and the AWS request/policy payloads).
- **`deploy.py`** — creates the bucket, uploads the site, packages and creates
  the JPG→PNG Lambda (role + function + S3 trigger) **and the URL-to-JPG upload
  Lambda (role + function + public Function URL)**, then sanity-checks the site.
- **`lambda_handler.py`** — the code that runs *inside* Lambda: validates a JPEG
  and writes a converted PNG.
- **`url_to_jpg.py`** — the code that runs *inside* the upload Lambda: downloads
  a user-supplied URL, validates it's a JPEG, and writes it to `img/jpg/`.
- **`sanity_check.py`** — polls the live site until it serves the expected HTML.
- **`destroy.py`** — tears everything down (both Lambdas + roles, then the bucket).

## Prerequisites

- Python 3 (tested on 3.14)
- A `demo` profile in `~/.aws/credentials`. The scripts only **read** your
  credentials — they never modify them. Beyond S3, the profile now also needs
  permission for **IAM** (`CreateRole`, `PutRolePolicy`, `PassRole`, `DeleteRole`)
  and **Lambda** (`CreateFunction`, `AddPermission`, `DeleteFunction`,
  `CreateFunctionUrlConfig`, `GetFunctionUrlConfig`), plus
  `s3:PutBucketNotification` and `s3:PutBucketCors`.

## Setup (one time)

**1. Tooling — the venv used to run these scripts** (already exists under
`.venv/`; recreate it like this):

```bash
python -m venv deploy/.venv
deploy/.venv/Scripts/python.exe -m pip install -r deploy/requirements.txt
```

**2. Lambda dependencies — into `deploy/build/`.** The Lambda needs Pillow, and
it runs on Linux, so we install the **Linux** build of our requirements into a
folder that `deploy.py` zips and uploads. Run this before the first deploy (and
again whenever `requirements.txt` changes):

```bash
deploy/.venv/Scripts/python.exe -m pip install -r deploy/requirements.txt \
    --target deploy/build \
    --platform manylinux2014_x86_64 \
    --python-version 3.12 \
    --only-binary=:all:
```

`deploy.py` stops with a clear message if `deploy/build/` is missing.

## Configure

Edit [`configuration.py`](configuration.py) and set a **globally unique**
`BUCKET_NAME` (and `REGION` if you don't want `us-east-1`).

## Run

From the project root:

```bash
deploy/.venv/Scripts/python.exe deploy/deploy.py
```

It prints the public website URL when finished, e.g.
`http://<bucket>.s3-website-us-east-1.amazonaws.com`.

## The image feature

- The bucket has an `img/` folder with `img/jpg/` and `img/png/` inside it.
- Upload a `.jpg` into `img/jpg/` → S3 triggers the Lambda → a converted `.png`
  appears in `img/png/`.
- The landing page has **JPG Images** and **PNG Images** menu points; each page
  lists the images in its folder by calling the S3 REST API from the browser
  (this is why the bucket allows public `ListBucket` on `img/*` and has CORS).

The Lambda needs the third-party **Pillow** library. You install it into
`deploy/build/` with the command above; `deploy.py` zips that folder together
with `lambda_handler.py` **and `url_to_jpg.py`** and uploads it as the code for
**both** functions (each points at its own handler).

## Upload a JPG from the browser

The landing page has an **Upload JPG** button that reveals a URL field. Paste a
link to a `.jpg`, click **Upload**, and:

1. the browser POSTs the URL to the upload Lambda's **public Function URL**,
2. the Lambda downloads it (size/time-capped), validates it's a real JPEG, and
   writes it to `img/jpg/`,
3. that write fires the JPG→PNG Lambda, so the image also shows up on the PNG
   page shortly after.

`deploy.py` creates the Function URL and writes it to `config.json` at the
bucket root; the page fetches `config.json` at runtime to learn the endpoint.

> ⚠️ The Function URL uses `AuthType: NONE` — it is **public and
> unauthenticated**. Anyone who finds it can make your bucket fetch arbitrary
> URLs and store JPGs. There are basic guardrails (http/https only, a 10 MB
> size cap, a download timeout, and strict JPEG validation), but this is only
> appropriate for a throwaway demo. Run `destroy.py` when you're done.

## What it creates in AWS

1. **S3 bucket** (`create_bucket`)
2. **Block Public Access → off** (`put_public_access_block`)
3. **Static website hosting** (`put_bucket_website`)
4. **Public-read + list policy** (`put_bucket_policy`) and **CORS** (`put_bucket_cors`)
5. **Uploaded site objects** with correct `Content-Type` (`upload_file`)
6. **IAM role** (`create_role` / `put_role_policy`)
7. **Lambda function** (`create_function`) + **S3 trigger** (`add_permission`,
   `put_bucket_notification_configuration`)
8. **Upload IAM role + Lambda** and a **public Function URL**
   (`create_function_url_config`, `add_permission`), plus a **`config.json`**
   object telling the site that URL

## Tear down

```bash
deploy/.venv/Scripts/python.exe deploy/destroy.py
```

> The bucket is intentionally **public** because it serves a public website
> directly from S3. Re-running `deploy.py` fails on `create_bucket` once the
> bucket exists — the Lambda steps are safely re-runnable, but for a full
> re-deploy delete the bucket first (or run `destroy.py`).
