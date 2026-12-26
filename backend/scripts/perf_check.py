"""Performance check with 5,000 leads (Phase 11).

    make perf            (runs: docker compose run --rm backend python scripts/perf_check.py)

1. Creates a throw-away organization "Perf Check <random>" through the API.
2. Inserts 5,000 leads into it with one SQL statement (spread over stages,
   owners, sources and the last 6 months) plus 2,000 timeline entries.
3. Times the pages people use most, through the real API: leads list (first
   page, search, filters), view counts, pipeline board, dashboard, ⌘K search.
   Each is run 5 times; the median is reported.
4. Shows PostgreSQL's plan for the leads list query, so you can see the
   indexes being used (look for "Index Scan" / "Bitmap Index Scan").
5. Deletes the organization again (unless you pass --keep).

Your own data is never touched: everything happens inside the new organization.
Budget: the main pages should answer in well under 300 ms on a laptop.
"""

import argparse
import os
import secrets
import statistics
import sys
import time
from pathlib import Path
from typing import Any

os.environ["AI_TASK_MODE"] = "off"
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["RATE_LIMIT_BACKEND"] = "memory"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.tenancy import system_context
from app.main import create_app
from app.services import organization_admin_service

API = "/api/v1"
LEADS = 5_000
BUDGET_MS = 300

INSERT_LEADS = text(
    """
    WITH stages AS (
        SELECT s.id, s.pipeline_id, row_number() OVER (ORDER BY s.position) - 1 AS n,
               count(*) OVER () AS total
        FROM pipeline_stages s JOIN pipelines p ON p.id = s.pipeline_id
        WHERE p.organization_id = :org AND p.is_default
    ),
    owners AS (
        SELECT id, row_number() OVER (ORDER BY id) - 1 AS n, count(*) OVER () AS total
        FROM organization_memberships WHERE organization_id = :org
    )
    INSERT INTO leads (organization_id, pipeline_id, stage_id, owner_membership_id, first_name,
                       last_name, email, email_normalized, phone, phone_e164, source, score,
                       priority, qualification_status, created_at, last_activity_at, budget_amount)
    SELECT :org, st.pipeline_id, st.id,
           CASE WHEN g % 4 = 0 THEN NULL ELSE ow.id END,
           'Perf' || g, 'Lead', 'perf' || g || '@example.com', 'perf' || g || '@example.com',
           '0300 ' || lpad(g::text, 7, '0'), '+92300' || lpad(g::text, 7, '0'),
           (ARRAY['website_form','manual','referral','campaign','import'])[1 + g % 5],
           g % 101,
           (ARRAY['low','medium','high'])[1 + g % 3],
           'completed',
           now() - (g % 180) * interval '1 day',
           now() - (g % 30) * interval '1 day',
           (1 + g % 90) * 500000
    FROM generate_series(1, :count) AS g
    JOIN stages st ON st.n = g % st.total
    JOIN owners ow ON ow.n = g % ow.total
    """
)
INSERT_ACTIVITY = text(
    """
    INSERT INTO activities (organization_id, lead_id, type, summary, actor_type, created_at)
    SELECT organization_id, id, 'note_added', 'Called, left a message', 'system',
           created_at + interval '1 hour'
    FROM leads WHERE organization_id = :org ORDER BY created_at DESC LIMIT 2000
    """
)


def timed(client: TestClient, path: str, **params: Any) -> float:
    samples = []
    for _ in range(5):
        started = time.perf_counter()
        response = client.get(path, params=params)
        samples.append((time.perf_counter() - started) * 1000)
        if response.status_code != 200:
            raise SystemExit(f"{path} → {response.status_code} {response.text[:200]}")
    return statistics.median(samples)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--keep", action="store_true", help="keep the test organization")
    args = parser.parse_args()
    if get_settings().app_env == "production":
        raise SystemExit("Refusing to run in production.")

    app = create_app()
    client = TestClient(app, base_url="http://testserver")
    client.headers["X-CSRF-Token"] = client.get(f"{API}/auth/csrf").json()["csrf_token"]
    tag = secrets.token_hex(3)
    me = client.post(
        f"{API}/auth/signup",
        json={
            "full_name": "Perf Check",
            "email": f"perf-{tag}@example.com",
            "password": f"Perf-{secrets.token_urlsafe(9)}-7!",
            "organization_name": f"Perf Check {tag}",
            "accept_terms": True,
        },
    )
    if me.status_code != 201:
        raise SystemExit(f"Could not create the test organization: {me.text}")
    org_id = me.json()["organization"]["id"]

    print(f"Inserting {LEADS:,} leads into 'Perf Check {tag}'…")
    with SessionLocal() as db, system_context(db):
        started = time.perf_counter()
        db.execute(INSERT_LEADS, {"org": org_id, "count": LEADS})
        db.execute(INSERT_ACTIVITY, {"org": org_id})
        db.commit()
        db.execute(text("ANALYZE leads"))
        db.execute(text("ANALYZE activities"))
        db.commit()
        print(f"  done in {time.perf_counter() - started:.1f} s")

    stage_id = client.get(f"{API}/pipeline").json()["columns"][1]["stage"]["id"]
    checks = [
        ("Leads list, first page", f"{API}/leads", {}),
        ("Leads list, 100 per page", f"{API}/leads", {"page_size": 100}),
        ("Leads search 'perf42'", f"{API}/leads", {"q": "perf42"}),
        ("Leads by stage + priority", f"{API}/leads", {"stage": stage_id, "priority": "high"}),
        ("Leads sorted by score", f"{API}/leads", {"sort": "score", "order": "desc"}),
        ("View counts (tabs)", f"{API}/leads/counts", {}),
        ("Pipeline board", f"{API}/pipeline", {}),
        ("Dashboard, 30 days", f"{API}/dashboard/overview", {"range": "30d"}),
        ("Dashboard, 12 months", f"{API}/dashboard/overview", {"range": "365d"}),
        ("⌘K search", f"{API}/search", {"q": "perf4"}),
    ]
    print(f"\nMedian of 5 requests (budget {BUDGET_MS} ms):")
    slow = 0
    for label, path, params in checks:
        ms = timed(client, path, **params)
        mark = "ok  " if ms <= BUDGET_MS else "SLOW"
        slow += ms > BUDGET_MS
        print(f"  {mark} {ms:7.1f} ms  {label}")

    print("\nQuery plan of the leads list (first page, newest first):")
    with SessionLocal() as db, system_context(db):
        plan = db.execute(
            text(
                "EXPLAIN ANALYZE SELECT id FROM leads WHERE organization_id = :org "
                "AND archived_at IS NULL ORDER BY created_at DESC LIMIT 10"
            ),
            {"org": org_id},
        ).scalars()
        for line in plan:
            print("  " + line)

    if not args.keep:
        with SessionLocal() as db, system_context(db):
            db.execute(
                text("UPDATE organizations SET deletion_requested_at = now() WHERE id = :org"),
                {"org": org_id},
            )
            db.execute(text("DELETE FROM users WHERE email = :e"), {"e": f"perf-{tag}@example.com"})
            db.commit()
        organization_admin_service.delete_organization(org_id)
        print("\nTest organization deleted.")
    print(f"\n{'All pages within budget.' if not slow else f'{slow} page(s) over budget.'}")


if __name__ == "__main__":
    main()
