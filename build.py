"""Build the CV from cv.yaml into out/ as HTML, PDF and Word.

    python build.py              # all three
    python build.py --only pdf   # just one (html, pdf or docx)
"""
import argparse
import base64
import mimetypes
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).parent
OUT = ROOT / "out"


def load_cv():
    with open(ROOT / "cv.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def photo_path(cv):
    name = cv["person"].get("photo")
    if not name:
        return None
    p = ROOT / name
    return p if p.exists() else None


def file_stem(cv):
    return "CV - " + cv["person"]["name"]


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
    """A plain, single-column Word version: recruiters and agencies (e.g. twoday) often want .docx."""
    from docx import Document
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.shared import Cm, Pt, RGBColor

    accent = RGBColor(0x0B, 0x5C, 0xAD)
    muted = RGBColor(0x5B, 0x65, 0x73)

    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(1.8)
        s.left_margin = s.right_margin = Cm(2.0)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    tab_pos = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin

    def heading(text):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = accent

    def line(left, right=None, bold=False, size=None, color=None, after=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(after)
        if right:
            p.paragraph_format.tab_stops.add_tab_stop(tab_pos, WD_TAB_ALIGNMENT.RIGHT)
        r = p.add_run(left)
        r.bold = bold
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
        if right:
            rr = p.add_run("\t" + str(right))
            rr.font.color.rgb = muted
            rr.font.size = Pt(9)
        return p

    person = cv["person"]
    photo = photo_path(cv)
    if photo:
        table = doc.add_table(rows=1, cols=2)
        left, right = table.rows[0].cells
        left.width, right.width = Cm(13), Cm(4)
        right.paragraphs[0].add_run().add_picture(str(photo), width=Cm(3.2))
        target = left
    else:
        target = doc
    p = target.paragraphs[0] if photo else doc.add_paragraph()
    r = p.add_run(person["name"])
    r.bold = True
    r.font.size = Pt(22)
    p = target.add_paragraph()
    r = p.add_run(person["title"])
    r.bold = True
    r.font.size = Pt(12)
    r.font.color.rgb = accent
    if person.get("tagline"):
        target.add_paragraph().add_run(person["tagline"]).font.color.rgb = muted
    contact = " · ".join(x for x in [person.get("location"), person.get("email"),
                                       (person.get("linkedin") or "").replace("https://www.", ""),
                                       person.get("company")] if x)
    cr = target.add_paragraph().add_run(contact)
    cr.font.size = Pt(9)
    cr.font.color.rgb = muted

    heading("Profile")
    for para in cv["profile"].strip().split("\n\n"):
        doc.add_paragraph(" ".join(para.split())).paragraph_format.space_after = Pt(4)

    heading("Skills")
    doc.add_paragraph(" · ".join(cv["skills"]))

    heading("Certifications")
    for c in cv["certifications"]:
        if c.get("show"):
            line(c["name"], c.get("issued"))

    heading("Experience")
    for job in cv["experience"]:
        if not job.get("show") or job.get("detail") != "full":
            continue
        meta = " · ".join(x for x in [job.get("type"), job.get("location")] if x)
        line(job["company"] + (f"  ({meta})" if meta else ""), bold=True, size=11, after=2)
        for r in job["roles"]:
            line(r["title"], r.get("period"), bold=True)
            if r.get("description"):
                doc.add_paragraph(" ".join(r["description"].split())).paragraph_format.space_after = Pt(1)
            if r.get("technologies"):
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(6)
                t = p.add_run("Technologies: " + r["technologies"])
                t.italic = True
                t.font.size = Pt(9)
                t.font.color.rgb = muted

    earlier = [j for j in cv["experience"] if j.get("show") and j.get("detail") == "short"]
    if earlier:
        heading("Earlier experience")
        for job in earlier:
            for r in job["roles"]:
                line(f"{r['title']}, {job['company']}", r.get("period"))

    projects = [p for p in cv.get("projects", []) if p.get("show")]
    if projects:
        heading("Projects & open source")
        for pr in projects:
            line(pr["name"], pr.get("period"), bold=True)
            doc.add_paragraph(" ".join(pr["description"].split())).paragraph_format.space_after = Pt(1)
            if pr.get("link"):
                doc.add_paragraph(pr["link"]).paragraph_format.space_after = Pt(1)
            if pr.get("technologies"):
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(6)
                t = p.add_run("Technologies: " + pr["technologies"])
                t.italic = True
                t.font.size = Pt(9)
                t.font.color.rgb = muted

    heading("Education")
    for e in cv["education"]:
        line(f"{e['degree']}, {e['school']}", e.get("period"))

    heading("Languages")
    doc.add_paragraph(" · ".join(cv["languages"]))

    path = OUT / f"{file_stem(cv)}.docx"
    doc.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["html", "pdf", "docx"])
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    cv = load_cv()
    if not photo_path(cv):
        print(f"Note: no photo found ({cv['person'].get('photo')}); building without one.")

    html_path = build_html(cv)
    if args.only in (None, "html"):
        print("Wrote", html_path.relative_to(ROOT))
    if args.only in (None, "pdf"):
        print("Wrote", build_pdf(cv, html_path).relative_to(ROOT))
    if args.only in (None, "docx"):
        print("Wrote", build_docx(cv).relative_to(ROOT))


if __name__ == "__main__":
    main()
