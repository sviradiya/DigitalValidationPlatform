"""Agent 6 (Zero AI Tokens): Consolidate CSV cases, automation mapping, and pytest results into Excel & CSV.

Supports full workbook rebuilds as well as fast, screen-scoped incremental updates
(`--screen <name>`) that touch ONLY the targeted screen tab and its rows in `All_Cases`
while preserving all other screens' tabs and prior execution results.
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from core.utils import read_json, slugify

CONSOLIDATED_COLUMNS = [
    "Screen",
    "TestRail ID",
    "Title",
    "Sections Hierarchy",
    "Type",
    "Priority",
    "Automation Status",
    "Execution Status",
    "Automated Test Ref",
    "Report Link",
    "Action / Notes",
    "Preconditions",
    "Steps",
    "Expected Result",
]

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
LINK_FONT = Font(color="0563C1", underline="single")

STATUS_STYLES = {
    "Automated": (PatternFill("solid", fgColor="E2EFDA"), Font(bold=True, color="375623")),
    "PASSED": (PatternFill("solid", fgColor="E2EFDA"), Font(bold=True, color="375623")),
    "Manual Testing Needed": (PatternFill("solid", fgColor="FFF2CC"), Font(bold=True, color="7F6000")),
    "Manual Required": (PatternFill("solid", fgColor="FFF2CC"), Font(bold=True, color="7F6000")),
    "SKIPPED": (PatternFill("solid", fgColor="FFF2CC"), Font(bold=True, color="7F6000")),
    "FAILED": (PatternFill("solid", fgColor="FCE4D6"), Font(bold=True, color="9C0006")),
    "ERROR": (PatternFill("solid", fgColor="FCE4D6"), Font(bold=True, color="9C0006")),
    "Not Run": (PatternFill("solid", fgColor="EDEDED"), Font(color="595959")),
}

COLUMN_WIDTHS = {
    "Screen": 16,
    "TestRail ID": 13,
    "Title": 42,
    "Sections Hierarchy": 28,
    "Type": 13,
    "Priority": 12,
    "Automation Status": 22,
    "Execution Status": 18,
    "Automated Test Ref": 44,
    "Report Link": 24,
    "Action / Notes": 38,
    "Preconditions": 32,
    "Steps": 44,
    "Expected Result": 40,
}


@dataclass
class AutomatedTestMeta:
    """Metadata extracted from a pytest function via AST."""

    case_id: str
    func_name: str
    rel_file: str
    docstring: str = ""
    skipped: bool = False
    skip_reason: str = ""

    @property
    def ref(self) -> str:
        return f"{self.rel_file}::{self.func_name}"


@dataclass
class ExecutionResult:
    """Single testcase execution outcome parsed from JUnit XML."""

    status: str  # PASSED, FAILED, SKIPPED, ERROR
    message: str = ""


def _normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _discover_csv_files(reports_dir: Path, target_screen: Optional[str] = None) -> list[tuple[str, Path]]:
    """Return [(screen_name, csv_path)] pairs, scoped to target_screen when provided."""
    if target_screen:
        clean = slugify(target_screen)
        scoped_csv = reports_dir / f"{clean}_test_cases.csv"
        if scoped_csv.is_file():
            return [(clean, scoped_csv)]
        legacy = reports_dir / "test_cases.csv"
        if legacy.is_file():
            return [("default", legacy)]
        return []

    found: list[tuple[str, Path]] = []
    for path in sorted(reports_dir.glob("*_test_cases.csv")):
        screen = path.name[: -len("_test_cases.csv")]
        found.append((slugify(screen), path))
    legacy = reports_dir / "test_cases.csv"
    if legacy.is_file():
        found.append(("default", legacy))
    return found


def _load_id_mappings(reports_dir: Path, screen: str) -> dict[str, str]:
    """Map normalized title -> TestRail ID from *_test_cases_mapped.json."""
    mapping: dict[str, str] = {}
    candidates = [
        reports_dir / f"{screen}_test_cases_mapped.json",
        reports_dir / "test_cases_mapped.json",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        raw = read_json(path)
        items = raw.get("cases", raw) if isinstance(raw, dict) else raw
        for item in items:
            cid = (item.get("case_id") or "").strip()
            title = (item.get("title") or "").strip().lower()
            if cid and title:
                mapping[title] = cid
    return mapping


def _extract_decorator_info(node: ast.FunctionDef) -> tuple[Optional[str], bool, str]:
    """Extract @pytest.mark.testrail('Cxxx') and skip marker metadata from AST."""
    case_id: Optional[str] = None
    skipped = False
    skip_reason = ""

    for dec in node.decorator_list:
        if not isinstance(dec, ast.Call):
            if isinstance(dec, ast.Attribute) and dec.attr == "skip":
                skipped = True
            continue
        func = dec.func
        attr_name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if attr_name == "testrail" and dec.args:
            val = ast.literal_eval(dec.args[0]) if isinstance(dec.args[0], ast.Constant) else None
            if isinstance(val, str):
                case_id = val.strip()
        elif attr_name == "skip":
            skipped = True
            for kw in dec.keywords:
                if kw.arg == "reason" and isinstance(kw.value, ast.Constant):
                    skip_reason = str(kw.value.value)
        elif attr_name == "skipif":
            for kw in dec.keywords:
                if kw.arg == "reason" and isinstance(kw.value, ast.Constant):
                    skip_reason = str(kw.value.value)
    return case_id, skipped, skip_reason


def _scan_automated_tests(
    project_dir: Path,
    platform: str,
    target_screen: Optional[str] = None,
) -> tuple[dict[str, AutomatedTestMeta], dict[str, AutomatedTestMeta], dict[str, AutomatedTestMeta]]:
    """Scan pytest files under tests/<platform> (or tests/ui), optionally scoped to one screen."""
    by_case_id: dict[str, AutomatedTestMeta] = {}
    by_func_name: dict[str, AutomatedTestMeta] = {}
    by_docstring: dict[str, AutomatedTestMeta] = {}

    search_dirs = [project_dir / "tests" / platform]
    if platform == "web":
        search_dirs.append(project_dir / "tests" / "ui")

    clean_target = slugify(target_screen) if target_screen else None
    for test_dir in search_dirs:
        if not test_dir.is_dir():
            continue
        if clean_target and (test_dir / f"test_{clean_target}_sanity.py").is_file():
            py_files = [test_dir / f"test_{clean_target}_sanity.py"]
        else:
            py_files = sorted(test_dir.glob("test_*.py"))

        for py_file in py_files:
            try:
                tree = ast.parse(py_file.read_text(encoding="utf-8"))
            except SyntaxError:
                continue
            rel = py_file.relative_to(project_dir).as_posix()
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    case_id, skipped, skip_reason = _extract_decorator_info(node)
                    doc = (ast.get_docstring(node) or "").strip()
                    meta = AutomatedTestMeta(
                        case_id=case_id or "",
                        func_name=node.name,
                        rel_file=rel,
                        docstring=doc,
                        skipped=skipped,
                        skip_reason=skip_reason,
                    )
                    by_func_name[node.name] = meta
                    if case_id and case_id.upper() not in {"C000", "UNMAPPED"}:
                        by_case_id[case_id.upper()] = meta
                    if doc:
                        by_docstring[_normalize_text(doc)] = meta
    return by_case_id, by_func_name, by_docstring


def _match_test_for_case(
    case_id: str,
    title: str,
    by_case_id: dict[str, AutomatedTestMeta],
    by_func_name: dict[str, AutomatedTestMeta],
    by_docstring: dict[str, AutomatedTestMeta],
) -> Optional[AutomatedTestMeta]:
    """Match a CSV test case to a pytest function by Case ID, func prefix, or docstring/title."""
    if case_id.upper() not in {"UNMAPPED", "C000", ""}:
        if case_id.upper() in by_case_id:
            return by_case_id[case_id.upper()]
        cid_prefix = f"test_{case_id.lower()}_"
        pref_hit = next((m for fn, m in by_func_name.items() if fn.startswith(cid_prefix)), None)
        if pref_hit is not None:
            return pref_hit

    norm_title = _normalize_text(title)
    if norm_title in by_docstring:
        return by_docstring[norm_title]

    title_words = set(norm_title.split())
    best_meta: Optional[AutomatedTestMeta] = None
    best_score = 0.0
    for doc_norm, meta in by_docstring.items():
        if norm_title.startswith(doc_norm) or doc_norm.startswith(norm_title):
            return meta
        doc_words = set(doc_norm.split())
        if title_words and doc_words:
            overlap = len(title_words & doc_words) / max(len(title_words), len(doc_words))
            if overlap >= 0.7 and overlap > best_score:
                best_score = overlap
                best_meta = meta
    return best_meta


def _parse_junit_results(junit_path: Path) -> dict[str, ExecutionResult]:
    """Parse pytest JUnit XML into {func_name: ExecutionResult}."""
    results: dict[str, ExecutionResult] = {}
    if not junit_path.is_file():
        return results

    tree = ET.parse(junit_path)
    for tc in tree.getroot().iter("testcase"):
        raw_name = tc.attrib.get("name", "")
        func_name = re.sub(r"\[.*\]$", "", raw_name)
        failure = tc.find("failure")
        error = tc.find("error")
        skipped = tc.find("skipped")
        if failure is not None:
            results[func_name] = ExecutionResult("FAILED", (failure.attrib.get("message") or "").strip())
        elif error is not None:
            results[func_name] = ExecutionResult("ERROR", (error.attrib.get("message") or "").strip())
        elif skipped is not None:
            results[func_name] = ExecutionResult("SKIPPED", (skipped.attrib.get("message") or "").strip())
        else:
            results[func_name] = ExecutionResult("PASSED")
    return results


def _resolve_screen_report_name(reports_dir: Path, screen: str, scoped_run: bool) -> Optional[str]:
    """Return the HTML report filename for a screen (prefers screen-specific if present)."""
    screen_html = reports_dir / f"{screen}_sanity_report.html"
    global_html = reports_dir / "sanity_report.html"
    if scoped_run and screen_html.is_file():
        return screen_html.name
    if screen_html.is_file() and not global_html.is_file():
        return screen_html.name
    if global_html.is_file():
        return global_html.name
    if screen_html.is_file():
        return screen_html.name
    return None


def _resolve_junit_results(reports_dir: Path, screen: str, scoped_run: bool) -> dict[str, ExecutionResult]:
    """Load JUnit XML results preferring screen-scoped XML on targeted runs."""
    screen_xml = reports_dir / f"{screen}_sanity_junit.xml"
    global_xml = reports_dir / "sanity_junit.xml"
    if scoped_run and screen_xml.is_file():
        return _parse_junit_results(screen_xml)
    if global_xml.is_file():
        return _parse_junit_results(global_xml)
    if screen_xml.is_file():
        return _parse_junit_results(screen_xml)
    return {}


def _safe_sheet_name(raw_name: str, used: set[str]) -> str:
    """Sanitize and truncate sheet title to Excel's 31-char limit without collisions."""
    cleaned = re.sub(r"[:\\/?*\[\]]+", "_", raw_name).strip() or "Screen"
    candidate = cleaned[:31]
    suffix = 2
    while candidate in used:
        tag = f"_{suffix}"
        candidate = f"{cleaned[: 31 - len(tag)]}{tag}"
        suffix += 1
    used.add(candidate)
    return candidate


