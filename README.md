# LinkedIn CV Generator

Builds my CV as PDF, Word and HTML from my own LinkedIn profile. All text comes from LinkedIn;
`config.yaml` only decides what is shown, in which order and in how much detail.
Update LinkedIn, run the script, get a fresh CV.

## One-time setup (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

## Get the data from LinkedIn

Two ways; both give the same result.

### A. LinkedIn API (automatic)

LinkedIn's Member Data Portability API lets members in the EU/EEA fetch their own data. Set it up once:

1. Create an app at <https://www.linkedin.com/developers/apps> (LinkedIn needs a company page to attach it to, e.g. Huus Consulting).
2. On the app's **Products** tab, request **Member Data Portability API (Member)**.
3. When it is approved, open the **OAuth Token Generator Tool**, pick the app and generate a token.
4. Copy `.env.example` to `.env` and paste the token after `LINKEDIN_ACCESS_TOKEN=`.

Then:

```powershell
python build.py --api
```

The first time, LinkedIn may answer "not ready" for some parts while it builds your snapshot; that can take 20+ minutes. Tokens expire: when the script says 401, generate a new one.

### B. Data export ZIP (manual)

LinkedIn → Settings → Data privacy → **Get a copy of your data** → pick the larger archive. When the e-mail arrives (10 minutes to a day), download the ZIP and run:

```powershell
python build.py --zip Basic_LinkedInDataExport_12-17-2026.zip
```

Either way the data is saved in `data/linkedin.json`, so after that `python build.py` rebuilds without fetching again (handy while you tweak `config.yaml` or the layout).

## Output

Files land in `out/`: the designed PDF, a plain Word version for agencies, and the HTML. `--only pdf` (or `docx`, `html`) builds one.

## Your choices: config.yaml

- **photo**: put `photo.jpg` next to `config.yaml`.
- **skills**: how many, and which come first.
- **certifications**: how many, which first, which to hide.
- **experience.full_detail_since**: companies with a role from this year on get full text; older ones become one line each.
- **hide** lists: leave out roles, projects or skills by name.

Colours and fonts: `templates/style.css`. Layout: `templates/cv.html.j2`.

## How the text is used

- Headline, About, positions, projects, certifications, skills, education and languages come straight from the profile.
- A line starting `Technologies:` in a description is shown in smaller type under it.
- A URL on its own line in a project description becomes the project's link.
- Not in LinkedIn's data, so set in `config.yaml`: the profile URL and the photo.
