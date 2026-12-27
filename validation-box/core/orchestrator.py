"""Single CLI entry point orchestrating the stateless Validation Box agents."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path
from typing import Optional

# Support both `python core\orchestrator.py` and `python -m core.orchestrator`
WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from core.adapters import BaseUIAdapter, MobileAppiumAdapter, WebPlaywrightAdapter
from core.agents.delta_updater import run_delta_updater
from core.agents.drift_detector import run_drift_detector
from core.agents.figma_to_cases import resolve_design_spec, run_figma_to_cases
from core.agents.pom_generator import run_pom_generator
from core.agents.report_exporter import export_consolidated_reports
from core.agents.testrail_sync import run_testrail_sync
from core.agents.triage_analyzer import run_triage_analyzer
from core.contracts.ui_schema import ScreenSpec
from core.utils import infer_screen_name, load_workspace_env, read_json, write_json


def _ensure_project(project_name: str) -> Path:
    projects_dir = WORKSPACE_ROOT / "projects"
    project_dir = projects_dir / project_name
    template_dir = projects_dir / "_template"
    if not project_dir.exists():
        if template_dir.is_dir():
            shutil.copytree(template_dir, project_dir)
        else:
            project_dir.mkdir(parents=True, exist_ok=True)
    for rel in ("specs/baselines", "reports", "tests/web/pages", "tests/mobile/pages", "tests/api"):
        (project_dir / rel).mkdir(parents=True, exist_ok=True)
    return project_dir


def _build_adapter(platform: str, project_dir: Path, use_auth: bool = True) -> BaseUIAdapter:
    if platform == "web":
        return WebPlaywrightAdapter(
            headless=True,
            storage_state_path=project_dir / "reports" / "storage_state.json",
            use_storage_state=use_auth,
        )
    if platform == "mobile":
        return MobileAppiumAdapter()
    raise ValueError(f"Unsupported platform: {platform}")


def _capture_live_spec(
    platform: str,
    project_dir: Path,
    url: str,
    screen_name: str,
    use_auth: bool = True,
) -> ScreenSpec:
    with _build_adapter(platform, project_dir, use_auth=use_auth) as adapter:
        adapter.open(url)
        spec = adapter.get_element_tree(screen_name=screen_name)
        shot_path = adapter.capture_screenshot(project_dir / "reports" / f"{screen_name}_live.png")
        spec.screenshot_path = str(shot_path)
        return spec


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Enterprise Validation Box — Headless Multi-Agent Orchestrator"
    )
    parser.add_argument("--project", required=True, help="Target project folder under projects/<name>")
    parser.add_argument("--platform", choices=["web", "mobile"], default="web", help="Target UI platform")
    parser.add_argument("--url", default=None, help="Live application URL (optional if Figma-only)")
    parser.add_argument("--figma", default=None, help="Figma JSON path or node URL (optional if URL-only)")
    parser.add_argument(
        "--mode",
        choices=["full", "drift", "delta", "sync", "report", "triage"],
        default="full",
        help="Execution pipeline mode",
    )
    parser.add_argument("--screen", default=None, help="Optional screen name override")
    parser.add_argument(
        "--no-auth",
        action="store_true",
        help="Ignore storage_state.json during live inspection (ideal for login/public screens)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate CSV/POM/tests even if semantic Figma/live UI hash is unchanged",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run locally without calling external TestRail or LLM APIs",
    )
    args = parser.parse_args(argv)

    project_dir = _ensure_project(args.project)
    load_workspace_env(project_dir)
    screen_name = infer_screen_name(url=args.url, figma=args.figma, explicit=args.screen)

    if args.mode == "report":
        xlsx_path, csv_out = export_consolidated_reports(
            project_dir, platform=args.platform, target_screen=args.screen
        )
        print(f"[report] Consolidated Excel -> {xlsx_path} | CSV -> {csv_out}")
        return 0

    if args.mode == "triage":
        triage_res = run_triage_analyzer(
            project_dir=project_dir,
            platform=args.platform,
            target_screen=args.screen,
            dry_run=args.dry_run,
        )
        print(
            f"[triage] status={triage_res['status']} failures={triage_res['failures_count']} -> {triage_res['md_path']}"
        )
        if triage_res.get("failures_count", 0) > 0:
            xlsx_path, csv_out = export_consolidated_reports(
                project_dir, platform=args.platform, target_screen=args.screen
            )
            print(f"[report] Updated Excel with triage notes -> {xlsx_path}")
        return 0

    if args.mode == "sync":
        sync_screen = screen_name if (args.screen or args.url or args.figma) else None
        synced, mapped_path = run_testrail_sync(
            project_dir=project_dir,
            screen_name=sync_screen,
            dry_run=args.dry_run,
            require_api=not args.dry_run,
        )
        print(f"[sync] Synced {len(synced)} case(s) -> {mapped_path}")
        xlsx_path, csv_out = export_consolidated_reports(
            project_dir, platform=args.platform, target_screen=sync_screen
        )
        print(f"[report] Consolidated Excel -> {xlsx_path} | CSV -> {csv_out}")
        return 0

    if args.mode == "delta":
        if not args.url:
            parser.error("--mode delta requires --url to inspect the live screen.")
        live_spec = _capture_live_spec(args.platform, project_dir, args.url, screen_name, use_auth=not args.no_auth)
        res = run_delta_updater(
            project_dir=project_dir,
            screen_name=screen_name,
            platform=args.platform,
            current_spec=live_spec,
            dry_run=args.dry_run,
        )
        print(f"[delta] status={res['status']} details={res}")
        if res.get("status") != "no_changes":
            xlsx_path, csv_out = export_consolidated_reports(
                project_dir, platform=args.platform, target_screen=screen_name
            )
            print(f"[report] Consolidated Excel -> {xlsx_path} | CSV -> {csv_out}")
        return 0

    if args.mode == "drift":
        if not args.url:
            parser.error("--mode drift requires --url to inspect the live screen.")
        live_spec = _capture_live_spec(args.platform, project_dir, args.url, screen_name, use_auth=not args.no_auth)
        expected_json = project_dir / "specs" / f"{screen_name}.json"
        if args.figma:
            expected_spec, _, _ = run_figma_to_cases(
                project_dir=project_dir,
                screen_name=screen_name,
                figma_source=args.figma,
                dry_run=True,
            )
        elif expected_json.is_file():
            expected_spec = ScreenSpec(**read_json(expected_json))
        else:
            parser.error("--mode drift requires --figma or an existing specs/<screen>.json file.")

        warnings, json_path, md_path = run_drift_detector(project_dir, expected_spec, live_spec)
        print(f"[drift] Detected {len(warnings)} warning(s) -> {md_path} ({json_path})")
        return 0

    # args.mode == "full"
    if not args.url and not args.figma:
        parser.error("--mode full requires at least --url or --figma.")

    live_spec: Optional[ScreenSpec] = None
    if args.url:
        live_spec = _capture_live_spec(args.platform, project_dir, args.url, screen_name, use_auth=not args.no_auth)

    design_spec = resolve_design_spec(
        project_dir=project_dir,
        screen_name=screen_name,
        figma_source=args.figma,
        live_spec=live_spec,
    )

    combined_raw = f"{design_spec.semantic_hash()}|{live_spec.semantic_hash() if live_spec else 'no_live'}"
    combined_hash = hashlib.sha256(combined_raw.encode("utf-8")).hexdigest()[:24]
    lock_path = project_dir / "specs" / "baselines" / f"{screen_name}_lock.json"
    expected_outputs = [
        project_dir / "reports" / f"{screen_name}_test_cases.csv",
        project_dir / "reports" / f"{screen_name}_test_cases_mapped.json",
        project_dir / "tests" / args.platform / "pages" / f"{screen_name}_page.py",
        project_dir / "tests" / args.platform / f"test_{screen_name}_sanity.py",
    ]
    if not args.force and lock_path.is_file() and all(p.is_file() for p in expected_outputs):
        lock_data = read_json(lock_path)
        if lock_data.get("combined_hash") == combined_hash:
            print(
                f"[cache-hit] No meaningful change in Figma or live UI for '{screen_name}' "
                f"(0 AI tokens spent; existing CSV/POM/tests preserved). Pass --force to regenerate."
            )
            return 0

    if live_spec is not None:
        baseline_path = project_dir / "specs" / "baselines" / f"{screen_name}_dom.json"
        write_json(baseline_path, live_spec)
        print(f"[baseline] Saved DOM baseline -> {baseline_path}")

    design_spec, cases, csv_path = run_figma_to_cases(
        project_dir=project_dir,
        screen_name=screen_name,
        figma_source=args.figma,
        live_spec=live_spec,
        design_spec=design_spec,
        dry_run=args.dry_run,
    )
    print(f"[agent-1] Generated {len(cases)} test case(s) -> {csv_path}")

    if live_spec is not None:
        warnings, drift_json, drift_md = run_drift_detector(project_dir, design_spec, live_spec)
        print(f"[agent-3] Drift warnings={len(warnings)} -> {drift_md} ({drift_json})")

    mapped_cases, mapped_path = run_testrail_sync(
        project_dir=project_dir,
        screen_name=screen_name,
        dry_run=args.dry_run,
    )
    print(f"[agent-2] Mapped {len(mapped_cases)} TestRail case(s) -> {mapped_path}")

    pom_path, test_path = run_pom_generator(
        project_dir=project_dir,
        screen_name=screen_name,
        platform=args.platform,
        live_spec=live_spec or design_spec,
        mapped_cases=mapped_cases,
        dry_run=args.dry_run,
    )
    print(f"[agent-4] Generated POM -> {pom_path} and suite -> {test_path}")

    write_json(
        lock_path,
        {
            "screen_name": screen_name,
            "platform": args.platform,
            "combined_hash": combined_hash,
            "design_hash": design_spec.semantic_hash(),
            "live_hash": live_spec.semantic_hash() if live_spec else None,
        },
    )
    xlsx_path, csv_out = export_consolidated_reports(
        project_dir, platform=args.platform, target_screen=screen_name
    )
    print(f"[report] Consolidated Excel -> {xlsx_path} | CSV -> {csv_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
