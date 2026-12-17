"""Build the CV from your LinkedIn data into out/ as PDF, Word and HTML.

    python build.py --api                 # fetch fresh data from LinkedIn (token in .env)
    python build.py --zip Basic_LinkedInDataExport.zip   # or use LinkedIn's data-export ZIP
    python build.py                       # rebuild from the last fetched data (data/linkedin.json)
    python build.py --only pdf            # just one format (html, pdf or docx)
"""
import argparse
import base64
import json
import mimetypes
import os
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

import linkedin_source
import linkedin_to_cv

ROOT = Path(__file__).parent
OUT = ROOT / "out"
CACHE = ROOT / "data" / "linkedin.json"


def read_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def get_data(args):
    if args.api:
        read_env()
        token = os.environ.get("LINKEDIN_ACCESS_TOKEN")
        if not token:
            raise SystemExit("No LINKEDIN_ACCESS_TOKEN in .env. See README, 'Set up the LinkedIn API'.")
        data = linkedin_source.fetch_api(token)
    elif args.zip:
        data = linkedin_source.load_zip(args.zip)
    else:
        if not CACHE.exists():
            raise SystemExit("No LinkedIn data yet. Run with --api or --zip first.")
        return json.loads(CACHE.read_text(encoding="utf-8"))
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    counts = ", ".join(f"{k.lower()} {len(v)}" for k, v in data.items())
    print(f"Fetched from LinkedIn: {counts}")
    return data


def photo_path(cv):
    name = cv["person"].get("photo")
    if not name:
        return None
    p = ROOT / name
    return p if p.exists() else None


def file_stem(cv):
    return "CV - " + (cv["person"]["name"] or "LinkedIn")


def build_html(cv):
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    css = (ROOT / "templates" / "style.css").read_text(encoding="utf-8")
    photo = photo_path(cv)
    photo_uri = None
    if photo:
        mime = mimetypes.guess_type(photo.name)[0] or "image/jpeg"
        photo_uri = f"data:{mime};base64," + base64.b64encode(photo.read_bytes()).decode()
    html = env.get_template("cv.html.j2").render(css=css, photo=photo_uri, **cv)
    path = OUT / f"{file_stem(cv)}.html"
    path.write_text(html, encoding="utf-8")
    return path


def build_pdf(cv, html_path):
    from playwright.sync_api import sync_playwright

    path = OUT / f"{file_stem(cv)}.pdf"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri())
        page.pdf(path=str(path), format="A4", print_background=True, prefer_css_page_size=True)
        browser.close()
    return path


def build_docx(cv):
    """A plain, single-column Word version: agencies (e.g. twoday) often want .docx."""
    from docx import Document
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.shared import Cm, Pt, RGBColor

    accent = RGBColor(0x0B, 0x5C, 0xAD)
    muted = RGBColor(0x5B, 0x65, 0x73)

    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(1.8)
        s.left_margin = s.right_margin = Cm(2.0)
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    sec = doc.sections[0]
    tab_pos = sec.page_width - sec.left_margin - sec.right_margin

    def heading(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = accent

    def line(left, right=None, bold=False, size=None, after=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(after)
        if right:
            p.paragraph_format.tab_stops.add_tab_stop(tab_pos, WD_TAB_ALIGNMENT.RIGHT)
        r = p.add_run(left)
        r.bold = bold
        if size:
            r.font.size = Pt(size)
        if right:
            rr = p.add_run("\t" + str(right))
            rr.font.color.rgb = muted
            rr.font.size = Pt(9)

    def para(text, after=1):
        doc.add_paragraph(text).paragraph_format.space_after = Pt(after)

    def tech(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(6)
        t = p.add_run("Technologies: " + text)
        t.italic = True
        t.font.size = Pt(9)
        t.font.color.rgb = muted

    person = cv["person"]
    photo = photo_path(cv)
    if photo:
        table = doc.add_table(rows=1, cols=2)
        left, right = table.rows[0].cells
        left.width, right.width = Cm(13), Cm(4)
        right.paragraphs[0].add_run().add_picture(str(photo), width=Cm(3.2))
        target, first = left, left.paragraphs[0]
    else:
        target, first = doc, doc.add_paragraph()
    r = first.add_run(person["name"])
    r.bold = True
    r.font.size = Pt(22)
    if person.get("headline"):
        r = target.add_paragraph().add_run(person["headline"])
        r.bold = True
        r.font.size = Pt(12)
        r.font.color.rgb = accent
    contact = " · ".join(x for x in [person.get("location"), person.get("email"),
                                       (person.get("linkedin") or "").replace("https://www.", "")] if x)
    cr = target.add_paragraph().add_run(contact)
    cr.font.size = Pt(9)
    cr.font.color.rgb = muted

    if cv["summary"]:
        heading("Profile")
        for p in cv["summary"].split("\n"):
            if p.strip():
                para(p.strip(), after=4)

    if cv["skills"]:
        heading("Skills")
        para(" · ".join(cv["skills"]))

    if cv["certifications"]:
        heading("Certifications")
        for c in cv["certifications"]:
            line(c["name"], c.get("issued"))

    heading("Experience")
    for job in cv["experience"]:
        if job["detail"] != "full":
            continue
        line(job["company"] + (f"  ({job['location']})" if job.get("location") else ""), bold=True, size=11, after=2)
        for r in job["roles"]:
            line(r["title"], r.get("period"), bold=True)
            if r.get("description"):
                para(r["description"])
            if r.get("technologies"):
                tech(r["technologies"])

    earlier = [j for j in cv["experience"] if j["detail"] == "short"]
    if earlier:
        heading("Earlier experience")
        for job in earlier:
            for r in job["roles"]:
                line(f"{r['title']}, {job['company']}", r.get("period"))

    if cv["projects"]:
        heading("Projects & open source")
        for pr in cv["projects"]:
            line(pr["name"], pr.get("period"), bold=True)
            if pr.get("description"):
                para(pr["description"])
            if pr.get("link"):
                para(pr["link"])
            if pr.get("technologies"):
                tech(pr["technologies"])

    if cv["education"]:
        heading("Education")
        for e in cv["education"]:
            line(", ".join(x for x in [e["degree"], e["school"]] if x), e.get("period"))

    if cv["languages"]:
        heading("Languages")
        para(" · ".join(cv["languages"]))

    path = OUT / f"{file_stem(cv)}.docx"
    doc.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--api", action="store_true", help="fetch fresh data from the LinkedIn API")
    src.add_argument("--zip", help="LinkedIn data-export ZIP (or folder with its CSV files)")
    ap.add_argument("--only", choices=["html", "pdf", "docx"])
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
    cv = linkedin_to_cv.build(get_data(args), cfg)

    OUT.mkdir(exist_ok=True)
    if not photo_path(cv):
        print(f"Note: no photo found ({cfg.get('photo')}); building without one.")
    html_path = build_html(cv)
    if args.only in (None, "html"):
        print("Wrote", html_path.relative_to(ROOT))
    if args.only in (None, "pdf"):
        print("Wrote", build_pdf(cv, html_path).relative_to(ROOT))
    if args.only in (None, "docx"):
        print("Wrote", build_docx(cv).relative_to(ROOT))


if __name__ == "__main__":
    main()
