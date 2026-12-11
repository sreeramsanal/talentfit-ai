"""Extract structured resume fields from plain text via Gemini + Pydantic."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field, ValidationError

load_dotenv(find_dotenv())

PROVIDER = "Gemini"
DEFAULT_MODEL = "gemini-3.5-flash"

SYSTEM_PROMPT = (
    "You extract structured candidate profile fields from resume text. "
    "Reply with JSON only. Do not invent employers or degrees that are not in the text. "
    "If a field is missing, use null for optional strings, [] for skills, or 0 for years "
    "when nothing can be inferred."
)


class ResumeProfile(BaseModel):
    name: Optional[str] = Field(default=None, description="Candidate full name")
    email: Optional[str] = Field(default=None, description="Email if present")
    phone: Optional[str] = Field(default=None, description="Phone if present")
    skills: List[str] = Field(default_factory=list, description="Skills and technologies")
    years_experience: float = Field(
        default=0, description="Approximate total years of experience"
    )
    education_summary: str = Field(
        default="unknown", description="Short education summary"
    )
    experience_summary: str = Field(
        default="unknown", description="2–4 sentence career summary"
    )
    filename: str = Field(default="", description="Source filename")


SCHEMA_HINT = json.dumps(ResumeProfile.model_json_schema(), indent=2)


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _gemini_complete(messages: List[Dict[str, str]], model: str) -> str:
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY in .env")

    system = next((m["content"] for m in messages if m["role"] == "system"), None)
    chat_msgs = [m for m in messages if m["role"] != "system"]
    contents = []
    for msg in chat_msgs:
        role = "user" if msg["role"] == "user" else "model"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])])
        )

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=90_000),
    )

    def _call(with_thinking: bool):
        kwargs: Dict[str, Any] = {
            "system_instruction": system,
            "temperature": 0,
            "max_output_tokens": 2048,
        }
        if with_thinking:
            kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_budget=0,
                include_thoughts=False,
            )
        return client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**kwargs),
        )

    try:
        try:
            response = _call(with_thinking=True)
        except Exception as first_exc:  # noqa: BLE001
            if "INVALID_ARGUMENT" in str(first_exc):
                response = _call(with_thinking=False)
            else:
                raise
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Gemini call failed ({model}): {exc}") from exc

    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("Gemini returned an empty response.")
    return text


def extract_resume(
    raw_text: str,
    filename: str = "",
    model: str = DEFAULT_MODEL,
) -> ResumeProfile:
    """Resume text → Gemini JSON → validated ResumeProfile."""
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Resume text is empty.")

    # Cap very long resumes to stay within free-tier limits.
    if len(text) > 12_000:
        text = text[:12_000] + "\n…[truncated]"

    user_prompt = (
        "Extract a candidate profile as JSON matching this schema:\n"
        f"{SCHEMA_HINT}\n\n"
        "Rules:\n"
        "- skills: list distinct technologies/tools (short strings).\n"
        "- years_experience: number (use 0 if unknown).\n"
        "- Set filename to the value provided below.\n"
        f"- filename value: {filename or 'unknown'}\n\n"
        f"Resume text:\n{text}"
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    reply = _gemini_complete(messages, model)
    try:
        data: Dict[str, Any] = json.loads(_strip_code_fence(reply))
        data["filename"] = filename or data.get("filename") or ""
        if isinstance(data.get("skills"), str):
            data["skills"] = [s.strip() for s in data["skills"].split(",") if s.strip()]
        return ResumeProfile.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ValueError(
            f"Could not parse model output as a resume profile: {exc}\nRaw: {reply}"
        ) from exc
