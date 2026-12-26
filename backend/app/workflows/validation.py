"""Graph checks. Errors block activation; warnings are shown but don't block.

Rules (BuilderStates board):
- exactly one trigger, and nothing can lead into it
- every step is connected to the trigger, and there are no loops
- each node's settings are valid for its type
- connections use the right handles (Yes / No / Missing, Approved / Rejected)
- "Send approved email" only after "Write reply draft" and a "Human approval"
"""

from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any, Literal

from app.workflows import registry

MAX_NODES = 40
MAX_EDGES = 80


@dataclass(frozen=True)
class Issue:
    message: str
    node_id: str | None = None
    severity: Literal["error", "warning"] = "error"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _nodes(definition: dict[str, Any]) -> list[dict[str, Any]]:
    nodes = definition.get("nodes")
    return [n for n in nodes if isinstance(n, dict)] if isinstance(nodes, list) else []


def _edges(definition: dict[str, Any]) -> list[dict[str, Any]]:
    edges = definition.get("edges")
    return [e for e in edges if isinstance(e, dict)] if isinstance(edges, list) else []


def trigger_node(definition: dict[str, Any]) -> dict[str, Any] | None:
    registry.load_all()
    for node in _nodes(definition):
        node_type = registry.get(str(node.get("type")))
        if node_type is not None and node_type.kind == "trigger":
            return node
    return None


def _reachable(
    start: str, succ: dict[str, list[str]], skip: frozenset[str] | set[str] = frozenset()
) -> set[str]:
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        if current in seen or current in skip:
            continue
        seen.add(current)
        stack.extend(succ.get(current, []))
    return seen


def _has_cycle(ids: list[str], succ: dict[str, list[str]]) -> set[str]:
    """Nodes that are part of a loop (empty set when there is none)."""
    white, grey, black = 0, 1, 2
    color = dict.fromkeys(ids, white)
    in_loop: set[str] = set()

    def visit(node: str, path: list[str]) -> None:
        color[node] = grey
        path.append(node)
        for nxt in succ.get(node, []):
            if color.get(nxt) == grey:
                in_loop.update(path[path.index(nxt) :])
            elif color.get(nxt) == white:
                visit(nxt, path)
        path.pop()
        color[node] = black

    for node in ids:
        if color[node] == white:
            visit(node, [])
    return in_loop


def validate(definition: dict[str, Any], *, include_dev: bool = True) -> list[Issue]:
    registry.load_all()
    issues: list[Issue] = []
    nodes = _nodes(definition)
    edges = _edges(definition)
    if len(nodes) > MAX_NODES:
        return [Issue(f"A workflow can have at most {MAX_NODES} steps.")]
    if len(edges) > MAX_EDGES:
        return [Issue(f"A workflow can have at most {MAX_EDGES} connections.")]

    by_id: dict[str, dict[str, Any]] = {}
    types: dict[str, registry.NodeType] = {}
    for node in nodes:
        node_id = node.get("id")
        if not isinstance(node_id, str) or not 1 <= len(node_id) <= 40:
            issues.append(Issue("A step has an invalid id."))
            continue
        if node_id in by_id:
            issues.append(Issue("Two steps share the same id.", node_id))
            continue
        by_id[node_id] = node
        node_type = registry.get(str(node.get("type")))
        if node_type is None or (node_type.dev_only and not include_dev):
            issues.append(Issue(f"Unknown step type “{node.get('type')}”.", node_id))
            continue
        types[node_id] = node_type
        _, error = node_type.validate_config(node.get("config"))
        if error:
            issues.append(Issue(f"{node_type.label}: {error}", node_id))

    triggers = [nid for nid, t in types.items() if t.kind == "trigger"]
    if not triggers:
        issues.append(Issue("Add a trigger: what should start this workflow?"))
    elif len(triggers) > 1:
        for nid in triggers[1:]:
            issues.append(Issue("Only one trigger is allowed.", nid))

    succ: dict[str, list[str]] = defaultdict(list)
    out_handles: dict[str, set[str]] = defaultdict(set)
    seen_edges: set[tuple[str, str, str]] = set()
    for edge in edges:
        source, target = str(edge.get("source")), str(edge.get("target"))
        handle = str(edge.get("handle") or "out")
        if source not in by_id or target not in by_id:
            issues.append(Issue("A connection points to a step that doesn't exist."))
            continue
        if source == target:
            issues.append(Issue("A step can't connect to itself.", source))
            continue
        source_type, target_type = types.get(source), types.get(target)
        if source_type and handle not in source_type.handles:
            issues.append(Issue(f"“{handle}” isn't an output of {source_type.label}.", source))
            continue
        if target_type and target_type.kind == "trigger":
            issues.append(Issue("Nothing can lead into the trigger.", target))
            continue
        key = (source, handle, target)
        if key in seen_edges:
            continue
        seen_edges.add(key)
        succ[source].append(target)
        out_handles[source].add(handle)

    loop = _has_cycle(list(by_id), succ)
    for nid in sorted(loop):
        issues.append(Issue("This step is part of a loop. Workflows must flow one way.", nid))

    if len(triggers) == 1:
        start = triggers[0]
        if not succ.get(start):
            issues.append(Issue("Connect the trigger to a first step.", start))
        reachable = _reachable(start, succ)
        for nid in by_id:
            if nid not in reachable:
                issues.append(Issue("This step isn't connected to the trigger.", nid))

        approvals = {nid for nid, t in types.items() if t.key == "flow.approval"}
        drafts = {nid for nid, t in types.items() if t.key == "ai.create_draft"}
        for nid, node_type in types.items():
            if node_type.key != "action.send_email" or nid not in reachable:
                continue
            if nid in _reachable(start, succ, skip=approvals):
                issues.append(
                    Issue("“Send approved email” needs a Human approval step before it.", nid)
                )
            if not any(nid in _reachable(d, succ) for d in drafts):
                issues.append(
                    Issue("“Send approved email” needs “Write reply draft” before it.", nid)
                )

    for nid, node_type in types.items():
        if node_type.kind in ("condition", "approval"):
            missing = [h for h in node_type.handles if h != "missing" and h not in out_handles[nid]]
            if len(missing) == len([h for h in node_type.handles if h != "missing"]):
                issues.append(Issue(f"{node_type.label}: connect at least one branch.", nid))
            for handle in missing:
                issues.append(
                    Issue(
                        f"{node_type.label}: nothing on “{handle.title()}”, "
                        "the run just ends there.",
                        nid,
                        "warning",
                    )
                )
    return issues


def errors(issues: list[Issue]) -> list[Issue]:
    return [i for i in issues if i.severity == "error"]