def _write_table_sheet(ws, rows: list[dict[str, str]]) -> None:
    """Populate a worksheet with CONSOLIDATED_COLUMNS, hyperlinks, fills, and filters."""
    if ws.max_row > 0:
        ws.delete_rows(1, ws.max_row)

    ws.append(CONSOLIDATED_COLUMNS)
    for col_idx in range(1, len(CONSOLIDATED_COLUMNS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 26

    for r_idx, row in enumerate(rows, start=2):
        for c_idx, col_name in enumerate(CONSOLIDATED_COLUMNS, start=1):
            val = row.get(col_name, "")
            target_link = row.get("_report_href", "")
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.alignment = Alignment(vertical="top", wrap_text=True)

            if col_name in {"Automation Status", "Execution Status"} and val in STATUS_STYLES:
                fill, font = STATUS_STYLES[val]
                cell.fill = fill
                cell.font = font
                cell.alignment = Alignment(horizontal="center", vertical="top")
            elif col_name == "Report Link" and val.startswith("Open ") and target_link:
                cell.hyperlink = target_link
                cell.font = LINK_FONT
                cell.alignment = Alignment(horizontal="center", vertical="top")
            elif col_name == "Report Link" and val == "Manual Testing Required":
                fill, font = STATUS_STYLES["Manual Testing Needed"]
                cell.fill = fill
                cell.font = font
                cell.alignment = Alignment(horizontal="center", vertical="top")

    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(CONSOLIDATED_COLUMNS))}{len(rows) + 1}"

    for c_idx, col_name in enumerate(CONSOLIDATED_COLUMNS, start=1):
        ws.column_dimensions[get_column_letter(c_idx)].width = COLUMN_WIDTHS.get(col_name, 20)


