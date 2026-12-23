"""Non-lossy, token-lean Figma JSON trimmer for Enterprise Validation Box.

Strips purely visual noise (coordinates, fills, strokes, vector paths, font
styling) from raw Figma REST API JSON while preserving:
  - Component variants and states (disabled, error, loading, hover, selected)
  - Exact validation, helper, and error message text strings
  - Conditional labels, modal headers, tooltips, and role-specific frames
  - Parent-child logical hierarchy so error/helper text stays mapped to inputs
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

PURE_SHAPE_TYPES = frozenset({
    "VECTOR",
    "BOOLEAN_OPERATION",
    "STAR",
    "LINE",
    "ELLIPSE",
    "REGULAR_POLYGON",
    "SLICE",
})

SEMANTIC_HINTS = (
    "button",
    "btn",
    "input",
    "field",
    "text",
    "select",
    "dropdown",
    "checkbox",
    "radio",
    "toggle",
    "switch",
    "tab",
    "link",
    "modal",
    "dialog",
    "drawer",
    "menu",
    "form",
    "nav",
    "submit",
    "search",
    "card",
    "alert",
    "error",
    "warning",
    "helper",
    "hint",
    "validation",
    "required",
    "toast",
    "tooltip",
    "popover",
    "badge",
    "role",
    "admin",
    "user",
    "disabled",
    "loading",
    "spinner",
    "hover",
    "selected",
    "active",
    "empty",
)

STATE_KEYS = ("state", "status", "variant", "disabled", "error", "loading", "hover", "selected", "role")


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_").lower()
    return slug or "screen"


def _extract_roots(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Support full Figma file JSON, /nodes endpoint JSON, or single node JSON."""
    if isinstance(payload.get("nodes"), dict):
        roots: list[tuple[str, dict[str, Any]]] = []
        for node_id, entry in payload["nodes"].items():
            doc = entry.get("document") if isinstance(entry, dict) else None
            if isinstance(doc, dict):
                roots.append((doc.get("name") or node_id, doc))
        if roots:
            return roots

    if isinstance(payload.get("document"), dict):
        doc = payload["document"]
        return [(payload.get("name") or doc.get("name") or "document", doc)]

    if "type" in payload and "name" in payload:
        return [(payload["name"], payload)]

    raise ValueError("Unsupported Figma JSON shape: expected 'nodes', 'document', or a node object.")


def _extract_variants_and_states(node: dict[str, Any]) -> str:
    """Capture component properties, variant attributes, and interactive states."""
    tokens: list[str] = []

    comp_props = node.get("componentProperties")
    if isinstance(comp_props, dict):
        for key, val in comp_props.items():
            clean_key = key.split("#", 1)[0]
            if isinstance(val, dict) and "value" in val:
                tokens.append(f"{clean_key}={val['value']}")
            elif val is not None:
                tokens.append(f"{clean_key}={val}")

    prop_defs = node.get("componentPropertyDefinitions")
    if isinstance(prop_defs, dict):
        for key, meta in prop_defs.items():
            clean_key = key.split("#", 1)[0]
            if isinstance(meta, dict):
                options = meta.get("variantOptions")
                if isinstance(options, list) and options:
                    tokens.append(f"{clean_key}:[{', '.join(map(str, options))}]")
                elif "defaultValue" in meta:
                    tokens.append(f"{clean_key}={meta['defaultValue']}")

    var_props = node.get("variantProperties")
    if isinstance(var_props, dict):
        for key, val in var_props.items():
            tokens.append(f"{key}={val}")

    for key in STATE_KEYS:
        if key in node and node[key] not in (None, False, ""):
            tokens.append(f"{key}={node[key]}")

    # Deduplicate while preserving order
    seen: set[str] = set()
    unique = [t for t in tokens if not (t in seen or seen.add(t))]
    return f" [{', '.join(unique)}]" if unique else ""


def _has_semantic_signal(node: dict[str, Any]) -> bool:
    """Return True if a node carries text, variants, children, or UX state/role cues."""
    chars = node.get("characters")
    if isinstance(chars, str) and chars.strip():
        return True
    if node.get("componentProperties") or node.get("componentPropertyDefinitions") or node.get("variantProperties"):
        return True
    if node.get("children"):
        return True
    name_lower = (node.get("name") or "").lower()
    return any(hint in name_lower for hint in SEMANTIC_HINTS)


def _should_keep(node: dict[str, Any]) -> bool:
    """Keep all non-decorative nodes, including hidden/conditional UX states."""
    node_type = node.get("type", "")
    if node_type in PURE_SHAPE_TYPES:
        return _has_semantic_signal(node)
    if node.get("visible") is False:
        return _has_semantic_signal(node)
    return True


def _walk_node(node: dict[str, Any], depth: int, max_depth: int, lines: list[str]) -> None:
    if depth > max_depth or not _should_keep(node):
        return

    node_type = node.get("type", "NODE")
    name = " ".join((node.get("name") or "Unnamed").split())
    indent = "  " * depth
    parts = [f"{indent}- **{node_type}** `{name}`"]

    node_id = node.get("id")
    if node_id:
        parts.append(f"*(id: {node_id})*")

    if node.get("visible") is False:
        parts.append("[hidden/conditional]")

    state_str = _extract_variants_and_states(node)
    if state_str:
        parts.append(state_str)

    chars = node.get("characters")
    if isinstance(chars, str) and chars.strip():
        # Preserve exact validation/helper/error text (normalize only newlines for Markdown safety)
        exact_text = chars.replace("\r\n", "\n").replace("\n", " \\n ")
        parts.append(f'— `"{exact_text}"`')

    lines.append(" ".join(parts))

    for child in node.get("children") or []:
        if isinstance(child, dict):
            _walk_node(child, depth + 1, max_depth, lines)


def trim_figma_json(
    input_path: Path,
    output_path: Path | None = None,
    screen_name: str | None = None,
    max_depth: int = 16,
) -> Path:
    """Trim visual noise from Figma JSON into a non-lossy Markdown spec."""
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    roots = _extract_roots(payload)

    resolved_name = screen_name or roots[0][0]
    if output_path is None:
        output_path = input_path.parent / "specs" / f"{_slugify(resolved_name)}.md"

    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = [
        f"# Figma Trimmed Spec: {resolved_name}",
        "",
        f"- Source: `{input_path.name}`",
        "",
        "## UI Element & State Hierarchy",
        "",
    ]

    for root_name, root_node in roots:
        if len(roots) > 1:
            lines.append(f"### Frame: {root_name}")
            lines.append("")
        _walk_node(root_node, depth=0, max_depth=max_depth, lines=lines)
        lines.append("")

    output_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Non-lossy trimmer stripping visual noise from Figma JSON into compact Markdown."
    )
    parser.add_argument("input", type=Path, help="Path to raw Figma JSON file.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Output Markdown path (default: <input_dir>/specs/<screen_name>.md).",
    )
    parser.add_argument(
        "-s",
        "--screen-name",
        default=None,
        help="Override screen name for heading and default filename.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=16,
        help="Maximum node tree depth to emit (default: 16).",
    )
    args = parser.parse_args()

    out = trim_figma_json(
        input_path=args.input,
        output_path=args.output,
        screen_name=args.screen_name,
        max_depth=args.max_depth,
    )
    print(f"Wrote trimmed spec: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
