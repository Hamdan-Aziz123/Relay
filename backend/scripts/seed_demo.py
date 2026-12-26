"""Fill an empty Relay database with a realistic demo (Phase 11).

    make seed            (runs: docker compose run --rm backend python scripts/seed_demo.py)

What it creates
- "Skyline Realty": 8 team members (Owner, Admin, 2 Sales Managers, 4 Sales Agents),
  60 leads over the last 12 weeks (website inquiries and leads added by hand),
  AI qualifications, conversations with customer replies, meetings, workflows with
  run history (including one failed run you can retry).
- "Brightline Properties": a second organization with its own leads, to show
  that organizations never see each other's data.

How
- Everything goes through the real API (in this process), so the data follows
  every rule the app enforces: deduplication, permissions, audit log, timeline.
- AI results come from Relay's built-in rule-based model, so seeding doesn't
  need Ollama and finishes in about a minute. Real AI runs on new leads after.
- No email leaves this process: invitations are read from memory. Customer
  emails from workflows still go only to Mailpit.

Safety
- Refuses to run if the demo owner already exists (run `make reset` first).
- Refuses to run when APP_ENV=production.
- The password is never stored in a file: set DEMO_PASSWORD, or a random one is
  printed once at the end.
"""

import os
import random
import secrets
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

# Before the app is imported: run jobs here, keep emails in memory.
os.environ["AI_TASK_MODE"] = "off"
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["RATE_LIMIT_BACKEND"] = "memory"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.ai.client import RuleBasedProvider
from app.ai.inbox_tasks import process_sentiment_task
from app.ai.qualification import process_qualification_task
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter
from app.core.tenancy import system_context
from app.main import create_app
from app.models import AITask, Lead, PipelineStage, User
from app.services import ai_task_service, email_service
from app.workflows import engine

API = "/api/v1"
TZ = ZoneInfo("Asia/Karachi")
RULES = RuleBasedProvider()
rng = random.Random(2026)  # noqa: S311 - demo data, not security: the same demo every time

TEAM = [
    ("Ali Raza", "ali@skylinerealty.pk", "owner"),
    ("Sana Mirza", "sana@skylinerealty.pk", "admin"),
    ("Omar Farooq", "omar@skylinerealty.pk", "sales_manager"),
    ("Hina Akram", "hina@skylinerealty.pk", "sales_manager"),
    ("Bilal Ahmed", "bilal@skylinerealty.pk", "sales_agent"),
    ("Zoya Khan", "zoya@skylinerealty.pk", "sales_agent"),
    ("Usman Tariq", "usman@skylinerealty.pk", "sales_agent"),
    ("Ayesha Siddiqui", "ayesha@skylinerealty.pk", "sales_agent"),
]
FIRST = [
    "Ahmed", "Fatima", "Hamza", "Mariam", "Saad", "Iqra", "Danish", "Noor", "Fahad", "Amna",
    "Talha", "Rabia", "Kashif", "Mehwish", "Junaid", "Sadia", "Imran", "Maham", "Shoaib", "Laiba",
    "Waqas", "Anum", "Raza", "Komal", "Adeel", "Nida", "Faisal", "Hira", "Asad", "Sobia",
]  # fmt: skip
LAST = [
    "Khan",
    "Malik",
    "Qureshi",
    "Butt",
    "Chaudhry",
    "Sheikh",
    "Hussain",
    "Iqbal",
    "Javed",
    "Aslam",
]
AREAS = [
    ("DHA Phase 6", "Lahore"), ("Gulberg III", "Lahore"), ("Bahria Town", "Lahore"),
    ("Johar Town", "Lahore"), ("Clifton", "Karachi"), ("DHA Phase 8", "Karachi"),
    ("F-7", "Islamabad"), ("E-11", "Islamabad"), ("Bahria Enclave", "Islamabad"),
]  # fmt: skip
WANTS = [
    ("3-bed apartment", "4 crore", "We are a family of five and want to move within 3 months."),
    ("10 marla house", "6.5 crore", "Looking for a house near a good school, ready to buy soon."),
    ("1 kanal plot", "9 crore", "Investor. I want a corner plot, payment plan is a plus."),
    ("2-bed apartment", "1.8 crore", "First home for me and my wife, need bank financing."),
    ("Commercial shop", "3 crore", "Want a shop on a main boulevard for my pharmacy."),
    ("Office space", "2.5 crore", "Small software company, 20 people, need parking."),
    ("5 marla house", "2.2 crore", "Just browsing prices for next year, no rush."),
]
REPLIES = [
    "Thank you! Can we visit the property this Saturday morning?",
    "The price is too high for us. Is there any flexibility?",
    "I am still waiting for the brochure you promised. Very disappointed with the delay.",
    "Great, my wife and I loved the photos. Please share the payment plan.",
    "Can you send the location pin and the documents list?",
    "We decided to look elsewhere, sorry.",
    "Is the corner unit still available? We can pay the token this week.",
    "Please call me after 6 pm, I am at work during the day.",
]