def _read_existing_all_cases(all_ws, reports_dir: Path) -> list[dict[str, str]]:
    """Read existing rows from All_Cases sheet preserving hyperlinks."""
    if all_ws.max_row < 2:
        return []
    headers = [all_ws.cell(row=1, column=c).value for c in range(1, len(CONSOLIDATED_COLUMNS) + 1)]
    if headers != CONSOLIDATED_COLUMNS:
        return []

    rows: list[dict[str, str]] = []
    for r_idx in range(2, all_ws.max_row + 1):
        row_dict: dict[str, str] = {}
        for c_idx, col_name in enumerate(CONSOLIDATED_COLUMNS, start=1):
            cell = all_ws.cell(row=r_idx, column=c_idx)
            row_dict[col_name] = "" if cell.value is None else str(cell.value)
            if col_name == "Report Link" and cell.hyperlink and cell.hyperlink.target:
                row_dict["_report_href"] = cell.hyperlink.target
        if not row_dict.get("_report_href") and row_dict.get("Report Link", "").startswith("Open "):
            # Infer default report filename if hyperlink metadata wasn't attached
            if (reports_dir / "sanity_report.html").is_file():
                row_dict["_report_href"] = "sanity_report.html"
        if row_dict.get("Title"):
            rows.append(row_dict)
    return rows


