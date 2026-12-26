"""Workflow automation engine (Phase 8).

A workflow is a small graph saved as JSON:

    {"nodes": [{"id": "n1", "type": "trigger.lead_created", "config": {...}, ...}],
     "edges": [{"id": "e1", "source": "n1", "target": "n2", "handle": "out"}]}

- registry.py    every node type (trigger / condition / AI / action / flow) and its settings
- triggers.py    which events start a workflow
- conditions.py  safe rule checks (no eval), with a "missing value" branch
- actions/       what each step does
- validation.py  graph checks that must pass before a workflow can be activated
- engine.py      runs, steps, retries, approvals, cancel, test runs
- templates.py   ready-made workflows

docs/WORKFLOW_ENGINE.md explains the whole thing with diagrams.
"""
