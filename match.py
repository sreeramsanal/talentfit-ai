"""Score and rank resume profiles against required skills or a short JD."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence

from resume_extract import ResumeProfile, _gemini_complete, DEFAULT_MODEL


@dataclass(frozen=True)
class MatchResult:
    profile: ResumeProfile
    match_pct: float
    matched_skills: List[str]
    missing_skills: List[str]
    required_skills: List[str]


def parse_skills_input(text: str) -> List[str]:
    """Split comma/newline/semicolon lists into normalized skill tokens."""
    raw = (text or "").strip()
    if not raw:
        return []
    parts = re.split(r"[,;\n|/]+", raw)
    skills: List[str] = []
    seen = set()
    for part in parts:
        skill = _norm(part)
        if not skill or skill in seen:
            continue
        seen.add(skill)
        skills.append(part.strip())
    return skills


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _skill_aliases(skill: str) -> set[str]:
    n = _norm(skill)
    aliases = {n, n.replace(".", ""), n.replace("-", " "), n.replace(" ", "")}
    # Light synonym map for demo queries
    synonyms = {
        "js": {"javascript"},
        "javascript": {"js"},
        "ts": {"typescript"},
        "typescript": {"ts"},
        "postgres": {"postgresql", "psql"},
        "postgresql": {"postgres"},
        "ml": {"machine learning"},
        "machine learning": {"ml"},
        "react.js": {"react"},
        "reactjs": {"react"},
        "node": {"nodejs", "node.js"},
        "nodejs": {"node", "node.js"},
        "node.js": {"node", "nodejs"},
    }
    aliases |= synonyms.get(n, set())
    return {_norm(a) for a in aliases if a}


def score_profile(profile: ResumeProfile, required: Sequence[str]) -> MatchResult:
    """Overlap score: matched / required. Empty required → 0%."""
    req = [r for r in required if _norm(r)]
    if not req:
        return MatchResult(
            profile=profile,
            match_pct=0.0,
            matched_skills=[],
            missing_skills=[],
            required_skills=[],
        )

    profile_skills = list(profile.skills or [])
    profile_norms: List[set[str]] = [_skill_aliases(s) for s in profile_skills]
    # Also search summary text for soft hits
    blob = _norm(
        " ".join(
            [
                " ".join(profile_skills),
                profile.experience_summary or "",
                profile.education_summary or "",
            ]
        )
    )

    matched: List[str] = []
    missing: List[str] = []
    for req_skill in req:
        aliases = _skill_aliases(req_skill)
        hit = False
        for pset in profile_norms:
            if aliases & pset:
                hit = True
                break
        if not hit:
            for alias in aliases:
                if alias and alias in blob:
                    hit = True
                    break
        if hit:
            matched.append(req_skill)
        else:
            missing.append(req_skill)

    pct = round(100.0 * len(matched) / len(req), 1)
    return MatchResult(
        profile=profile,
        match_pct=pct,
        matched_skills=matched,
        missing_skills=missing,
        required_skills=list(req),
    )


def rank_profiles(
    profiles: Sequence[ResumeProfile],
    required: Sequence[str],
    min_pct: float = 0.0,
) -> List[MatchResult]:
    scored = [score_profile(p, required) for p in profiles]
    scored = [s for s in scored if s.match_pct >= min_pct]
    scored.sort(key=lambda s: (-s.match_pct, (s.profile.name or "").lower()))
    return scored


def skills_from_jd(jd_text: str, model: str = DEFAULT_MODEL) -> List[str]:
    """
    If the user pasted a longer JD, ask Gemini for a short required-skills list,
    then fall back to parse_skills_input on failure.
    """
    text = (jd_text or "").strip()
    if not text:
        return []
    # Short comma lists — treat as skills directly
    if len(text) < 120 and ("\n" not in text):
        return parse_skills_input(text)

    prompt = (
        "From this job description, list 5–12 required technical skills as a JSON "
        'array of short strings, e.g. ["Python", "FastAPI"]. JSON only.\n\n'
        f"Job description:\n{text[:4000]}"
    )
    try:
        reply = _gemini_complete(
            [
                {
                    "role": "system",
                    "content": "You extract hiring skill lists. Reply with JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            model,
        )
        cleaned = reply.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        data = json.loads(cleaned)
        if isinstance(data, dict):
            data = data.get("skills") or data.get("required_skills") or []
        if not isinstance(data, list):
            return parse_skills_input(text)
        skills = [str(x).strip() for x in data if str(x).strip()]
        return skills or parse_skills_input(text)
    except Exception:  # noqa: BLE001 — fall back to naive split
        return parse_skills_input(text)


def results_to_csv_rows(results: Sequence[MatchResult]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for r in results:
        p = r.profile
        rows.append(
            {
                "match_pct": r.match_pct,
                "name": p.name or "",
                "email": p.email or "",
                "phone": p.phone or "",
                "years_experience": p.years_experience,
                "matched_skills": ", ".join(r.matched_skills),
                "missing_skills": ", ".join(r.missing_skills),
                "all_skills": ", ".join(p.skills or []),
                "experience_summary": p.experience_summary or "",
                "filename": p.filename or "",
            }
        )
    return rows
