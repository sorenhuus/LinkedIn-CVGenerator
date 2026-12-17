"""Get your own LinkedIn data, either from the Member Data Portability API or from a data-export ZIP.

Both give the same shape: {domain: [row, ...]}, where a row is a dict with LinkedIn's own
column names ("Company Name", "Title", "Started On", ...). The API returns the same columns
as the CSV files in the export, so the rest of the code does not care where the data came from.
"""
import csv
import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

API_URL = "https://api.linkedin.com/rest/memberSnapshotData"
API_VERSION = "202312"  # the only version this endpoint accepts

# domain -> file name in the data-export ZIP
DOMAINS = {
    "PROFILE": "Profile.csv",
    "POSITIONS": "Positions.csv",
    "SKILLS": "Skills.csv",
    "CERTIFICATIONS": "Certifications.csv",
    "PROJECTS": "Projects.csv",
    "EDUCATION": "Education.csv",
    "LANGUAGES": "Languages.csv",
    "EMAIL_ADDRESSES": "Email Addresses.csv",
}


class NotReady(Exception):
    """LinkedIn has not built the snapshot for this domain yet (normal the first time)."""


def _get(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "LinkedIn-Version": API_VERSION,
        "X-Restli-Protocol-Version": "2.0.0",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_domain(domain, token):
    rows, start = [], 0
    while True:
        q = urllib.parse.urlencode({"q": "criteria", "domain": domain, "start": start})
        try:
            data = _get(f"{API_URL}?{q}", token)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            if e.code == 404 or "No data found" in body:
                if start == 0:
                    raise NotReady(domain) from None
                break  # past the last page
            if e.code == 401:
                raise SystemExit("LinkedIn says the token is invalid or expired (401). Make a new one, see README.")
            raise SystemExit(f"LinkedIn API error {e.code} for {domain}: {body[:300]}")
        for el in data.get("elements", []):
            rows.extend(el.get("snapshotData") or [])
        links = (data.get("paging") or {}).get("links") or []
        if not any(link.get("rel") == "next" for link in links):
            break
        start += 1
        time.sleep(0.2)
    return rows


def fetch_api(token):
    result, waiting = {}, []
    for domain in DOMAINS:
        try:
            result[domain] = fetch_domain(domain, token)
        except NotReady:
            result[domain] = []
            waiting.append(domain)
    if waiting:
        print("Not ready yet at LinkedIn (try again later; the first time can take 20+ minutes):", ", ".join(waiting))
    return result


def load_zip(path):
    """Read LinkedIn's 'Get a copy of your data' ZIP (or a folder with the unpacked CSV files)."""
    path = Path(path)
    result = {}

    def read(name, text):
        # LinkedIn sometimes puts a 'Notes:' block above the header; skip to the real header line
        lines = text.lstrip("\ufeff").splitlines()
        for i, line in enumerate(lines):
            if line and not line.startswith("Notes") and "," in line and not line.startswith('"When'):
                lines = lines[i:]
                break
        return list(csv.DictReader(io.StringIO("\n".join(lines))))

    if path.is_dir():
        files = {p.name: p.read_text(encoding="utf-8") for p in path.rglob("*.csv")}
    else:
        with zipfile.ZipFile(path) as z:
            files = {Path(n).name: z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".csv")}

    for domain, name in DOMAINS.items():
        result[domain] = read(name, files[name]) if name in files else []
    return result