def _load_triage_notes(reports_dir: Path, screen: str, scoped_run: bool) -> dict[str, str]:
    """Load AI/heuristic triage summaries keyed by test function name if triage ran."""
    notes: dict[str, str] = {}
    candidates = (
        [reports_dir / f"{screen}_triage_report.json", reports_dir / "triage_report.json"]
        if scoped_run
        else [reports_dir / "triage_report.json", reports_dir / f"{screen}_triage_report.json"]
    )
    for path in candidates:
        if not path.is_file():
            continue
        raw = read_json(path)
        for item in raw.get("triage_items", []):
            fn = (item.get("func_name") or "").strip()
            if fn and fn not in notes:
                cat = item.get("category", "TRIAGE")
                cause = item.get("root_cause", "")
                fix = item.get("recommended_fix", "")
                notes[fn] = f"[{cat}] {cause} -> {fix}".strip()
    return notes


def _build_screen_rows(
    project_dir: Path,
    reports_dir: Path,
    platform: str,
    target_screen: Optional[str],
    scoped_run: bool,
) -> dict[str, list[dict[str, str]]]:
    """Build consolidated row dicts for the target screen(s)."""
    csv_sources = _discover_csv_files(reports_dir, target_screen=target_screen)
    by_case_id, by_func_name, by_docstring = _scan_automated_tests(
        project_dir, platform, target_screen=target_screen
    )

    rows_by_screen: dict[str, list[dict[str, str]]] = {}
    for screen, csv_path in csv_sources:
        id_map = _load_id_mappings(reports_dir, screen)
        exec_results = _resolve_junit_results(reports_dir, screen, scoped_run=scoped_run)
        report_file = _resolve_screen_report_name(reports_dir, screen, scoped_run=scoped_run)
        triage_notes = _load_triage_notes(reports_dir, screen, scoped_run=scoped_run)

        with csv_path.open("r", encoding="utf-8", newline="") as f:
            for raw_row in csv.DictReader(f):
                title = (raw_row.get("Title") or "").strip()
                if not title:
                    continue
                section_val = (raw_row.get("Sections Hierarchy") or "").strip()
                row_screen = screen
                if screen == "default" and section_val:
                    row_screen = slugify(section_val.split(">")[0])
                if target_screen and row_screen != slugify(target_screen):
                    continue

                screen_rows = rows_by_screen.setdefault(row_screen, [])
                case_id = id_map.get(title.lower(), "Unmapped")
                meta = _match_test_for_case(case_id, title, by_case_id, by_func_name, by_docstring)
                if case_id == "Unmapped" and meta is not None and meta.case_id:
                    case_id = meta.case_id

                report_href = report_file or ""
                report_label = f"Open {report_file}" if report_file else "Run sanity suite"

                if meta is None:
                    auto_status = "Manual Testing Needed"
                    exec_status = "Manual Required"
                    test_ref = "—"
                    report_label = "Manual Testing Required"
                    report_href = ""
                    notes = "No automated pytest mapped; execute manually using Steps."
                elif meta.skipped:
                    auto_status = "Manual Testing Needed"
                    exec_res = exec_results.get(meta.func_name)
                    exec_status = exec_res.status if exec_res else "SKIPPED"
                    test_ref = meta.ref
                    report_label = "Manual Testing Required"
                    report_href = ""
                    reason = meta.skip_reason or "Marked @pytest.mark.skip"
                    notes = f"Manual testing needed ({reason})."
                else:
                    auto_status = "Automated"
                    test_ref = meta.ref
                    exec_res = exec_results.get(meta.func_name)
                    if exec_res is None:
                        exec_status = "Not Run"
                        notes = "Automated test generated; run core\\run_sanity.bat to execute."
                    else:
                        exec_status = exec_res.status
                        if exec_res.status == "SKIPPED":
                            auto_status = "Manual Testing Needed"
                            report_label = "Manual Testing Required"
                            report_href = ""
                            notes = f"Manual testing needed (skipped: {exec_res.message or meta.skip_reason})."
                        elif exec_res.status in {"FAILED", "ERROR"}:
                            if meta.func_name in triage_notes:
                                notes = triage_notes[meta.func_name]
                            else:
                                notes = (
                                    f"Failed: {exec_res.message[:140]}"
                                    if exec_res.message
                                    else "Check HTML report and reports/test-results/."
                                )
                        else:
                            notes = "Verified via automated pytest-playwright run."

                screen_rows.append({
                    "Screen": row_screen,
                    "TestRail ID": case_id,
                    "Title": title,
                    "Sections Hierarchy": section_val,
                    "Type": (raw_row.get("Type") or "").strip(),
                    "Priority": (raw_row.get("Priority") or "").strip(),
                    "Automation Status": auto_status,
                    "Execution Status": exec_status,
                    "Automated Test Ref": test_ref,
                    "Report Link": report_label,
                    "_report_href": report_href,
                    "Action / Notes": notes,
                    "Preconditions": (raw_row.get("Preconditions") or "").strip(),
                    "Steps": (raw_row.get("Steps") or "").strip(),
                    "Expected Result": (raw_row.get("Expected Result") or "").strip(),
                })
    return rows_by_screen


