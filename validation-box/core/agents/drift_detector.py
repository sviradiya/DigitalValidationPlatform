"""Agent 3 (Figma vs. Live UI): Deterministic UI drift detection (Zero AI Tokens)."""

from __future__ import annotations

from pathlib import Path

from core.contracts.ui_schema import DriftWarning, ScreenSpec, UIElement
from core.utils import slugify, write_json

CRITICAL_ROLES = frozenset({"button", "textbox", "combobox", "checkbox", "radio", "link", "alert"})


def detect_drift(expected_spec: ScreenSpec, live_spec: ScreenSpec) -> list[DriftWarning]:
    """Compare expected ScreenSpec against live ScreenSpec and categorize drift."""
    warnings: list[DriftWarning] = []

    expected_by_key: dict[str, UIElement] = {el.semantic_key(): el for el in expected_spec.elements}
    live_by_key: dict[str, UIElement] = {el.semantic_key(): el for el in live_spec.elements}

    # 1. Expected elements missing or mismatched on live UI
    for key, exp in expected_by_key.items():
        live = live_by_key.get(key)
        if live is None:
            is_critical = exp.role in CRITICAL_ROLES or (exp.state and "error" in exp.state.lower())
            warnings.append(
                DriftWarning(
                    severity="HIGH" if is_critical else "MEDIUM",
                    category="missing_control",
                    element_name=exp.name,
                    expected=f"{exp.role} ({exp.label or exp.placeholder or exp.name})",
                    actual=None,
                    recommendation=(
                        f"Verify missing {exp.role} '{exp.name}' on live UI or update design spec."
                    ),
                )
            )
            continue

        exp_label = (exp.label or exp.text or "").strip()
        live_label = (live.label or live.text or "").strip()
        if exp_label and live_label and exp_label != live_label:
            warnings.append(
                DriftWarning(
                    severity="MEDIUM",
                    category="label_mismatch",
                    element_name=exp.name,
                    expected=exp_label,
                    actual=live_label,
                    recommendation=f"Confirm renamed label '{exp_label}' -> '{live_label}'.",
                )
            )

        if exp.placeholder and live.placeholder and exp.placeholder != live.placeholder:
            warnings.append(
                DriftWarning(
                    severity="MEDIUM",
                    category="placeholder_mismatch",
                    element_name=exp.name,
                    expected=exp.placeholder,
                    actual=live.placeholder,
                    recommendation=f"Update placeholder expectation '{exp.placeholder}' -> '{live.placeholder}'.",
                )
            )

        if exp.enabled != live.enabled:
            warnings.append(
                DriftWarning(
                    severity="MEDIUM",
                    category="state_mismatch",
                    element_name=exp.name,
                    expected=f"enabled={exp.enabled}",
                    actual=f"enabled={live.enabled}",
                    recommendation=f"Verify enabled/disabled state for '{exp.name}'.",
                )
            )

    # 2. Extra undocumented interactive controls on live UI
    for key, live in live_by_key.items():
        if key not in expected_by_key and live.role in CRITICAL_ROLES:
            warnings.append(
                DriftWarning(
                    severity="LOW",
                    category="undocumented_live_control",
                    element_name=live.name,
                    expected=None,
                    actual=f"{live.role} ({live.label or live.placeholder or live.name})",
                    recommendation=f"Queued '{live.name}' for incremental sanity test generation.",
                )
            )

    return warnings


def run_drift_detector(
    project_dir: Path,
    expected_spec: ScreenSpec,
    live_spec: ScreenSpec,
) -> tuple[list[DriftWarning], Path, Path]:
    """Run drift diff and write screen-wise reports/<screen>_drift_warnings.{json,md}."""
    warnings = detect_drift(expected_spec, live_spec)
    reports_dir = project_dir / "reports"
    clean_screen = slugify(live_spec.screen_name)
    json_path = write_json(
        reports_dir / f"{clean_screen}_drift_warnings.json",
        {
            "screen_name": live_spec.screen_name,
            "expected_source": expected_spec.url_or_source,
            "live_source": live_spec.url_or_source,
            "summary": {
                "HIGH": sum(1 for w in warnings if w.severity == "HIGH"),
                "MEDIUM": sum(1 for w in warnings if w.severity == "MEDIUM"),
                "LOW": sum(1 for w in warnings if w.severity == "LOW"),
            },
            "warnings": [w.model_dump() for w in warnings],
        },
    )

    md_lines = [
        f"# Drift Warnings: {live_spec.screen_name}",
        "",
        f"- **Expected Source:** `{expected_spec.url_or_source}`",
        f"- **Live Source:** `{live_spec.url_or_source}`",
        f"- **Counts:** HIGH={sum(1 for w in warnings if w.severity == 'HIGH')}, "
        f"MEDIUM={sum(1 for w in warnings if w.severity == 'MEDIUM')}, "
        f"LOW={sum(1 for w in warnings if w.severity == 'LOW')}",
        "",
    ]
    if not warnings:
        md_lines.append("No UI drift detected between expected spec and live screen.")
    else:
        md_lines.extend([
            "| Severity | Category | Element | Expected | Actual | Recommendation |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for w in warnings:
            md_lines.append(
                f"| {w.severity} | {w.category} | `{w.element_name}` | "
                f"{w.expected or '-'} | {w.actual or '-'} | {w.recommendation} |"
            )

    md_path = reports_dir / f"{clean_screen}_drift_warnings.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return warnings, json_path, md_path
