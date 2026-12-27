"""Agent 2 (Zero AI Tokens): Sync TestRail CSV test cases and map Case IDs."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Optional

import httpx

from core.contracts.ui_schema import TestCase
from core.utils import read_json, slugify, write_json

PRIORITY_MAP = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}
TYPE_MAP = {"Functional": 6, "Negative": 6, "Boundary": 6, "UX": 11}


def _load_csv_cases(csv_path: Path) -> list[TestCase]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"TestRail CSV not found: {csv_path}")

    cases: list[TestCase] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            tc = TestCase(
                title=(row.get("Title") or "").strip(),
                sections_hierarchy=(row.get("Sections Hierarchy") or "Sanity").strip(),
                case_type=(row.get("Type") or "Functional").strip(),  # type: ignore[arg-type]
                priority=(row.get("Priority") or "High").strip(),  # type: ignore[arg-type]
                preconditions=(row.get("Preconditions") or "").strip(),
                steps=(row.get("Steps") or "").strip(),
                expected_result=(row.get("Expected Result") or "").strip(),
            ).ensure_hash()
            cases.append(tc)
    return cases


def _load_existing_mappings(mapped_path: Path) -> dict[str, str]:
    """Return {content_hash_or_title: case_id} from prior mapped output."""
    if not mapped_path.is_file():
        return {}
    raw = read_json(mapped_path)
    mapping: dict[str, str] = {}
    for item in raw if isinstance(raw, list) else raw.get("cases", []):
        cid = item.get("case_id")
        if not cid or cid == "C000":
            continue
        if item.get("content_hash"):
            mapping[item["content_hash"]] = cid
        if item.get("title"):
            mapping[item["title"].strip().lower()] = cid
    return mapping


def _sync_with_testrail_api(cases: list[TestCase]) -> list[TestCase]:
    """Push new/updated cases to TestRail REST API v2 with duplicate detection."""
    base_url = os.environ.get("TESTRAIL_URL", "").strip().rstrip("/")
    user = os.environ.get("TESTRAIL_USER", "").strip()
    api_key = os.environ.get("TESTRAIL_API_KEY", "").strip()
    section_id = os.environ.get("TESTRAIL_SECTION_ID", "").strip()
    project_id = os.environ.get("TESTRAIL_PROJECT_ID", "").strip()
    suite_id = os.environ.get("TESTRAIL_SUITE_ID", "").strip()

    if not (base_url and user and api_key):
        raise RuntimeError(
            "TESTRAIL_URL, TESTRAIL_USER, and TESTRAIL_API_KEY must be set (or use --dry-run)."
        )
    if not section_id:
        raise RuntimeError("TESTRAIL_SECTION_ID must be set to create TestRail cases.")

    auth = (user, api_key)
    headers = {"Content-Type": "application/json"}
    existing_by_title: dict[str, int] = {}

    with httpx.Client(base_url=f"{base_url}/index.php?/api/v2", auth=auth, headers=headers, timeout=30.0) as client:
        if project_id:
            params = {"suite_id": suite_id} if suite_id else {}
            resp = client.get(f"/get_cases/{project_id}", params=params)
            resp.raise_for_status()
            payload = resp.json()
            existing_list = payload.get("cases", payload) if isinstance(payload, dict) else payload
            for item in existing_list:
                existing_by_title[(item.get("title") or "").strip().lower()] = int(item["id"])

        synced: list[TestCase] = []
        for tc in cases:
            body = {
                "title": tc.title,
                "priority_id": PRIORITY_MAP.get(tc.priority, 3),
                "type_id": TYPE_MAP.get(tc.case_type, 6),
                "custom_preconds": tc.preconditions,
                "custom_steps": tc.steps,
                "custom_expected": tc.expected_result,
            }
            title_key = tc.title.strip().lower()
            if title_key in existing_by_title:
                tr_id = existing_by_title[title_key]
                upd = client.post(f"/update_case/{tr_id}", json=body)
                upd.raise_for_status()
                tc.case_id = f"C{tr_id}"
            else:
                add = client.post(f"/add_case/{section_id}", json=body)
                add.raise_for_status()
                tr_id = int(add.json()["id"])
                existing_by_title[title_key] = tr_id
                tc.case_id = f"C{tr_id}"
            synced.append(tc)
    return synced


def _has_testrail_credentials() -> bool:
    return bool(
        os.environ.get("TESTRAIL_URL", "").strip()
        and os.environ.get("TESTRAIL_USER", "").strip()
        and os.environ.get("TESTRAIL_API_KEY", "").strip()
        and os.environ.get("TESTRAIL_SECTION_ID", "").strip()
    )


def _sync_single_csv(
    csv_path: Path,
    mapped_path: Path,
    dry_run: bool,
    require_api: bool = False,
) -> list[TestCase]:
    cases = _load_csv_cases(csv_path)
    existing_map = _load_existing_mappings(mapped_path)

    use_local = dry_run or (not require_api and not _has_testrail_credentials())
    if not dry_run and not require_api and not _has_testrail_credentials():
        print("[agent-2] TestRail credentials not configured; mapping local Case IDs.")

    if use_local:
        next_num = 1001
        used_ids = set(existing_map.values())
        for tc in cases:
            matched_id: Optional[str] = (
                existing_map.get(tc.content_hash) or existing_map.get(tc.title.strip().lower())
            )
            if matched_id:
                tc.case_id = matched_id
            else:
                while f"C{next_num}" in used_ids:
                    next_num += 1
                tc.case_id = f"C{next_num}"
                used_ids.add(tc.case_id)
                next_num += 1
        synced = cases
    else:
        synced = _sync_with_testrail_api(cases)

    write_json(mapped_path, {"dry_run": use_local, "cases": [c.model_dump() for c in synced]})
    return synced


def run_testrail_sync(
    project_dir: Path,
    screen_name: Optional[str] = None,
    dry_run: bool = False,
    require_api: bool = False,
) -> tuple[list[TestCase], Path]:
    """Sync screen-wise `<screen>_test_cases.csv` (or all CSVs) -> `<screen>_test_cases_mapped.json`."""
    reports_dir = project_dir / "reports"

    if screen_name:
        clean = slugify(screen_name)
        csv_path = reports_dir / f"{clean}_test_cases.csv"
        mapped_path = reports_dir / f"{clean}_test_cases_mapped.json"
        return _sync_single_csv(csv_path, mapped_path, dry_run, require_api=require_api), mapped_path

    # Sync all screen-wise CSVs when no specific screen is specified
    screen_csvs = sorted(reports_dir.glob("*_test_cases.csv"))
    if screen_csvs:
        all_synced: list[TestCase] = []
        last_mapped = reports_dir / "test_cases_mapped.json"
        for csv_path in screen_csvs:
            prefix = csv_path.name[: -len("_test_cases.csv")]
            last_mapped = reports_dir / f"{prefix}_test_cases_mapped.json"
            all_synced.extend(_sync_single_csv(csv_path, last_mapped, dry_run, require_api=require_api))
        return all_synced, last_mapped

    csv_path = reports_dir / "test_cases.csv"
    mapped_path = reports_dir / "test_cases_mapped.json"
    return _sync_single_csv(csv_path, mapped_path, dry_run, require_api=require_api), mapped_path