def password() -> str:
    chosen = os.environ.get("DEMO_PASSWORD")
    if chosen:
        return chosen
    return f"Relay-{secrets.token_urlsafe(9)}-7!"


def browser(app: Any) -> TestClient:
    client = TestClient(app, base_url="http://testserver")
    client.__enter__()
    client.headers["X-CSRF-Token"] = client.get(f"{API}/auth/csrf").json()["csrf_token"]
    return client


def ok(response: Any, expected: int = 200) -> Any:
    if response.status_code != expected:
        raise SystemExit(
            f"Seeding stopped: {response.request.url} → {response.status_code} {response.text}"
        )
    return response.json() if response.content else None


def invite_token() -> str:
    for message in reversed(email_service.MEMORY_OUTBOX):
        for word in message.text.split():
            if "/invite/" in word:
                return word.split("/invite/", 1)[1].strip()
    raise SystemExit("No invitation email was produced.")


def dispatch_and_run(rounds: int = 3, minutes: float = 0) -> None:
    """Do the work Celery would do: events, AI jobs (rules model), workflow steps."""
    moment = datetime.now(UTC) + timedelta(minutes=minutes)
    for _ in range(rounds):
        with SessionLocal() as db:
            while ai_task_service.dispatch_events(db):
                pass
        with SessionLocal() as db, system_context(db):
            queued = db.execute(
                select(AITask.id, AITask.type).where(
                    AITask.status == "queued", AITask.type.in_(("qualification", "sentiment"))
                )
            ).all()
        for task_id, task_type in queued:
            if task_type == "qualification":
                process_qualification_task(task_id, provider=RULES)
            else:
                process_sentiment_task(task_id, provider=RULES)
        with SessionLocal() as db, system_context(db):
            engine.run_due_inline(db, now=moment)


def verify_emails(emails: list[str]) -> None:
    """Demo accounts count as confirmed (nobody opens the sign-up emails here)."""
    with SessionLocal() as db, system_context(db):
        db.execute(
            update(User).where(User.email.in_(emails)).values(email_verified_at=datetime.now(UTC))
        )
        db.commit()


def workday_slot(days_ahead: int, hour: int) -> tuple[str, str]:
    day = datetime.now(TZ).date() + timedelta(days=days_ahead)
    while day.weekday() >= 5:  # Saturday / Sunday
        day += timedelta(days=1)
    start = datetime(day.year, day.month, day.day, hour, 0, tzinfo=TZ)
    return start.isoformat(), (start + timedelta(hours=1)).isoformat()


