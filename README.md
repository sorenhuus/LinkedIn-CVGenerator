# LinkedIn CV Generator

Builds my CV as PDF, Word and HTML from one file, `cv.yaml`, so it comes out the same every time.

## Use

One-time setup (Windows, PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
```

Then, whenever the CV changes:

```powershell
.venv\Scripts\activate
python build.py
```

The files land in `out/`:

- `CV - Søren Huus Rasmussen.pdf`: the designed two-column version
- `CV - Søren Huus Rasmussen.docx`: plain single-column Word, for agencies that want .docx
- `CV - Søren Huus Rasmussen.html`: open in a browser to preview

`python build.py --only pdf` (or `docx`, `html`) builds just one.

## Change the content

Everything is in `cv.yaml`:

- **Photo:** put `photo.jpg` next to `cv.yaml`. Without it the CV is built without a photo.
- **Show or hide:** every certification, role and project has `show: true/false`.
- **Detail:** a company with `detail: full` gets description and technologies; `detail: short` becomes one line under *Earlier experience*.
- **Order:** the order in the file is the order in the CV.

Colours and fonts are in `templates/style.css` (the variables at the top), the layout in `templates/cv.html.j2`.
