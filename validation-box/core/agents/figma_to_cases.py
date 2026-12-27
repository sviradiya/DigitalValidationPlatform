"""Agent 1 (Design Spec): Convert Figma specs or live ScreenSpec into TestRail CSV."""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

import httpx

from core import figma_trimmer
from core.contracts.ui_schema import ScreenSpec, TestCase, UIElement
from core.utils import call_llm_json, is_auth_screen, slugify, write_json

CSV_COLUMNS = [
    "Title",
    "Sections Hierarchy",
    "Type",
    "Priority",
    "Preconditions",
    "Steps",
    "Expected Result",
]

FIGMA_ROLE_HINTS = {
    "button": "button",
    "btn": "button",
    "submit": "button",
    "input": "textbox",
    "field": "textbox",
    "textbox": "textbox",
    "select": "combobox",
    "dropdown": "combobox",
    "checkbox": "checkbox",
    "radio": "radio",
    "link": "link",
    "alert": "alert",
    "error": "alert",
    "toast": "alert",
}


def _parse_figma_url(figma_url: str) -> tuple[str, str]:
    """Extract (file_key, node_id) from a Figma design/file URL."""
    parsed = urlparse(figma_url)
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2 or parts[0] not in {"file", "design"}:
        raise ValueError(f"Unsupported Figma URL format: {figma_url}")
    file_key = parts[1]
    node_ids = parse_qs(parsed.query).get("node-id", [])
    if not node_ids:
        raise ValueError(f"Figma URL must include '?node-id=...' to keep token scope bounded: {figma_url}")
    node_id = node_ids[0].replace("-", ":")
    return file_key, node_id


def _fetch_figma_node_json(figma_url: str, raw_out: Path) -> Path:
    """Fetch a single Figma node payload via REST API without downloading images."""
    api_key = os.environ.get("FIGMA_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FIGMA_API_KEY is not set. Export raw JSON locally or set FIGMA_API_KEY in .env.")

    file_key, node_id = _parse_figma_url(figma_url)
    endpoint = f"https://api.figma.com/v1/files/{file_key}/nodes"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(endpoint, params={"ids": node_id}, headers={"X-Figma-Token": api_key})
        resp.raise_for_status()
        payload = resp.json()

    raw_out.parent.mkdir(parents=True, exist_ok=True)
    raw_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return raw_out


def _infer_figma_role(name: str, node_type: str) -> str:
    lower = name.lower()
    for hint, role in FIGMA_ROLE_HINTS.items():
        if hint in lower:
            return role
    if node_type == "TEXT":
        return "text"
    return "generic"


def _figma_json_to_screen_spec(raw_json_path: Path, screen_name: str, trimmed_md_path: Path) -> ScreenSpec:
    """Convert raw Figma JSON into a normalized ScreenSpec while preserving states & errors."""
    payload = json.loads(raw_json_path.read_text(encoding="utf-8"))
    roots = figma_trimmer._extract_roots(payload)
    elements: list[UIElement] = []

    def walk(node: dict[str, Any], parent_name: Optional[str]) -> None:
        if not figma_trimmer._should_keep(node):
            return
        name = " ".join((node.get("name") or "Unnamed").split())
        node_type = node.get("type", "NODE")
        role = _infer_figma_role(name, node_type)
        chars = node.get("characters")
        text = chars.strip() if isinstance(chars, str) and chars.strip() else None
        state_str = figma_trimmer._extract_variants_and_states(node).strip(" []") or None
        is_hidden = node.get("visible") is False

        if role != "generic" or text or state_str:
            elements.append(
                UIElement(
                    element_id=str(node.get("id") or f"figma_{len(elements) + 1}"),
                    name=name,
                    role=role,
                    label=text or name,
                    enabled=not (state_str and "disabled" in state_str.lower()),
                    visible=not is_hidden,
                    state="hidden/conditional" if is_hidden and not state_str else state_str,
                    text=text,
                    parent=parent_name,
                    source="figma",
                )
            )
        for child in node.get("children") or []:
            if isinstance(child, dict):
                walk(child, name)

    for _, root_node in roots:
        walk(root_node, None)

    return ScreenSpec(
        screen_name=screen_name,
        platform="figma",
        url_or_source=str(raw_json_path),
        title=roots[0][0] if roots else screen_name,
        elements=elements,
        raw_markdown_path=str(trimmed_md_path),
    )