def main() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise SystemExit("Refusing to seed demo data in production.")
    with SessionLocal() as db, system_context(db):
        if db.scalar(select(User.id).where(User.email == TEAM[0][1])) is not None:
            raise SystemExit(
                "Demo data already exists. Run `make reset` (deletes ALL local data) first."
            )

    app = create_app()
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    secret = password()

    # ---------------------------------------------------------------- team
    print("Creating Skyline Realty and its team…")
    owner = browser(app)
    name, email, _ = TEAM[0]
    me = ok(
        owner.post(
            f"{API}/auth/signup",
            json={
                "full_name": name,
                "email": email,
                "password": secret,
                "organization_name": "Skyline Realty",
                "accept_terms": True,
            },
        ),
        201,
    )
    org_id = uuid.UUID(me["organization"]["id"])
    form_slug = me["organization"]["slug"]
    members: dict[str, dict[str, Any]] = {}
    for name, email, role in TEAM[1:]:
        ok(owner.post(f"{API}/team/invitations", json={"email": email, "role_key": role}), 201)
        person = browser(app)
        joined = ok(
            person.post(
                f"{API}/invitations/{invite_token()}/accept",
                json={"full_name": name, "password": secret},
            )
        )
        members[email] = {"client": person, "membership_id": joined["membership_id"], "role": role}
    agents = [m["membership_id"] for m in members.values() if m["role"] == "sales_agent"]
    verify_emails([email for _, email, _ in TEAM])

    # ---------------------------------------------------------------- workflows
    print("Adding workflows…")
    workflows: dict[str, str] = {}
    for template in ok(owner.get(f"{API}/workflow-templates")):
        created = ok(owner.post(f"{API}/workflows", json={"template_key": template["key"]}), 201)
        workflows[template["key"]] = created["id"]
    for key in ("returning_customer", "sentiment_escalation", "demo_always_fails"):
        if key in workflows:
            ok(owner.post(f"{API}/workflows/{workflows[key]}/activate"))

    # One lead added by hand meets the "always fails" demo workflow → one failed run.
    ok(
        owner.post(
            f"{API}/leads",
            json={"first_name": "Test", "last_name": "Retry", "email": "retry.demo@example.com"},
        ),
        201,
    )
    for minutes in (0, 1, 5, 15):
        dispatch_and_run(rounds=1, minutes=minutes)
    if "demo_always_fails" in workflows:
        ok(owner.post(f"{API}/workflows/{workflows['demo_always_fails']}/deactivate"))

    # ---------------------------------------------------------------- leads
    print("Adding 60 leads (35 website inquiries, 25 added by hand)…")
    visitor = TestClient(app, base_url="http://testserver")
    people: list[tuple[str, str]] = []
    for i in range(60):
        first, last = FIRST[i % len(FIRST)], LAST[(i * 7) % len(LAST)]
        mail = f"{first.lower()}.{last.lower()}{i + 1}@example.com"
        phone = f"+92 3{rng.choice('01234')}{rng.randint(0, 9)} {rng.randint(1000000, 9999999)}"
        area, city = rng.choice(AREAS)
        want, budget, story = rng.choice(WANTS)
        if i < 35:
            visitor.headers["X-Forwarded-For"] = f"198.51.100.{i + 1}"
            ok(
                visitor.post(
                    f"{API}/public/forms/{form_slug}/inquiries",
                    json={
                        "submission_id": str(uuid.uuid4()),
                        "full_name": f"{first} {last}",
                        "email": mail,
                        "phone": phone,
                        "interest": want,
                        "budget": budget,
                        "location": f"{area}, {city}",
                        "timeline": rng.choice(["1 month", "3 months", "6 months", "Next year"]),
                        "message": f"{story} Interested in {area}.",
                        "consent": True,
                    },
                ),
                201,
            )
        else:
            ok(
                owner.post(
                    f"{API}/leads",
                    json={
                        "first_name": first,
                        "last_name": last,
                        "email": mail,
                        "phone": phone,
                        "source": rng.choice(
                            ["referral", "phone_call", "social_media", "campaign", "manual"]
                        ),
                        "budget": budget,
                        "location": f"{area}, {city}",
                        "requirements": f"{want}. {story}",
                        "owner_membership_id": agents[i % len(agents)],
                    },
                ),
                201,
            )
        people.append((mail, f"{first} {last}"))
    dispatch_and_run(rounds=3)

    # Owners for most website leads (a few stay unassigned on purpose).
    leads = {
        lead["email"]: lead
        for lead in ok(owner.get(f"{API}/leads", params={"page_size": 100}))["items"]
    }
    for index, (mail, _) in enumerate(people[:35]):
        if index % 6 != 5:
            lead = leads[mail]
            ok(
                owner.patch(
                    f"{API}/leads/{lead['id']}",
                    json={"owner_membership_id": agents[index % len(agents)]},
                )
            )

    # ---------------------------------------------------------------- pipeline
    print("Moving leads through the pipeline…")
    stages = {
        c["stage"]["name"]: c["stage"]["id"] for c in ok(owner.get(f"{API}/pipeline"))["columns"]
    }
    plan = ["Qualified"] * 10 + ["Contacted"] * 9 + ["Proposal"] * 6 + ["Won"] * 7 + ["Lost"] * 5
    for (mail, _), target in zip(people[3:], plan, strict=False):
        if target not in stages:
            continue
        lead = ok(owner.get(f"{API}/leads/{leads[mail]['id']}"))
        extra = (
            {"lost_reason": rng.choice(["Budget", "Bought elsewhere", "Not responding"])}
            if target == "Lost"
            else {}
        )
        ok(
            owner.patch(
                f"{API}/leads/{lead['id']}/stage",
                json={"stage_id": stages[target], "version": lead["version"], **extra},
            )
        )

    # ---------------------------------------------------------------- conversations
    print("Adding customer replies and meetings…")
    for (mail, _), reply in zip(people[:8], REPLIES, strict=True):
        ok(
            owner.post(
                f"{API}/dev/inbound-email",
                json={"from_email": mail, "subject": "Re: your inquiry", "body": reply},
            ),
            201,
        )
    dispatch_and_run(rounds=3)

    for n, (mail, full) in enumerate(people[10:22]):
        lead = leads[mail]
        start, end = workday_slot(1 + n, 11 + n % 5)
        ok(
            owner.post(
                f"{API}/meetings",
                json={
                    "title": f"Site visit with {full}",
                    "type": "site_visit" if n % 3 else "call",
                    "starts_at": start,
                    "ends_at": end,
                    "lead_id": lead["id"],
                    "location": rng.choice(AREAS)[0],
                    "allow_outside_hours": True,
                },
            ),
            201,
        )

    # ---------------------------------------------------------------- history
    print("Spreading the history over the last 12 weeks…")
    now = datetime.now(UTC)
    with SessionLocal() as db, system_context(db):
        rows = db.execute(
            select(Lead, PipelineStage.kind)
            .join(PipelineStage, PipelineStage.id == Lead.stage_id)
            .where(Lead.organization_id == org_id)  # only the demo organization
        ).all()
        for lead, kind in rows:
            created = now - timedelta(days=rng.randint(0, 82), hours=rng.randint(0, 23))
            lead.created_at = created
            lead.last_activity_at = max(created, now - timedelta(days=rng.randint(0, 10)))
            if kind != "open" or lead.stage.name in ("Contacted", "Proposal"):
                lead.last_contacted_at = created + timedelta(hours=rng.randint(2, 48))
            if kind in ("won", "lost"):
                lead.closed_at = min(now, created + timedelta(days=rng.randint(5, 30)))
        db.commit()

    # ---------------------------------------------------------------- second organization
    print("Creating Brightline Properties (a separate organization)…")
    other = browser(app)
    ok(
        other.post(
            f"{API}/auth/signup",
            json={
                "full_name": "Fatima Noor",
                "email": "fatima@brightline.pk",
                "password": secret,
                "organization_name": "Brightline Properties",
                "accept_terms": True,
            },
        ),
        201,
    )
    for i, (first, last) in enumerate(
        [
            ("Kamran", "Ali"),
            ("Rida", "Shah"),
            ("Naveed", "Akhtar"),
            ("Saba", "Riaz"),
            ("Yasir", "Hameed"),
        ]
    ):
        ok(
            other.post(
                f"{API}/leads",
                json={
                    "first_name": first,
                    "last_name": last,
                    "email": f"{first.lower()}{i}@example.org",
                },
            ),
            201,
        )
    verify_emails(["fatima@brightline.pk"])
    dispatch_and_run(rounds=2)

    print("\nDone. Sign in at http://localhost:3000 with any of these:")
    for name, email, role in TEAM:
        print(f"  {email:<28} {role.replace('_', ' ').title():<14} {name}")
    print("  fatima@brightline.pk         Owner          (second organization)")
    if not os.environ.get("DEMO_PASSWORD"):
        print(f"\nPassword for every demo account (shown once, not saved anywhere): {secret}")
    else:
        print("\nPassword: the DEMO_PASSWORD you set.")


if __name__ == "__main__":
    main()
