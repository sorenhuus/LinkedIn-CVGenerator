"""Turn raw LinkedIn rows into the structure the CV templates use, applying the choices in config.yaml.

No CV text is written here: every word comes from LinkedIn. config.yaml only decides what is
shown, in which order and in how much detail.
"""
import re
from datetime import datetime

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def field(row, *names):
    """First non-empty value among possible column names (LinkedIn has renamed some over time).

    LinkedIn's export turns line breaks into two or more spaces, so those become line breaks again.
    """
    for n in names:
        v = row.get(n)
        if v not in (None, ""):
            return re.sub(r" {2,}", "\n", str(v).replace("\r", "")).strip()
    return ""


def parse_date(text):
    """'Nov 2026', '2026-11', '2026-11-01', '11/2026' or '2026' -> (year, month) or None."""
    text = (text or "").strip()
    if not text:
        return None
    for fmt in ("%b %Y", "%B %Y", "%Y-%m", "%Y-%m-%d", "%m/%Y", "%d %b %Y"):
        try:
            d = datetime.strptime(text, fmt)
            return d.year, d.month
        except ValueError:
            pass
    m = re.search(r"(\d{4})", text)
    return (int(m.group(1)), 0) if m else None


def fmt_date(d):
    if not d:
        return ""
    y, m = d
    return f"{MONTHS[m - 1]} {y}" if m else str(y)


def period(start, end, ongoing_word="Present"):
    s, e = parse_date(start), parse_date(end)
    if not s:
        return fmt_date(e)
    if not e:
        return f"{fmt_date(s)} - {ongoing_word}"
    if s == e:
        return fmt_date(s)
    return f"{fmt_date(s)} - {fmt_date(e)}"


def sort_key(start):
    d = parse_date(start)
    return (d[0], d[1]) if d else (0, 0)


def split_technologies(text):
    """Your LinkedIn descriptions end with 'Technologies: ...'. Split that line out so it can be styled."""
    text = (text or "").strip()
    m = re.search(r"(?:^|\n)\s*Technologies:\s*(.+)$", text, flags=re.S | re.I)
    if not m:
        return " ".join(text.split()), ""
    desc = text[: m.start()].strip()
    return " ".join(desc.split()), " ".join(m.group(1).split()).rstrip(".")


def split_links(text):
    """Pull URLs that sit on their own line out of a description."""
    links = re.findall(r"^\s*(https?://\S+)\s*$", text or "", flags=re.M)
    cleaned = re.sub(r"^\s*https?://\S+\s*$", "", text or "", flags=re.M)
    return cleaned, links


def matches(name, patterns):
    name = name.lower()
    return any(p.lower() in name for p in patterns or [])


def build(data, cfg):
    profile_rows = data.get("PROFILE") or [{}]
    prof = profile_rows[0]

    emails = data.get("EMAIL_ADDRESSES") or []
    primary = next((field(e, "Email Address") for e in emails if field(e, "Primary").lower() in ("yes", "true")), "")
    email = primary or (field(emails[0], "Email Address") if emails else "")

    name = " ".join(x for x in [field(prof, "First Name"), field(prof, "Last Name")] if x)
    headline = field(prof, "Headline")
    person = {
        "name": name,
        "headline": headline,
        "location": field(prof, "Geo Location", "Location"),
        "email": email,
        "linkedin": cfg.get("linkedin_url", ""),
        "photo": cfg.get("photo"),
    }
    summary = field(prof, "Summary").replace("\r", "")

    # --- skills: LinkedIn order (newest first), optionally pinned ones first, capped
    s_cfg = cfg.get("skills", {})
    all_skills = [field(r, "Name", "Skill") for r in data.get("SKILLS") or []]
    all_skills = [s for s in all_skills if s and not matches(s, s_cfg.get("hide"))]
    pinned = [s for p in s_cfg.get("first", []) for s in all_skills if s.lower() == p.lower()]
    skills = pinned + [s for s in all_skills if s not in pinned]
    skills = skills[: s_cfg.get("max", 15)]

    # --- certifications
    c_cfg = cfg.get("certifications", {})
    certs = []
    for r in data.get("CERTIFICATIONS") or []:
        cname = field(r, "Name")
        if not cname or matches(cname, c_cfg.get("hide")):
            continue
        certs.append({
            "name": cname,
            "authority": field(r, "Authority"),
            "issued": fmt_date(parse_date(field(r, "Started On"))),
            "url": field(r, "Url"),
            "_order": next((i for i, p in enumerate(c_cfg.get("order", [])) if p.lower() in cname.lower()), 99),
            "_date": sort_key(field(r, "Started On")),
        })
    certs.sort(key=lambda c: (c["_order"], tuple(-x for x in c["_date"])))
    certs = certs[: c_cfg.get("max", 99)]

    # --- positions, grouped by company in date order (newest first)
    e_cfg = cfg.get("experience", {})
    full_since = int(e_cfg.get("full_detail_since", 0) or 0)
    rows = sorted(data.get("POSITIONS") or [], key=lambda r: sort_key(field(r, "Started On")), reverse=True)
    groups = []
    for r in rows:
        company = field(r, "Company Name", "Company")
        title = field(r, "Title")
        if matches(f"{title} {company}", e_cfg.get("hide")):
            continue
        desc, tech = split_technologies(field(r, "Description"))
        start = parse_date(field(r, "Started On"))
        role = {
            "title": title,
            "period": period(field(r, "Started On"), field(r, "Finished On")),
            "description": desc,
            "technologies": tech,
            "location": field(r, "Location"),
            "_start_year": start[0] if start else 0,
        }
        if groups and groups[-1]["company"] == company:
            groups[-1]["roles"].append(role)
        else:
            groups.append({"company": company, "location": role["location"], "roles": [role]})
    for g in groups:
        newest = max(r["_start_year"] for r in g["roles"])
        g["detail"] = "full" if newest >= full_since else "short"
        g["show"] = True

    # --- projects
    p_cfg = cfg.get("projects", {})
    projects = []
    for r in sorted(data.get("PROJECTS") or [], key=lambda r: sort_key(field(r, "Started On")), reverse=True):
        title = field(r, "Title", "Name")
        if not title or matches(title, p_cfg.get("hide")):
            continue
        text, links = split_links(field(r, "Description"))
        desc, tech = split_technologies(text)
        projects.append({
            "name": title,
            "period": period(field(r, "Started On"), field(r, "Finished On")),
            "description": desc,
            "technologies": tech,
            "link": field(r, "Url") or (links[0] if links else ""),
            "show": True,
            "_order": next((i for i, p in enumerate(p_cfg.get("order", [])) if p.lower() in title.lower()), 99),
        })
    projects.sort(key=lambda p: p["_order"])  # stable: date order within the same rank

    education = [{
        "school": field(r, "School Name", "School"),
        "degree": field(r, "Degree Name", "Degree"),
        "period": period(field(r, "Start Date", "Started On"), field(r, "End Date", "Finished On")).replace(" - Present", ""),
    } for r in data.get("EDUCATION") or []]

    languages = []
    for r in data.get("LANGUAGES") or []:
        lname, level = field(r, "Name", "Language"), field(r, "Proficiency")
        if lname:
            languages.append(f"{lname} ({level.replace(' proficiency', '').lower()})" if level else lname)

    return {
        "person": person,
        "summary": summary,
        "skills": skills,
        "certifications": certs,
        "experience": groups,
        "projects": projects,
        "education": education,
        "languages": languages,
        "labels": cfg.get("labels", {}),
    }