def _deterministic_cases_from_spec(spec: ScreenSpec) -> list[TestCase]:
    """Synthesize clean Positive, Negative, Boundary, and UX sanity cases in --dry-run mode."""
    cases: list[TestCase] = []
    section = f"{spec.screen_name.title()} > UI Sanity"
    target_desc = spec.url_or_source

    cases.append(
        TestCase(
            title=f"Verify {spec.screen_name} screen loads with primary interactive controls",
            sections_hierarchy=section,
            case_type="Functional",
            priority="Critical",
            preconditions=f"User can access {target_desc}",
            steps=f"1. Open {spec.screen_name} ({target_desc}).\n2. Wait for page load and inspect primary controls.",
            expected_result=f"{spec.screen_name} renders cleanly with {len(spec.elements)} active element(s) and zero blocking errors.",
            target_elements=[el.semantic_key() for el in spec.elements[:5]],
        ).ensure_hash()
    )

    if is_auth_screen(spec.screen_name, spec.elements):
        cases.extend([
            TestCase(
                title=f"Verify valid login succeeds on {spec.screen_name}",
                sections_hierarchy=f"{spec.screen_name.title()} > Positive Auth",
                case_type="Functional",
                priority="Critical",
                preconditions="Valid APP_USERNAME and APP_PASSWORD are configured in .env; user is logged out",
                steps="1. Open login page unauthenticated.\n2. Enter APP_USERNAME and APP_PASSWORD.\n3. Click Login button.",
                expected_result="User is authenticated and redirected away from the login page.",
                target_elements=[el.semantic_key() for el in spec.elements if el.role in {"textbox", "button"}],
            ).ensure_hash(),
            TestCase(
                title=f"Verify invalid/unauthorized credentials are rejected on {spec.screen_name}",
                sections_hierarchy=f"{spec.screen_name.title()} > Negative Auth",
                case_type="Negative",
                priority="Critical",
                preconditions="User is unauthenticated on the login page",
                steps="1. Enter invalid username and wrong password.\n2. Click Login button.",
                expected_result="User remains on login page and an error alert/message is displayed.",
                target_elements=[el.semantic_key() for el in spec.elements if el.role in {"textbox", "button"}],
            ).ensure_hash(),
            TestCase(
                title=f"Verify empty and whitespace credentials trigger required validation on {spec.screen_name}",
                sections_hierarchy=f"{spec.screen_name.title()} > Edge Cases",
                case_type="Boundary",
                priority="High",
                preconditions="User is unauthenticated on the login page",
                steps="1. Leave username and password empty (and test whitespace-only input).\n2. Click Login button.",
                expected_result="Submission is blocked, user stays on login page, and required field validation is shown.",
                target_elements=[el.semantic_key() for el in spec.elements if el.role in {"textbox", "button"}],
            ).ensure_hash(),
        ])

    for el in spec.elements:
        if el.role == "textbox":
            cases.append(
                TestCase(
                    title=f"Verify valid input and boundary handling for {el.name}",
                    sections_hierarchy=f"{spec.screen_name.title()} > Input Validation",
                    case_type="Boundary",
                    priority="High",
                    preconditions=f"User is on {spec.screen_name}",
                    steps=f"1. Locate '{el.name}' input.\n2. Enter valid text and verify value is accepted.\n3. Clear or enter whitespace-only input and verify state.",
                    expected_result=f"'{el.name}' accepts valid input and handles empty/boundary input gracefully.",
                    target_elements=[el.semantic_key()],
                ).ensure_hash()
            )
        elif el.role in {"button", "checkbox", "combobox"} and el.enabled:
            cases.append(
                TestCase(
                    title=f"Verify interactive state for {el.role} '{el.name}'",
                    sections_hierarchy=f"{spec.screen_name.title()} > Interactions",
                    case_type="Functional",
                    priority="High",
                    preconditions=f"User is on {spec.screen_name}",
                    steps=f"1. Locate {el.role} '{el.name}'.\n2. Trigger interaction and observe UI state.",
                    expected_result=f"{el.role.title()} '{el.name}' responds deterministically without console or UI errors.",
                    target_elements=[el.semantic_key()],
                ).ensure_hash()
            )
        elif el.role == "alert" or (el.state and "error" in el.state.lower()):
            cases.append(
                TestCase(
                    title=f"Verify validation alert state for '{el.name}'",
                    sections_hierarchy=f"{spec.screen_name.title()} > Negative States",
                    case_type="Negative",
                    priority="High",
                    preconditions=f"User is on {spec.screen_name}",
                    steps=f"1. Trigger invalid/missing state associated with '{el.name}'.\n2. Verify error message visibility.",
                    expected_result=f"Validation message '{el.text or el.name}' is displayed clearly to the user.",
                    target_elements=[el.semantic_key()],
                ).ensure_hash()
            )

    return cases


