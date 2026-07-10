"""Sanity check: confirm the deployed site is reachable and serving our HTML.

A freshly configured S3 website endpoint may not respond for a few seconds, so
we poll it a handful of times before giving up. Uses only the standard library.

Run after deploy.py:
    deploy/.venv/Scripts/python.exe deploy/sanity_check.py

Optionally pass a URL to check something else (e.g. a local server):
    deploy/.venv/Scripts/python.exe deploy/sanity_check.py http://localhost:8000
"""

import sys
import time
import urllib.error
import urllib.request

from configuration import *  # noqa: F401,F403  (sanity-check settings)


def check(url):
    attempts = SANITY_CHECK_ATTEMPTS
    print(f"Checking {url} (up to {attempts} attempts) ...")
    for attempt in range(1, attempts + 1):
        try:
            timeout = SANITY_CHECK_TIMEOUT_SECONDS
            with urllib.request.urlopen(url, timeout=timeout) as response:
                status = response.getcode()
                body = response.read().decode("utf-8", errors="replace")

            if status == 200 and HEALTH_CHECK_MARKER in body.lower():
                print(f"  attempt {attempt}: HTTP {status} and page content matches.")
                print("\nPASS: the site is reachable and serving the expected content.")
                return True

            reason = "unexpected content" if status == 200 else f"HTTP {status}"
            print(f"  attempt {attempt}: {reason}; retrying ...")
        except urllib.error.HTTPError as err:
            print(f"  attempt {attempt}: HTTP {err.code}; retrying ...")
        except urllib.error.URLError as err:
            print(f"  attempt {attempt}: not reachable yet ({err.reason}); retrying ...")

        if attempt < attempts:
            time.sleep(SANITY_CHECK_DELAY_SECONDS)

    print("\nFAIL: the site did not serve the expected content in time.")
    return False


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else WEBSITE_URL
    sys.exit(0 if check(target) else 1)
