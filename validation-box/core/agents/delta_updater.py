"""Agent 5 (Post-Release Change Watcher): Incremental delta detection and test updates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.agents.figma_to_cases import run_figma_to_cases
from core.agents.pom_generator import run_pom_generator
from core.agents.testrail_sync import run_testrail_sync
from core.contracts.ui_schema import DeltaChange, ScreenSpec, UIElement
from core.utils import read_json, slugify, write_json


def compute_delta(baseline_spec: ScreenSpec, current_spec: ScreenSpec) -> list[DeltaChange]:
    """Compare baseline ScreenSpec against current live ScreenSpec."""
    changes: list[DeltaChange] = []
    base_map: dict[str, UIElement] = {el.semantic_key(): el for el in baseline_spec.elements}
    curr_map: dict[str, UIElement] = {el.semantic_key(): el for el in current_spec.elements}

    for key, curr_el in curr_map.items():
        if key not in base_map:
            changes.append(DeltaChange(change_type="ADDED", element_key=key, before=None, after=curr_el))
        elif base_map[key].fingerprint() != curr_el.fingerprint():
            changes.append(DeltaChange(change_type="MODIFIED", element_key=key, before=base_map[key], after=curr_el))

    for key, base_el in base_map.items():
        if key not in curr_map:
            changes.append(DeltaChange(change_type="REMOVED", element_key=key, before=base_el, after=None))

    return changes


def run_delta_updater(
    project_dir: Path,
    screen_name: str,
    platform: str,
    current_spec: ScreenSpec,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Check baseline DOM snapshot; exit with 0 AI tokens if unchanged, else update incrementally."""
    clean_screen = slugify(screen_name)
    baseline_path = project_dir / "specs" / "baselines" / f"{clean_screen}_dom.json"

    if not baseline_path.is_file():
        write_json(baseline_path, current_spec)
        return {
            "status": "baseline_created",
            "baseline_path": str(baseline_path),
            "changes": [],
            "tokens_saved": True,
        }

    baseline_spec = ScreenSpec(**read_json(baseline_path))
    changes = compute_delta(baseline_spec, current_spec)

    if not changes:
        return {
            "status": "no_changes",
            "baseline_path": str(baseline_path),
            "changes": [],
            "tokens_saved": True,
        }

    delta_payload = {
        "screen_name": clean_screen,
        "changes": [c.model_dump() for c in changes],
    }
    delta_spec_path = write_json(project_dir / "specs" / "baselines" / f"{clean_screen}_delta.json", delta_payload)
    delta_report_path = write_json(project_dir / "reports" / f"{clean_screen}_delta.json", delta_payload)

    changed_elements = [c.after for c in changes if c.after is not None]
    result: dict[str, Any] = {
        "status": "delta_applied",
        "baseline_path": str(baseline_path),
        "delta_spec_path": str(delta_spec_path),
        "delta_report_path": str(delta_report_path),
        "changes_count": len(changes),
    }

    if changed_elements:
        _, delta_cases, csv_path = run_figma_to_cases(
            project_dir=project_dir,
            screen_name=clean_screen,
            live_spec=current_spec,
            delta_elements=changed_elements,
            append=True,
            dry_run=dry_run,
        )
        mapped_cases, mapped_path = run_testrail_sync(
            project_dir=project_dir,
            screen_name=clean_screen,
            dry_run=dry_run,
        )
        pom_path, test_path = run_pom_generator(
            project_dir=project_dir,
            screen_name=clean_screen,
            platform=platform,
            live_spec=current_spec,
            mapped_cases=mapped_cases,
            incremental=True,
            dry_run=dry_run,
        )
        result.update({
            "delta_cases_count": len(delta_cases),
            "csv_path": str(csv_path),
            "mapped_path": str(mapped_path),
            "pom_path": str(pom_path),
            "test_path": str(test_path),
        })

    # Advance baseline after incremental update completes
    write_json(baseline_path, current_spec)
    return result
