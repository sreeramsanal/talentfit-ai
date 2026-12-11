# ResumeMatch — resume screening POC

Internal / client POC: upload resume PDFs, extract structured profiles with Gemini, then **rank candidates** by required skills or a short job description.

## Features

- Multi-file upload (PDF or TXT) — parsed **in memory** (no disk/DB storage)
- Gemini → structured profile (name, contact, skills, experience)
- Skill / JD matching with match %, matched & missing skills
- Polished Streamlit UI (ResumeMatch)
- CSV download of ranked results

## Setup (local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env` (https://aistudio.google.com/apikey).

```bash
streamlit run app.py
```

## Sample resumes

Use the fictional candidates in [`samples/`](samples/) (PDF preferred; TXT also works):

| File | Profile |
|------|---------|
| `01_alex_chen_backend.pdf` | Python, FastAPI, PostgreSQL, Docker |
| `02_jordan_lee_frontend.pdf` | React, TypeScript, CSS, a11y |
| `03_samir_patel_fullstack.pdf` | Python + React + AWS |
| `04_morgan_rivera_data.pdf` | Python, pandas, ML |

### How to test

1. Click **Upload resumes** and select all four PDFs from `samples/`.
2. Click **Parse resumes** — wait until profiles are in session.
3. Try these queries in **What are you hiring for?** then **Rank candidates**:

| Try this | Expect roughly |
|----------|----------------|
| `Python, FastAPI, Docker` | Alex (backend) highest; Samir (full-stack) also strong |
| `React, TypeScript` | Jordan (frontend) highest; Samir next |
| `Need a data scientist with pandas and ML experience` | Morgan (data/ML) first |

4. Optional: download CSV of the ranked list.
5. **Clear session** in the sidebar to reset.

**Note:** MVP supports **text-based PDFs** (and `.txt`). Scanned image-only PDFs need OCR (out of scope).

## Deploy — Streamlit Community Cloud

This LMS item expects a **live URL**.

1. Push this folder to a **GitHub** repository (this folder as repo root, or keep path `resume_screener_submission/`).
2. Open https://share.streamlit.io → **New app**.
3. Select the repo and branch.
4. **Main file path:** `app.py` (or `resume_screener_submission/app.py` if the app is in a subfolder).
5. Under **Advanced settings / Secrets**, add:

```toml
GEMINI_API_KEY = "your-real-key"
```

6. Deploy. Copy the `https://….streamlit.app` URL into the LMS submission.
7. Graders: download sample PDFs from the repo `samples/` folder, then upload them in the live app (Cloud cannot see your laptop disk).

Never commit `.env`. Cloud installs packages from `requirements.txt`.

## Files

| File | Purpose |
|------|---------|
| `app.py` | Streamlit UI |
| `pdf_extract.py` | PDF/TXT → text (in memory) |
| `resume_extract.py` | Gemini → `ResumeProfile` |
| `match.py` | Skill / JD scoring & ranking |
| `styles.css` | Custom product UI |
| `samples/` | Demo resumes |
| `.streamlit/config.toml` | Light theme + minimal toolbar |

## Live demo

_Add your Streamlit Cloud URL here after deploy._
