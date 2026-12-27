"""Agent 7 (On-Demand Failure Triage): Classify failed/errored pytest runs into root causes."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Optional

from core.utils import call_llm_json, slugify, write_json


def _find_junit_files(reports_dir: Path, target_screen: Optional[str]) -> list[Path]:
    if target_screen:
        clean = slugify(target_screen)
        candidates = [
            reports_dir / f"{clean}_sanity_junit.xml",
            reports_dir / "sanity_junit.xml",
        ]
        return [p for p in candidates if p.is_file()][:1]

    found: list[Path] = []
    global_xml = reports_dir / "sanity_junit.xml"
    if global_xml.is_file():
        found.append(global_xml)
    for p in sorted(reports_dir.glob("*_sanity_junit.xml")):
        found.append(p)
    return found


def _extract_failures(junit_files: list[Path], reports_dir: Path) -> list[dict[str, Any]]:
    """Extract only failed or errored test cases with trimmed tracebacks."""
    failures: list[dict[str, Any]] = []
    seen_funcs: set[str] = set()
    artifacts_dir = reports_dir / "test-results"

    for xml_path in junit_files:
        tree = ET.parse(xml_path)
        for tc in tree.getroot().iter("testcase"):
            raw_name = tc.attrib.get("name", "")
            func_name = re.sub(r"\[.*\]$", "", raw_name)
            if func_name in seen_funcs:
                continue

            fail_node = tc.find("failure")
            err_node = tc.find("error")
            node = fail_node if fail_node is not None else err_node
            if node is None:
                continue

            seen_funcs.add(func_name)
            status = "FAILED" if fail_node is not None else "ERROR"
            message = (node.attrib.get("message") or "").strip()
            trace_tail = (node.text or "").strip()[-1500:]

            artifact_matches = []
            if artifacts_dir.is_dir():
                slug_fn = func_name.replace("_", "-")
                for item in artifacts_dir.iterdir():
                    if func_name in item.name or slug_fn in item.name:
                        artifact_matches.append(item.relative_to(reports_dir).as_posix())

            failures.append({
                "func_name": func_name,
                "classname": tc.attrib.get("classname", ""),
                "status": status,
                "message": message[:400],
                "trace_tail": trace_tail,
                "artifacts": artifact_matches,
            })
    return failures


def _heuristic_triage(failures: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Deterministic --dry-run triage classifier without LLM calls."""
    items: list[dict[str, str]] = []
    for f in failures:
        blob = f"{f['message']}\n{f['trace_tail']}".lower()
        if "timeout" in blob or "timed out" in blob or "net::err" in blob:
            category = "TIMEOUT_OR_ENV"
            cause = "Page navigation or selector timed out."
            fix = "Verify target URL reachability/speed or check server health."
        elif "locator" in blob or "strict mode" in blob or "waiting for" in blob:
            category = "LOCATOR_DRIFT"
            cause = "Expected UI locator could not be resolved cleanly."
            fix = "Run --mode delta or update semantic locator in POM."
        elif "assertionerror" in blob or "to_have_" in blob or "expected" in blob:
            category = "APP_OR_ASSERTION_BUG"
            cause = "Application behavior/URL/text did not match expected assertion."
            fix = "Inspect screenshot/trace in reports/test-results/ and verify app regression."
        else:
            category = "TEST_OR_RUNTIME_ERROR"
            cause = f['message'][:120] or "Unhandled exception during test execution."
            fix = "Inspect full traceback in sanity.log or sanity_report.html."

        items.append({
            "func_name": f["func_name"],
            "category": category,
            "root_cause": cause,
            "recommended_fix": fix,
        })
    return items


def _llm_triage(failures: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Classify failures via stateless easy-tier LLM call."""
    system_prompt = (
        "You are a senior QA triage engineer. Given pytest-playwright test failures from JUnit XML, "
        "classify each failure and provide a concise root cause and actionable fix. "
        "Return strict JSON with key 'triage_items' containing objects with keys: "
        "func_name, category (LOCATOR_DRIFT|APP_BUG|TIMEOUT_OR_ENV|TEST_DATA), "
        "root_cause (<= 140 chars), recommended_fix (<= 140 chars)."
    )
    compact_payload = [
        {
            "func_name": f["func_name"],
            "status": f["status"],
            "message": f["message"],
            "trace_tail": f["trace_tail"][-900:],
        }
        for f in failures
    ]
    res = call_llm_json(system_prompt, json.dumps({"failures": compact_payload}, ensure_ascii=False), complexity="easy")
    return res.get("triage_items", [])


def run_triage_analyzer(
    project_dir: Path,
    platform: str = "web",
    target_screen: Optional[str] = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Analyze JUnit failures; spend 0 AI tokens if 0 failures, else write triage reports."""
    reports_dir = project_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    clean_screen = slugify(target_screen) if target_screen else None
    prefix = f"{clean_screen}_" if clean_screen else ""

    md_path = reports_dir / f"{prefix}triage_report.md"
    json_path = reports_dir / f"{prefix}triage_report.json"

    junit_files = _find_junit_files(reports_dir, clean_screen)
    if not junit_files:
        payload = {"status": "no_junit_found", "failures_count": 0, "triage_items": []}
        write_json(json_path, payload)
        md_path.write_text(
            "# Failure Triage Report\n\nNo JUnit XML report found. Run `core\\run_sanity.bat` first.\n",
            encoding="utf-8",
        )
        return {**payload, "md_path": str(md_path), "json_path": str(json_path)}

    failures = _extract_failures(junit_files, reports_dir)
    if not failures:
        payload = {"status": "no_failures", "failures_count": 0, "triage_items": []}
        write_json(json_path, payload)
        md_path.write_text(
            "# Failure Triage Report\n\nAll executed tests passed (0 failures; 0 AI tokens spent).\n",
            encoding="utf-8",
        )
        return {**payload, "md_path": str(md_path), "json_path": str(json_path)}

    triage_items = _heuristic_triage(failures) if dry_run else _llm_triage(failures)
    artifacts_by_fn = {f["func_name"]: f.get("artifacts", []) for f in failures}

    payload = {
        "status": "triaged",
        "platform": platform,
        "screen": clean_screen,
        "failures_count": len(failures),
        "dry_run": dry_run,
        "triage_items": triage_items,
    }
    write_json(json_path, payload)

    md_lines = [
        f"# Failure Triage Report ({project_dir.name})",
        "",
        f"- **Scope:** `{clean_screen or 'all screens'}` | **Failures Analyzed:** `{len(failures)}`",
        "",
        "| Test Function | Category | Root Cause | Recommended Fix | Artifacts |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in triage_items:
        fn = item.get("func_name", "")
        arts = ", ".join(artifacts_by_fn.get(fn, [])) or "—"
        md_lines.append(
            f"| `{fn}` | **{item.get('category', 'UNKNOWN')}** | "
            f"{item.get('root_cause', '')} | {item.get('recommended_fix', '')} | {arts} |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {**payload, "md_path": str(md_path), "json_path": str(json_path)}
