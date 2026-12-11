"""
ResumeMatch — upload resumes, extract profiles, rank by skills / JD.
"""

from __future__ import annotations

import csv
import html
import io
import os
from pathlib import Path
from typing import List

import streamlit as st
from dotenv import find_dotenv, load_dotenv

from match import parse_skills_input, rank_profiles, results_to_csv_rows, skills_from_jd
from pdf_extract import extract_text_from_bytes
from resume_extract import DEFAULT_MODEL, ResumeProfile, extract_resume

load_dotenv(find_dotenv())

MODELS = [
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
]
STYLES_PATH = Path(__file__).resolve().parent / "styles.css"


def _has_gemini_key() -> bool:
    value = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(value) and "your-" not in value.lower() and "REPLACE" not in value


def _inject_css() -> None:
    css = STYLES_PATH.read_text(encoding="utf-8") if STYLES_PATH.exists() else ""
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def init_state() -> None:
    if "profiles" not in st.session_state:
        st.session_state.profiles: List[ResumeProfile] = []
    if "ranked" not in st.session_state:
        st.session_state.ranked = []
    if "required_skills" not in st.session_state:
        st.session_state.required_skills = []
    if "parse_errors" not in st.session_state:
        st.session_state.parse_errors = []


def clear_session() -> None:
    st.session_state.profiles = []
    st.session_state.ranked = []
    st.session_state.required_skills = []
    st.session_state.parse_errors = []


def _badge_class(pct: float) -> str:
    if pct >= 70:
        return ""
    if pct >= 40:
        return "mid"
    return "low"


def _chips(items: List[str], kind: str) -> str:
    if not items:
        return '<span class="rm-chip neutral">None</span>'
    return "".join(
        f'<span class="rm-chip {kind}">{html.escape(s)}</span>' for s in items
    )


def render_card(result, index: int) -> None:
    p = result.profile
    name = html.escape(p.name or "Unknown candidate")
    meta_bits = []
    if p.email:
        meta_bits.append(html.escape(p.email))
    if p.years_experience:
        meta_bits.append(f"{p.years_experience:g} yrs exp")
    if p.filename:
        meta_bits.append(html.escape(p.filename))
    meta = " · ".join(meta_bits) if meta_bits else "No contact on file"
    summary = html.escape(p.experience_summary or "")
    delay = min(index * 0.05, 0.35)
    badge_cls = _badge_class(result.match_pct)
    st.markdown(
        f"""
        <div class="rm-card" style="animation-delay:{delay:.2f}s">
          <div class="rm-card-top">
            <div>
              <p class="rm-name">{name}</p>
              <div class="rm-meta">{meta}</div>
            </div>
            <div class="rm-badge {badge_cls}">{result.match_pct:g}%</div>
          </div>
          <p class="rm-summary">{summary}</p>
          <div class="rm-chip-label">Matched</div>
          <div class="rm-chips">{_chips(result.matched_skills, "ok")}</div>
          <div class="rm-chip-label">Missing</div>
          <div class="rm-chips">{_chips(result.missing_skills, "miss")}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def parse_uploads(files, model: str) -> None:
    profiles: List[ResumeProfile] = list(st.session_state.profiles)
    existing = {p.filename for p in profiles}
    errors: List[str] = []
    progress = st.progress(0.0, text="Parsing resumes…")
    total = len(files)
    for i, f in enumerate(files):
        name = f.name or f"file-{i}"
        progress.progress((i) / max(total, 1), text=f"Parsing {name}…")
        if name in existing:
            continue
        try:
            text = extract_text_from_bytes(f.getvalue(), name)
            profile = extract_resume(text, filename=name, model=model)
            profiles.append(profile)
            existing.add(name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
    progress.progress(1.0, text="Done")
    st.session_state.profiles = profiles
    st.session_state.parse_errors = errors
    st.session_state.ranked = []


def run_rank(criteria: str, model: str, min_pct: float) -> None:
    criteria = (criteria or "").strip()
    if not criteria:
        st.warning("Enter required skills or a short job description.")
        return
    if not st.session_state.profiles:
        st.warning(
            "Upload your files, then click **Parse resumes** before ranking candidates."
        )
        return
    with st.spinner("Scoring candidates…"):
        required = skills_from_jd(criteria, model=model)
        if not required:
            required = parse_skills_input(criteria)
        st.session_state.required_skills = required
        st.session_state.ranked = rank_profiles(
            st.session_state.profiles, required, min_pct=min_pct
        )


def main() -> None:
    st.set_page_config(
        page_title="ResumeMatch",
        page_icon="📄",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    _inject_css()
    init_state()

    st.markdown(
        """
        <div class="rm-hero">
          <p class="rm-brand">ResumeMatch</p>
          <p class="rm-tagline">Screen talent against the role you need.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("### Settings")
        model = st.selectbox("Model", MODELS, index=0)
        min_pct = st.slider("Min match %", 0, 100, 0, 5)
        st.button("Clear session", on_click=clear_session, use_container_width=True)

    if not _has_gemini_key():
        st.error("Add `GEMINI_API_KEY` to `.env`, then refresh.")
        st.stop()

    left, right = st.columns(2, gap="large")

    with left:
        st.markdown('<p class="rm-section-label">Upload resumes</p>', unsafe_allow_html=True)
        st.caption("PDF or TXT · text-based PDFs only (no OCR). Try files in `samples/`.")
        files = st.file_uploader(
            "Resumes",
            type=["pdf", "txt"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )
        if st.button("Parse resumes", use_container_width=True, type="primary"):
            if not files:
                st.warning("Choose one or more resume files.")
            else:
                parse_uploads(files, model)
                if st.session_state.profiles:
                    st.success(f"Parsed {len(st.session_state.profiles)} resume(s).")
                for err in st.session_state.parse_errors:
                    st.error(err)
        elif st.session_state.profiles:
            st.info(f"{len(st.session_state.profiles)} profile(s) in session.")

    with right:
        st.markdown(
            '<p class="rm-section-label">What are you hiring for?</p>',
            unsafe_allow_html=True,
        )
        criteria = st.text_area(
            "Skills or JD",
            height=140,
            placeholder="e.g. Python, FastAPI, Docker\n— or paste a short job description —",
            label_visibility="collapsed",
        )
        if st.button("Rank candidates", use_container_width=True, type="primary"):
            run_rank(criteria, model, float(min_pct))
        if st.session_state.required_skills:
            st.caption(
                "Required skills: " + ", ".join(st.session_state.required_skills)
            )

    ranked = st.session_state.ranked
    if ranked:
        st.markdown(
            f"""
            <div class="rm-results-head">
              <h2 class="rm-results-title">Results</h2>
              <div class="rm-results-meta">{len(ranked)} candidate(s)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        for i, result in enumerate(ranked):
            render_card(result, i)

        rows = results_to_csv_rows(ranked)
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        st.download_button(
            "Download CSV",
            data=buf.getvalue(),
            file_name="resumematch_results.csv",
            mime="text/csv",
        )
    elif st.session_state.profiles and not ranked:
        st.caption("Profiles ready — enter skills or a JD, then Rank candidates.")


if __name__ == "__main__":
    main()
