"""Shared environment, JSON, slug, and stateless LLM helpers."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


def load_workspace_env(project_dir: Path | None = None) -> None:
    """Load environment variables from workspace .env and optional project .env."""
    root_env = WORKSPACE_ROOT / ".env"
    if root_env.is_file():
        load_dotenv(root_env, override=False)
    if project_dir is not None:
        proj_env = project_dir / ".env"
        if proj_env.is_file():
            load_dotenv(proj_env, override=True)


def slugify(value: str, default: str = "screen") -> str:
    """Convert arbitrary screen/project labels into safe lowercase identifiers."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_").lower()
    return cleaned or default


def infer_screen_name(url: str | None = None, figma: str | None = None, explicit: str | None = None) -> str:
    """Derive a clean screen name from explicit flag, URL path, or Figma source."""
    if explicit:
        return slugify(explicit)
    if url:
        parsed = urlparse(url)
        segments = [seg for seg in parsed.path.split("/") if seg]
        if segments:
            return slugify(segments[-1].split(".")[0])
        if parsed.netloc:
            return slugify(parsed.netloc.split(".")[0])
    if figma:
        path = Path(figma)
        return slugify(path.stem if path.suffix else "figma_screen")
    return "home"


def extract_route_path(url_or_source: str) -> str:
    """Extract path (and hash route if present) from a URL for multi-page POM navigation."""
    if not url_or_source.lower().startswith(("http://", "https://")):
        return ""
    parsed = urlparse(url_or_source)
    route = parsed.path or ""
    if parsed.fragment:
        route = f"{route}#{parsed.fragment}"
    return "" if route in ("", "/") else route


def is_auth_screen(screen_name: str, elements: list[Any]) -> bool:
    """Return True if the screen represents a login/authentication form."""
    name_low = screen_name.lower()
    if any(tok in name_low for tok in ("login", "signin", "sign_in", "auth")):
        return True
    return any(getattr(el, "element_type", None) == "password" for el in elements)


def write_json(path: Path, payload: Any) -> Path:
    """Serialize Pydantic models or raw Python dicts/lists to UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(payload, "model_dump"):
        data = payload.model_dump()
    elif isinstance(payload, list):
        data = [item.model_dump() if hasattr(item, "model_dump") else item for item in payload]
    else:
        data = payload
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def read_json(path: Path) -> Any:
    """Read UTF-8 JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


TIER_MODEL_DEFAULTS: dict[str, dict[str, list[str]]] = {
    "free": {
        "easy": ["gemini-2.5-flash-lite", "gemini-2.5-flash"],
        "complex": ["gemini-2.5-flash", "gemini-2.5-flash-lite"],
    },
    "paid": {
        "easy": ["gemini-2.5-flash", "gemini-2.5-flash-lite"],
        "complex": ["gemini-2.5-pro", "gemini-2.5-flash"],
    },
}


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def resolve_model_candidates(complexity: str = "easy") -> tuple[str, list[str]]:
    """Resolve (tier, ordered_model_candidates) from env vars for easy vs complex tasks."""
    tier = os.environ.get("LLM_TIER", "free").strip().lower()
    if tier not in TIER_MODEL_DEFAULTS:
        tier = "free"

    level = "complex" if complexity == "complex" else "easy"
    specific_env = "LLM_MODEL_COMPLEX" if level == "complex" else "LLM_MODEL_EASY"
    specific_model = os.environ.get(specific_env, "").strip()
    global_model = os.environ.get("LLM_MODEL", "").strip()

    defaults = TIER_MODEL_DEFAULTS[tier][level]
    candidates: list[str] = []
    for m in [specific_model, global_model, *defaults]:
        if m and m not in candidates:
            candidates.append(m)
    return tier, candidates


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    complexity: str = "easy",
    timeout_s: float = 60.0,
) -> Any:
    """Perform a stateless chat completion call with tier-based routing and 429 fallback."""
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("LLM_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY or LLM_API_KEY is not set. Configure .env or run with --dry-run.")

    base_url = os.environ.get(
        "LLM_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    ).rstrip("/")
    tier, candidates = resolve_model_candidates(complexity=complexity)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    last_exc: Exception | None = None
    with httpx.Client(timeout=timeout_s) as client:
        for idx, model in enumerate(candidates):
            body = {
                "model": model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = client.post(f"{base_url}/chat/completions", headers=headers, json=body)
            if resp.status_code == 429 and idx + 1 < len(candidates):
                print(f"[llm] 429 rate-limit on {model} (tier={tier}); falling back to {candidates[idx + 1]}")
                last_exc = httpx.HTTPStatusError("Rate limited (429)", request=resp.request, response=resp)
                continue
            resp.raise_for_status()
            data = resp.json()
            usage = data.get("usage") or {}
            if usage:
                print(
                    f"[llm] tier={tier} task={complexity} model={model} "
                    f"tokens(in={usage.get('prompt_tokens', '?')}, out={usage.get('completion_tokens', '?')}, "
                    f"total={usage.get('total_tokens', '?')})"
                )
            else:
                print(f"[llm] tier={tier} task={complexity} model={model}")
            content = data["choices"][0]["message"]["content"]
            return json.loads(_strip_json_fences(content))

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No LLM model candidates resolved.")
