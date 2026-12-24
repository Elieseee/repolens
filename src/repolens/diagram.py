"""Sanitized Mermaid architecture diagram generator."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from repolens.models import ScanResult


def _node_id(path: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", path)
    if cleaned and cleaned[0].isdigit():
        cleaned = f"n_{cleaned}"
    return cleaned or "root"


def _escape_label(text: str) -> str:
    return text.replace('"', "'")


def generate_mermaid(result: ScanResult, direction: str = "LR", max_nodes: int = 40) -> str:
    """Generate a valid Mermaid flowchart grouping modules by top-level directory."""
    safe_dir = direction.upper() if direction.upper() in ("LR", "TD", "TB", "RL") else "LR"
    lines: list[str] = [f"flowchart {safe_dir}"]

    if result.dependencies:
        node_degree: dict[str, int] = defaultdict(int)
        for edge in result.dependencies:
            node_degree[edge.source] += 1
            node_degree[edge.target] += 1

        ranked_nodes = sorted(
            node_degree.keys(), key=lambda p: (-node_degree[p], p)
        )[:max_nodes]
        allowed = set(ranked_nodes)

        groups: dict[str, list[str]] = defaultdict(list)
        for path in sorted(allowed):
            parts = path.replace("\\", "/").split("/")
            group = "/".join(parts[:-1]) if len(parts) > 1 else "root"
            groups[group].append(path)

        for group_name in sorted(groups.keys()):
            gid = _node_id(f"grp_{group_name}")
            lines.append(f'    subgraph {gid}["{_escape_label(group_name)}"]')
            for path in groups[group_name]:
                label = _escape_label(Path(path).name)
                lines.append(f'        {_node_id(path)}["{label}"]')
            lines.append("    end")

        for edge in result.dependencies:
            if edge.source in allowed and edge.target in allowed:
                lines.append(f"    {_node_id(edge.source)} --> {_node_id(edge.target)}")
    else:
        # Fallback: directory-level language overview
        dir_counts: dict[str, int] = defaultdict(int)
        for file in result.files:
            parts = file.path.replace("\\", "/").split("/")
            folder = parts[0] if len(parts) > 1 else "root"
            dir_counts[folder] += 1

        root_id = _node_id("repository_root")
        root_name = _escape_label(Path(result.root).name or "repository")
        lines.append(f'    {root_id}["{root_name}"]')
        for folder in sorted(dir_counts.keys())[:max_nodes]:
            count = dir_counts[folder]
            label = _escape_label(f"{folder} ({count} files)")
            fid = _node_id(f"dir_{folder}")
            lines.append(f'    {fid}["{label}"]')
            lines.append(f"    {root_id} --> {fid}")

    return "\n".join(lines) + "\n"