def _rebuild_summary_sheet(
    summary_ws,
    project_name: str,
    platform: str,
    reports_dir: Path,
    all_rows: list[dict[str, str]],
    screen_sheet_map: dict[str, str],
) -> None:
    """Populate the Summary dashboard tab from consolidated all_rows."""
    if summary_ws.max_row > 0:
        summary_ws.delete_rows(1, summary_ws.max_row)

    rows_by_screen: dict[str, list[dict[str, str]]] = {}
    for row in all_rows:
        rows_by_screen.setdefault(row["Screen"], []).append(row)

    total = len(all_rows)
    automated_cnt = sum(1 for r in all_rows if r["Automation Status"] == "Automated")
    manual_cnt = total - automated_cnt
    passed_cnt = sum(1 for r in all_rows if r["Execution Status"] == "PASSED")
    failed_cnt = sum(1 for r in all_rows if r["Execution Status"] in {"FAILED", "ERROR"})
    skipped_cnt = sum(1 for r in all_rows if r["Execution Status"] == "SKIPPED")
    coverage = f"{(automated_cnt / total * 100):.1f}%" if total else "0.0%"

    summary_ws["A1"] = f"Enterprise Validation Box — Consolidated QA Summary ({project_name})"
    summary_ws["A1"].font = Font(bold=True, size=14, color="1F4E78")
    summary_ws["A2"] = f"Platform: {platform} | Updated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}"
    summary_ws["A3"] = "Overall HTML Report:"
    summary_ws["A3"].font = Font(bold=True)
    if (reports_dir / "sanity_report.html").is_file():
        summary_ws["B3"] = "Open sanity_report.html"
        summary_ws["B3"].hyperlink = "sanity_report.html"
        summary_ws["B3"].font = LINK_FONT
    else:
        summary_ws["B3"] = "See per-screen Report Links or run core\\run_sanity.bat"

    summary_ws.append([])
    summary_ws.append(["Metric", "Value"])
    for c in (1, 2):
        summary_ws.cell(row=5, column=c).fill = HEADER_FILL
        summary_ws.cell(row=5, column=c).font = HEADER_FONT

    for label, val in [
        ("Total Test Cases", total),
        ("Automated Cases", automated_cnt),
        ("Manual Testing Needed", manual_cnt),
        ("Automation Coverage", coverage),
        ("Last Run — PASSED", passed_cnt),
        ("Last Run — FAILED / ERROR", failed_cnt),
        ("Last Run — SKIPPED", skipped_cnt),
    ]:
        summary_ws.append([label, val])

    summary_ws.append([])
    hdr_row = summary_ws.max_row + 1
    screen_headers = ["Screen", "Total", "Automated", "Manual Needed", "Passed", "Failed", "Skipped", "Screen Tab"]
    summary_ws.append(screen_headers)
    for c in range(1, len(screen_headers) + 1):
        summary_ws.cell(row=hdr_row, column=c).fill = HEADER_FILL
        summary_ws.cell(row=hdr_row, column=c).font = HEADER_FONT

    for screen, s_rows in rows_by_screen.items():
        s_total = len(s_rows)
        s_auto = sum(1 for r in s_rows if r["Automation Status"] == "Automated")
        s_man = s_total - s_auto
        s_pass = sum(1 for r in s_rows if r["Execution Status"] == "PASSED")
        s_fail = sum(1 for r in s_rows if r["Execution Status"] in {"FAILED", "ERROR"})
        s_skip = sum(1 for r in s_rows if r["Execution Status"] == "SKIPPED")
        tab_name = screen_sheet_map.get(screen, "All_Cases")
        summary_ws.append([screen, s_total, s_auto, s_man, s_pass, s_fail, s_skip, f"Go to {tab_name}"])
        link_cell = summary_ws.cell(row=summary_ws.max_row, column=8)
        link_cell.hyperlink = f"#{tab_name}!A1"
        link_cell.font = LINK_FONT

    for c_idx, w in enumerate((28, 14, 14, 16, 12, 12, 12, 24), start=1):
        summary_ws.column_dimensions[get_column_letter(c_idx)].width = w