def _llm_cases_from_spec(spec: ScreenSpec) -> list[TestCase]:
    """Generate test cases via a single stateless LLM call using compact ScreenSpec JSON."""
    auth_hint = ""
    if is_auth_screen(spec.screen_name, spec.elements):
        auth_hint = (
            " This is an authentication/login screen: include explicit cases for "
            "(1) valid login using APP_USERNAME/APP_PASSWORD env vars, "
            "(2) invalid/unauthorized credentials keeping user on login URL with an error alert, "
            "(3) empty & whitespace-only required field edge cases, and "
            "(4) special-character/long-input boundary handling."
        )
    system_prompt = (
        "You are a senior QA engineer. Given a compact ScreenSpec JSON, generate Positive, "
        "Negative, Boundary, and UX sanity test cases." + auth_hint + " Return strict JSON with key "
        "'test_cases' containing objects with keys: title, sections_hierarchy, case_type "
        "(Functional|Negative|Boundary|UX), priority (Critical|High|Medium|Low), "
        "preconditions, steps, expected_result, target_elements (array of semantic keys)."
    )
    compact_spec = spec.model_dump(exclude={"captured_at", "raw_markdown_path", "screenshot_path"})
    user_prompt = json.dumps(compact_spec, ensure_ascii=False)
    result = call_llm_json(system_prompt, user_prompt, complexity="easy")
    raw_cases = result.get("test_cases", [])
    return [TestCase(**item).ensure_hash() for item in raw_cases]


def _write_testrail_csv(csv_path: Path, cases: list[TestCase], append: bool = False) -> Path:
    """Write or append TestRail-importable CSV deduplicated by Title."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    existing_rows: list[dict[str, str]] = []
    seen_titles: set[str] = set()

    if append and csv_path.is_file():
        with csv_path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                existing_rows.append(row)
                seen_titles.add((row.get("Title") or "").strip().lower())

    for tc in cases:
        key = tc.title.strip().lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)
        existing_rows.append(
            {
                "Title": tc.title,
                "Sections Hierarchy": tc.sections_hierarchy,
                "Type": tc.case_type,
                "Priority": tc.priority,
                "Preconditions": tc.preconditions,
                "Steps": tc.steps,
                "Expected Result": tc.expected_result,
            }
        )

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(existing_rows)

    return csv_path


def resolve_design_spec(
    project_dir: Path,
    screen_name: str,
    figma_source: Optional[str] = None,
    live_spec: Optional[ScreenSpec] = None,
) -> ScreenSpec:
    """Resolve a trimmed ScreenSpec from Figma or live UI using 0 AI tokens."""
    clean_screen = slugify(screen_name)
    specs_dir = project_dir / "specs"
    if figma_source:
        raw_path = Path(figma_source)
        if figma_source.lower().startswith(("http://", "https://")):
            raw_path = _fetch_figma_node_json(figma_source, specs_dir / f"{clean_screen}_figma_raw.json")
        if not raw_path.is_file():
            raise FileNotFoundError(f"Figma JSON file not found: {raw_path}")
        trimmed_md = figma_trimmer.trim_figma_json(
            input_path=raw_path,
            output_path=specs_dir / f"{clean_screen}.md",
            screen_name=clean_screen,
        )
        return _figma_json_to_screen_spec(raw_path, clean_screen, trimmed_md)
    if live_spec is not None:
        return live_spec
    raise ValueError("Agent 1 requires either figma_source or live_spec.")


def run_figma_to_cases(
    project_dir: Path,
    screen_name: str,
    figma_source: Optional[str] = None,
    live_spec: Optional[ScreenSpec] = None,
    design_spec: Optional[ScreenSpec] = None,
    delta_elements: Optional[list[UIElement]] = None,
    append: bool = False,
    dry_run: bool = False,
) -> tuple[ScreenSpec, list[TestCase], Path]:
    """Execute Agent 1 to produce specs/<screen>.json and reports/<screen>_test_cases.csv."""
    clean_screen = slugify(screen_name)
    specs_dir = project_dir / "specs"
    reports_dir = project_dir / "reports"
    spec = design_spec or resolve_design_spec(
        project_dir=project_dir,
        screen_name=clean_screen,
        figma_source=figma_source,
        live_spec=live_spec,
    )

    spec_for_generation = spec
    if delta_elements is not None:
        spec_for_generation = spec.model_copy(update={"elements": delta_elements})

    if dry_run:
        cases = _deterministic_cases_from_spec(spec_for_generation)
    else:
        cases = _llm_cases_from_spec(spec_for_generation)

    if not append:
        write_json(specs_dir / f"{clean_screen}.json", spec)

    csv_path = _write_testrail_csv(reports_dir / f"{clean_screen}_test_cases.csv", cases, append=append)
    return spec, cases, csv_path
