"""Smoke test of a running clinic app: real HTTP, real cookies, real CSRF tokens.

Checks the whole login flow and the core clinic actions against a live server
(the Docker image with Postgres in CI, or any deployment). Standard library only.

    python scripts/smoke_test.py http://127.0.0.1:8000
    python scripts/smoke_test.py https://localhost --insecure   # self-signed certificate

Logs in with the demo account (DEMO_USERNAME / DEMO_PASSWORD, default demo /
clinic-demo) and creates one test patient (code P-SMOKE-...) with one visit,
then deletes them again, so a run against the live site leaves no data behind.
"""

import argparse
import http.cookiejar
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("base_url")
parser.add_argument("--insecure", action="store_true", help="accept a self-signed TLS certificate")
args = parser.parse_args()

BASE = args.base_url.rstrip("/")
USER = os.environ.get("DEMO_USERNAME", "demo")
PASSWORD = os.environ.get("DEMO_PASSWORD", "clinic-demo")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail and not ok else ""))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def new_session():
    jar = http.cookiejar.CookieJar()
    handlers = [urllib.request.HTTPCookieProcessor(jar), NoRedirect()]
    if args.insecure:
        handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    opener = urllib.request.build_opener(*handlers)
    # Cloudflare (in front of the live site) blocks Python's default
    # "Python-urllib" User-Agent with a 403, so identify the script instead.
    opener.addheaders = [("User-Agent", "savannah-clinic-smoke-test/1.0")]
    return jar, opener


def req(opener, path, data=None, referer=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    r = urllib.request.Request(BASE + path, data=body)
    if referer:
        r.add_header("Referer", BASE + referer)
    try:
        resp = opener.open(r, timeout=15)
    except urllib.error.HTTPError as e:
        resp = e
    return resp.status, resp.headers.get("Location", ""), resp.read().decode("utf-8", "replace")


def csrf(html):
    match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
    return match.group(1) if match else ""


# Wait up to a minute for the app to come up.
for _ in range(60):
    try:
        if req(new_session()[1], "/health")[0] == 200:
            break
    except OSError:
        pass
    time.sleep(1)

jar, s = new_session()

st, _, body = req(s, "/health")
check("/health is public and reports ok (database reachable)", st == 200 and '"ok"' in body, st)

for path in ["/dashboard/", "/patients/"]:
    st, loc, _ = req(s, path)
    check(f"anonymous {path} redirects to login", st == 302 and "/accounts/login/" in loc, loc)

st, _, _ = req(s, "/patients/", {"code": "P-HACK", "sex": "F", "year_of_birth": 1990})
check("anonymous POST to add a patient is refused", st in (302, 403), st)

st, _, page = req(s, "/accounts/login/?next=/patients/")
check("login page renders", st == 200, st)

st, _, _ = req(s, "/accounts/login/", {"username": USER, "password": PASSWORD})
check("login without a CSRF token is rejected", st == 403, st)

st, _, page = req(s, "/accounts/login/")
st, _, body = req(
    s,
    "/accounts/login/",
    {"csrfmiddlewaretoken": csrf(page), "username": USER, "password": "wrong-password"},
    referer="/accounts/login/",
)
check("wrong password is refused with a message", st == 200 and "didn't match" in body, st)

st, _, page = req(s, "/accounts/login/?next=/patients/")
st, loc, _ = req(
    s,
    "/accounts/login/",
    {
        "csrfmiddlewaretoken": csrf(page),
        "username": USER,
        "password": PASSWORD,
        "next": "/patients/",
    },
    referer="/accounts/login/",
)
check(
    "demo login succeeds and returns to /patients/", st == 302 and loc.endswith("/patients/"), loc
)
session = [c for c in jar if c.name == "sessionid"]
check("session cookie is HttpOnly", session and session[0].has_nonstandard_attr("HttpOnly"))
if BASE.startswith("https"):
    check("session cookie is HTTPS-only (Secure)", session and session[0].secure)

st, _, page = req(s, "/patients/")
check("signed-in user sees the patient list", st == 200 and f">{USER}<" in page, st)

code = f"P-SMOKE-{int(time.time()) % 1000000}"
st, loc, _ = req(
    s,
    "/patients/",
    {"csrfmiddlewaretoken": csrf(page), "code": code, "sex": "F", "year_of_birth": 1988},
    referer="/patients/",
)
check("register a patient", st == 302 and re.search(r"/patients/\d+/$", loc), loc)
detail = urllib.parse.urlparse(loc).path

st, _, page = req(s, detail)
req(
    s,
    detail,
    {
        "csrfmiddlewaretoken": csrf(page),
        "reason": "Smoke test fever check",
        "temperature_c": "38.6",
        "systolic": "120",
        "diastolic": "80",
    },
    referer=detail,
)
st, _, page = req(s, detail)
check("log a visit and see it on the patient page", "Smoke test fever check" in page)

st, _, dash = req(s, "/dashboard/")
check("dashboard shows the new visit", st == 200 and code in dash, st)

# Clean up: delete the test patient and its visit (the app only allows this
# for P-SMOKE- codes), then confirm it's gone.
m = re.fullmatch(r"/patients/(\d+)/", detail)
if m:
    st, loc, _ = req(
        s,
        f"/patients/{m[1]}/delete-smoke-test/",
        {"csrfmiddlewaretoken": csrf(dash)},
        referer="/dashboard/",
    )
    check("cleanup: test patient deleted", st == 302 and loc.endswith("/patients/"), st)
    st, _, _ = req(s, detail)
    check("cleanup: test patient is gone", st == 404, st)
else:
    check("cleanup: test patient deleted", False, "no patient was created")

st, _, _ = req(s, "/accounts/logout/")
check("logout by GET is rejected (POST only)", st == 405, st)

st, loc, _ = req(s, "/accounts/logout/", {"csrfmiddlewaretoken": csrf(dash)}, referer="/dashboard/")
check("logout redirects to login", st == 302 and "/accounts/login/" in loc, loc)

st, loc, _ = req(s, "/dashboard/")
check("after logout the dashboard is locked again", st == 302 and "/accounts/login/" in loc, loc)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