def export_consolidated_reports(
    project_dir: Path,
    platform: str = "web",
    target_screen: Optional[str] = None,
) -> tuple[Path, Path]:
    """Build or incrementally update consolidated Excel & CSV reports inside reports/."""
    reports_dir = project_dir / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    xlsx_path = reports_dir / "validation_summary.xlsx"
    consolidated_csv = reports_dir / "consolidated_traceability.csv"

    clean_target = slugify(target_screen) if target_screen else None
    scoped_rows_by_screen = _build_screen_rows(
        project_dir=project_dir,
        reports_dir=reports_dir,
        platform=platform,
        target_screen=clean_target,
        scoped_run=bool(clean_target),
    )

    if clean_target and xlsx_path.is_file():
        # Fast incremental update: touch ONLY the targeted screen tab, its rows in All_Cases, and Summary.
        wb = load_workbook(xlsx_path)
        summary_ws = wb["Summary"] if "Summary" in wb.sheetnames else wb.create_sheet("Summary", 0)
        all_ws = wb["All_Cases"] if "All_Cases" in wb.sheetnames else wb.create_sheet("All_Cases", 1)

        existing_all = _read_existing_all_cases(all_ws, reports_dir)
        # Keep rows from all other screens untouched; insert/replace updated rows for clean_target
        other_rows = [r for r in existing_all if r.get("Screen") != clean_target]
        updated_target_rows = scoped_rows_by_screen.get(clean_target, [])
        all_rows = other_rows + updated_target_rows

        _write_table_sheet(all_ws, all_rows)

        used_names = set(wb.sheetnames)
        screen_sheet_map: dict[str, str] = {}
        for name in wb.sheetnames:
            if name.startswith("Screen_"):
                screen_sheet_map[name[len("Screen_"):]] = name

        target_tab = screen_sheet_map.get(clean_target) or _safe_sheet_name(f"Screen_{clean_target}", used_names)
        screen_sheet_map[clean_target] = target_tab
        target_ws = wb[target_tab] if target_tab in wb.sheetnames else wb.create_sheet(title=target_tab)
        _write_table_sheet(target_ws, updated_target_rows)
    else:
        # Full workbook build across all screens
        wb = Workbook()
        summary_ws = wb.active
        summary_ws.title = "Summary"
        all_ws = wb.create_sheet(title="All_Cases")

        all_rows = [r for s_rows in scoped_rows_by_screen.values() for r in s_rows]
        _write_table_sheet(all_ws, all_rows)

        used_names = {"Summary", "All_Cases"}
        screen_sheet_map = {}
        for screen, s_rows in scoped_rows_by_screen.items():
            sheet_title = _safe_sheet_name(f"Screen_{screen}", used_names)
            screen_sheet_map[screen] = sheet_title
            ws = wb.create_sheet(title=sheet_title)
            _write_table_sheet(ws, s_rows)

    _rebuild_summary_sheet(summary_ws, project_dir.name, platform, reports_dir, all_rows, screen_sheet_map)
    wb.save(xlsx_path)

    with consolidated_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CONSOLIDATED_COLUMNS)
        writer.writeheader()
        for row in all_rows:
            csv_row = {col: row.get(col, "") for col in CONSOLIDATED_COLUMNS}
            href = row.get("_report_href", "")
            if href and (reports_dir / href).is_file():
                csv_row["Report Link"] = str((reports_dir / href).resolve().as_uri())
            writer.writerow(csv_row)

    return xlsx_path, consolidated_csv


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export consolidated Excel & CSV QA traceability reports.")
    parser.add_argument("--project", required=True, help="Project name under projects/<name>")
    parser.add_argument("--platform", choices=["web", "mobile"], default="web", help="Target platform")
    parser.add_argument("--screen", default=None, help="Optional single screen to update incrementally")
    args = parser.parse_args(argv)

    project_dir = WORKSPACE_ROOT / "projects" / args.project
    if not project_dir.is_dir():
        raise FileNotFoundError(f"Project folder not found: {project_dir}")

    xlsx_path, csv_path = export_consolidated_reports(
        project_dir,
        platform=args.platform,
        target_screen=args.screen,
    )
    scope = f"screen={args.screen}" if args.screen else "all-screens"
    print(f"[report] ({scope}) Consolidated Excel -> {xlsx_path}")
    print(f"[report] ({scope}) Consolidated CSV   -> {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
