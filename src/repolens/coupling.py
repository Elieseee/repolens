"""Circular dependency detection and Robert C. Martin coupling metrics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from repolens.models import CouplingReport, DependencyEdge, FileMetrics, ModuleCoupling

_MAX_CYCLES = 25
_MAX_CYCLE_DEPTH = 12


def _canonicalize_cycle(cycle: list[str]) -> tuple[str, ...]:
    """Rotate cycle so the lexicographically smallest module appears first."""
    min_idx = min(range(len(cycle)), key=lambda i: cycle[i])
    return tuple(cycle[min_idx:] + cycle[:min_idx])


def _find_cycles(adj: dict[str, list[str]]) -> tuple[tuple[str, ...], ...]:
    """Detect unique elementary cycles using bounded depth-first search."""
    found: set[tuple[str, ...]] = set()
    nodes = sorted(adj.keys())

    for start in nodes:
        if len(found) >= _MAX_CYCLES:
            break
        stack: list[tuple[str, list[str]]] = [(start, [start])]
        while stack and len(found) < _MAX_CYCLES:
            current, path = stack.pop()
            if len(path) > _MAX_CYCLE_DEPTH:
                continue
            for neighbor in adj.get(current, ()):
                if neighbor == start and len(path) >= 2:
                    found.add(_canonicalize_cycle(path))
                elif neighbor > start and neighbor not in path:
                    stack.append((neighbor, [*path, neighbor]))

    return tuple(sorted(found, key=lambda c: (len(c), c)))


def analyze_coupling(
    edges: Sequence[DependencyEdge],
    files: Sequence[FileMetrics],
) -> CouplingReport:
    """Compute fan-in, fan-out, instability, and circular dependency cycles."""
    adj: dict[str, list[str]] = defaultdict(list)
    fan_in: dict[str, int] = defaultdict(int)
    fan_out: dict[str, int] = defaultdict(int)
    all_nodes: set[str] = {f.path for f in files}

    for edge in edges:
        all_nodes.add(edge.source)
        all_nodes.add(edge.target)
        adj[edge.source].append(edge.target)
        fan_out[edge.source] += 1
        fan_in[edge.target] += 1

    for neighbors in adj.values():
        neighbors.sort()

    modules: list[ModuleCoupling] = []
    for path in sorted(all_nodes):
        incoming = fan_in.get(path, 0)
        outgoing = fan_out.get(path, 0)
        total = incoming + outgoing
        if total == 0:
            continue
        instability = outgoing / total
        modules.append(
            ModuleCoupling(
                path=path,
                fan_in=incoming,
                fan_out=outgoing,
                instability=round(instability, 3),
            )
        )

    modules.sort(key=lambda m: (-(m.fan_in + m.fan_out), -m.fan_in, m.path))
    cycles = _find_cycles(adj)
    max_in = max((m.fan_in for m in modules), default=0)
    max_out = max((m.fan_out for m in modules), default=0)

    return CouplingReport(
        cycles=cycles,
        modules=tuple(modules),
        max_fan_in=max_in,
        max_fan_out=max_out,
    )
