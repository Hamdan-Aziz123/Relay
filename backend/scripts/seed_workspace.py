"""Fill YOUR OWN workspace with lots of realistic demo data, so every page has something to show.

    make seed-workspace NAME="Your Name" EMAIL=you@example.com ORG="Your Company"

The script asks for the password twice (it is never saved in a file). For scripts
you can set SEED_PASSWORD instead.

What it creates in the organization (a software house that sells web, app and AI projects)
- Team: you (Owner), an Admin, a Sales Manager, two Sales Agents, one deactivated agent,
  one pending invitation with a custom role ("Marketing Analyst"), an assignment group.
- About 125 leads: website inquiries, leads added by hand, a CSV import (with a few bad
  rows) and a cancelled import; owners, deal values, priorities, follow-ups (overdue,
  today, upcoming), notes, archived leads, returning customers.
- Pipeline: an extra "Negotiation" stage, a second pipeline, leads in every stage,
  Won deals with values and Lost deals with reasons; history spread over 12 weeks.
- Inbox: customer replies (happy and unhappy), AI drafts in every state (ready, waiting
  for approval, approved and sent, rejected), manual replies, internal notes,
  AI summaries, read / closed conversations.
- Calendar: past (completed) meetings, upcoming meetings for each person, meetings
  waiting for confirmation, cancelled meetings, internal meetings.
- Automations: every template, some active, run history including a failed run to retry.
- AI agent, organization and calendar settings filled in; notifications for you.

If the email already has an account, the script signs in with the password you type and
adds the organization to that account (nothing existing is changed or deleted).

Safety: refuses in production; refuses if the organization already exists for you; all
customers use @example.com addresses and emails only go to Mailpit; AI results come from
Relay's built-in rule-based model (no Ollama needed, about 2-3 minutes).
"""

import argparse
import getpass
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

os.environ["AI_TASK_MODE"] = "off"
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["RATE_LIMIT_BACKEND"] = "memory"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import seed_demo as base
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from app.ai.inbox_tasks import process_draft_task, process_sentiment_task, process_summary_task
from app.ai.qualification import process_qualification_task
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.rate_limit import Counter, MemoryRateLimiter, get_rate_limiter
from app.core.security import password_problems
from app.core.tenancy import system_context
from app.main import create_app
from app.models import (
    AITask,
    Conversation,
    Lead,
    Meeting,
    MeetingReminder,
    Pipeline,
    PipelineStage,
    User,
)
from app.services import ai_task_service
from app.workflows import engine

API = base.API
TZ = base.TZ
RULES = base.RULES
ok = base.ok
rng = base.random.Random(116)

TEAM = [
    # name, email, role, stays active
    ("Areeba Shah", "areeba@anchorsoft.pk", "admin", True),
    ("Zain Malik", "zain@anchorsoft.pk", "sales_manager", True),
    ("Mahnoor Iqbal", "mahnoor@anchorsoft.pk", "sales_agent", True),
    ("Saad Hassan", "saad@anchorsoft.pk", "sales_agent", True),
    ("Fahad Noor", "fahad@anchorsoft.pk", "sales_agent", False),  # left the company
]
PENDING_INVITE = "talha@anchorsoft.pk"

FIRST = [
    "Ahmed", "Fatima", "Hamza", "Mariam", "Saad", "Iqra", "Danish", "Noor", "Fahad", "Amna",
    "Talha", "Rabia", "Kashif", "Mehwish", "Junaid", "Sadia", "Imran", "Maham", "Shoaib", "Laiba",
    "Waqas", "Anum", "Raza", "Komal", "Adeel", "Nida", "Faisal", "Hira", "Asad", "Sobia",
    "Usama", "Zara", "Bilal", "Areej", "Haris", "Sana", "Omer", "Kinza", "Ali", "Minahil",
]  # fmt: skip
LAST = [
    "Khan", "Malik", "Qureshi", "Butt", "Chaudhry", "Sheikh", "Hussain", "Iqbal", "Javed",
    "Aslam", "Rehman", "Siddiqui", "Mirza", "Abbasi", "Raza",
]  # fmt: skip
COMPANIES = [
    "Leather Lane", "QuickBite Foods", "Faisal Weaving Mills", "CareWell Clinics",
    "Crescent Schools", "Indus Freight", "AgriMart", "Zarai Tech", "Mehran Auto Parts",
    "Saffron Kitchens", "Kohsar Hotels", "Thar Solar", "Bolan Dates Co", "Hunza Organics",
    "Shalimar Garments", "Anarkali Crafts", "Ravi Sports", "Margalla Homes", "Chenab Pharma",
    "Gulshan Couriers", "Clifton Dental", "Seaview Travels", "Nexa Fintech", "PakPay Wallet",
    "Urban Threads", "Bright Minds Academy", "Rooh Perfumes", "Desi Bazaar", "Cargo Dost",
    "Zameen Builders", "Hikmat Pharmacy", "Blue Lagoon Resorts", "SkillUp Pakistan",
    "Mazaa Bakery", "Al-Noor Hospital", "FitZone Gyms", "Smart Agro", "Royal Caterers",
    "TechNest", "GreenLeaf Tea",
]  # fmt: skip
CITIES = [
    "Lahore", "Lahore", "Karachi", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
    "Multan", "Sialkot", "Peshawar", "Dubai, UAE", "London, UK",
]  # fmt: skip
# interest, budget text, deal value (PKR), what the customer wrote
SERVICES = [
    ("E-commerce website", "PKR 12 lakh", 1_200_000,
     "We sell handmade products and want an online store with card and JazzCash payments."),
    ("Mobile app (iOS + Android)", "PKR 35 lakh", 3_500_000,
     "Delivery startup: we need a customer app, a rider app and an admin panel."),
    ("ERP / inventory system", "PKR 50 lakh", 5_000_000,
     "Factory with 3 warehouses. Stock is tracked in Excel today and we lose track."),
    ("Website redesign", "PKR 4 lakh", 400_000,
     "Our website looks old and is very slow on phones. We need it before the expo."),
    ("AI chatbot for support", "PKR 8 lakh", 800_000,
     "We get 300 WhatsApp questions a day. Want a bot that answers in Urdu and English."),
    ("SaaS MVP", "PKR 25 lakh", 2_500_000,
     "Funded founder. Need an MVP for clinic appointment booking within 3 months."),
    ("UI/UX design", "PKR 6 lakh", 600_000,
     "Need Figma designs for our mobile banking app refresh, about 40 screens."),
    ("Dedicated developers", "PKR 9 lakh per month", 900_000,
     "Need 2 React developers to join our team for 6 months."),
    ("School management system", "PKR 15 lakh", 1_500_000,
     "Chain of 4 campuses. Need fees, attendance, results and a parent app."),
    ("Cloud migration", "PKR 18 lakh", 1_800_000,
     "Move our on-premise servers to the cloud and set up daily backups."),
    ("Just exploring", "Not sure yet", 250_000,
     "Collecting quotes for next year's budget, no rush."),
]  # fmt: skip
TIMELINES = ["ASAP", "1 month", "3 months", "6 months", "Next year"]
REPLIES = [
    "Thanks for the quick reply! Can we do a call on Tuesday to discuss the scope?",
    "The quote is higher than we expected. Can you share a phased plan with a smaller first phase?",
    "Still waiting for the proposal you promised last week. This delay is really frustrating.",
    "Loved your portfolio. Please share two or three references from e-commerce clients.",
    "Can you sign an NDA before we share our requirements document?",
    "We have decided to go with another vendor, sorry. Thank you for your time.",
    "Our board approved the budget. What are the next steps to get started?",
    "Please call me after 5 pm, I am in meetings all day.",
    "The demo app crashed twice on my phone. I am not happy with this at all.",
    "Do you offer maintenance after launch? How much per month?",
    "Can the app work offline for our field staff? Network is weak in rural areas.",
    "Please send the invoice for the advance payment, finance will release it this week.",
    "Is it possible to integrate with our existing QuickBooks setup?",
    "Your team was very helpful in the meeting. Looking forward to the proposal.",
    "Why has nobody called me back? I filled the form three days ago. Very poor service.",
    "Can we start with a 2-week paid trial sprint before signing the full contract?",
    "We need Urdu language support in the app. Is that included in the price?",
    "Please share the timeline in weeks, our launch is tied to Ramadan.",
    "Who will be our project manager? We'd like one point of contact.",
    "Thanks, the proposal looks good. Let's schedule the kickoff meeting.",
]
FOLLOW_UPS = [
    "Thanks for clarifying. One more question: who owns the source code after delivery?",
    "Perfect, the phased plan works for us. Please send the contract.",
    "Got it. Can you also include a cost for hosting for the first year?",
    "Thank you, we've shared this with our CEO and will confirm by Friday.",
]
LEAD_NOTES = [
    "Called the client: decision maker is the CEO, budget approved for this quarter.",
    "They currently use a WordPress site with WooCommerce, want to move away from it.",
    "Asked for a fixed price. Suggested milestones: design, build, launch.",
    "Competitor quoted 20% lower but with no maintenance. We should highlight our support.",
    "Client prefers WhatsApp for quick questions, email for documents.",
    "Sent our portfolio PDF and two case studies.",
    "Requires invoice in USD, company is registered in Dubai.",
    "Very interested in AI features, ask our ML team to join the next call.",
    "Follow up after Eid, the owner is travelling until then.",
    "Needs a signed NDA before sharing the requirements.",
    "Good fit for our Flutter team; similar to the delivery app we built last year.",
    "Budget is tight. Offer a smaller MVP first.",
]
CONVERSATION_NOTES = [
    "Zain, can you join this call? They asked about the enterprise plan.",
    "Customer sounds upset: call today, don't just email.",
    "Pricing questions: share the phased plan from the shared drive.",
    "Sent the NDA from DocuSign, waiting for the signature.",
    "Good lead. Let's prepare a quick prototype for the next meeting.",
]
LOST_REASONS = ["Budget", "Went with a competitor", "Not responding", "Project postponed"]


class SeedLimiter(MemoryRateLimiter):
    """The public form's limits are for real visitors; this seed sends many inquiries at once."""

    def increment(self, key: str, window_seconds: int) -> Counter:
        if key.startswith("inquiry-"):
            return Counter(1, window_seconds)
        return super().increment(key, window_seconds)


PROCESSORS = {
    "qualification": process_qualification_task,
    "sentiment": process_sentiment_task,
    "draft": process_draft_task,
    "summary": process_summary_task,
}


def run_jobs(org_id: uuid.UUID, rounds: int = 3, minutes: float = 0) -> None:
    """Do what the Celery workers would do: events, AI jobs (rule-based model), workflow steps."""
    moment = datetime.now(UTC) + timedelta(minutes=minutes)
    for _ in range(rounds):
        with SessionLocal() as db:
            while ai_task_service.dispatch_events(db):
                pass
        with SessionLocal() as db, system_context(db):
            queued = db.execute(
                select(AITask.id, AITask.type).where(
                    AITask.organization_id == org_id,
                    AITask.status == "queued",
                    AITask.type.in_(tuple(PROCESSORS)),
                )
            ).all()
        for task_id, task_type in queued:
            PROCESSORS[task_type](task_id, provider=RULES)
        with SessionLocal() as db, system_context(db):
            engine.run_due_inline(db, now=moment)


def accepted(response: Any, *codes: int) -> Any:
    if response.status_code not in codes:
        raise SystemExit(
            f"Seeding stopped: {response.request.url} → {response.status_code} {response.text}"
        )
    return response.json() if response.content else None


def lead_ids(org_id: uuid.UUID) -> dict[str, uuid.UUID]:
    with SessionLocal() as db, system_context(db):
        rows = db.execute(
            select(Lead.email_normalized, Lead.id).where(Lead.organization_id == org_id)
        ).all()
    return {email: lead_id for email, lead_id in rows if email}


def conversation_of(lead_id: uuid.UUID) -> uuid.UUID | None:
    with SessionLocal() as db, system_context(db):
        return db.scalar(
            select(Conversation.id)
            .where(Conversation.lead_id == lead_id)
            .order_by(Conversation.last_message_at.desc())
            .limit(1)
        )


def workday(days: int) -> datetime:
    """Midnight of a Monday-Friday date `days` from today (steps away from weekends)."""
    day = datetime.now(TZ).date() + timedelta(days=days)
    step = 1 if days >= 0 else -1
    while day.weekday() >= 5:
        day += timedelta(days=step)
    return datetime(day.year, day.month, day.day, tzinfo=TZ)


def ask_password(email: str) -> str:
    chosen = os.environ.get("SEED_PASSWORD")
    if not chosen:
        chosen = getpass.getpass(f"Password for {email} (and the demo teammates): ")
        if getpass.getpass("Type it again: ") != chosen:
            raise SystemExit("The two passwords are different. Nothing was created.")
    problems = password_problems(chosen, email)
    if problems:
        raise SystemExit("Password not accepted: " + " ".join(problems))
    return chosen


def owner_session(app: Any, name: str, email: str, org: str, secret: str) -> tuple[Any, dict]:
    """Sign up, or (if the account exists) sign in and add the organization to it."""
    client = base.browser(app)
    with SessionLocal() as db, system_context(db):
        exists = db.scalar(select(User.id).where(func.lower(User.email) == email.lower()))
    industry = "Software & IT Services"
    if exists is None:
        me = ok(
            client.post(
                f"{API}/auth/signup",
                json={
                    "full_name": name,
                    "email": email,
                    "password": secret,
                    "organization_name": org,
                    "industry": industry,
                    "accept_terms": True,
                },
            ),
            201,
        )
        return client, me
    print(f"{email} already has an account: signing in and adding {org} to it…")
    login = client.post(f"{API}/auth/login", json={"email": email, "password": secret})
    if login.status_code != 200:
        raise SystemExit(
            "That account exists but the password didn't work. Use the account's password, "
            "or run `make reset` (deletes ALL local data) and try again."
        )
    if any(o["name"].strip().lower() == org.lower() for o in login.json()["organizations"]):
        raise SystemExit(
            f"{email} already has an organization called {org}. Nothing was changed. "
            "To start again: `make reset` (deletes ALL local data)."
        )
    me = ok(client.post(f"{API}/auth/organizations", json={"name": org, "industry": industry}), 201)
    if (me.get("organization") or {}).get("name") != org:
        new = next(o for o in me["organizations"] if o["name"] == org)
        me = ok(client.post(f"{API}/auth/switch-organization", json={"organization_id": new["id"]}))
    return client, me


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--name", required=True, help="Your full name")
    parser.add_argument("--email", required=True, help="Your sign-in email")
    parser.add_argument("--org", required=True, help="Organization name")
    args = parser.parse_args()
    name, email, org = args.name.strip(), args.email.strip().lower(), args.org.strip()

    if get_settings().app_env == "production":
        raise SystemExit("Refusing to seed demo data in production.")
    with SessionLocal() as db, system_context(db):
        taken = db.scalars(
            select(User.email).where(
                func.lower(User.email).in_([t[1] for t in TEAM] + [PENDING_INVITE])
            )
        ).all()
    if taken:
        raise SystemExit(
            f"Demo teammates already exist ({', '.join(taken)}). This workspace was seeded "
            "before. To start again: `make reset` (deletes ALL local data)."
        )
    secret = ask_password(email)

    app = create_app()
    limiter = SeedLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    clients: list[TestClient] = []

    # ------------------------------------------------------------ organization and settings
    print(f"Creating {org}…")
    owner, me = owner_session(app, name, email, org, secret)
    clients.append(owner)
    org_id = uuid.UUID(me["organization"]["id"])
    form_slug = me["organization"]["slug"]
    my_membership = me["membership_id"]
    base.verify_emails([email])

    ok(
        owner.patch(
            f"{API}/organizations/current",
            json={
                "industry": "Software & IT Services",
                "phone": "+92 42 3500 1160",
                "description": "Software house building websites, mobile apps, ERPs and AI "
                "assistants for businesses in Pakistan and the Gulf.",
                "timezone": "Asia/Karachi",
                "currency": "PKR",
            },
        )
    )
    ok(
        owner.patch(
            f"{API}/ai-agent/config",
            json={
                "agent_name": f"{org} Assistant",
                "business_name": org,
                "business_description": "We design and build websites, mobile apps, ERP "
                "systems and AI chatbots. Fixed-price projects or dedicated teams.",
                "industry": "Software & IT Services",
                "business_services": [
                    "Websites & e-commerce",
                    "Mobile apps",
                    "ERP & business software",
                    "AI chatbots",
                    "UI/UX design",
                    "Dedicated developers",
                    "Cloud & DevOps",
                ],
                "tone": "friendly",
                "email_signature": f"{name}\n{org}\n+92 42 3500 1160",
                "response_length": "medium",
                "require_email_approval": True,
            },
        )
    )
    ok(
        owner.patch(
            f"{API}/calendar/settings",
            json={"buffer_minutes": 15, "default_duration_minutes": 60},
        )
    )

    # ------------------------------------------------------------ team
    print("Adding the team (Admin, Sales Manager, 2 Sales Agents, 1 former agent)…")
    roles = ok(
        owner.post(
            f"{API}/roles",
            json={
                "name": "Marketing Analyst",
                "description": "Sees every lead and the dashboard; can't change anything.",
                "permissions": {"leads.view": "all", "dashboard.view": "all"},
            },
        ),
        201,
    )
    analyst_key = next(r["key"] for r in roles["roles"] if r["name"] == "Marketing Analyst")
    member: dict[str, dict[str, Any]] = {}
    for person, mail, role, _ in TEAM:
        ok(owner.post(f"{API}/team/invitations", json={"email": mail, "role_key": role}), 201)
        client = base.browser(app)
        clients.append(client)
        joined = ok(
            client.post(
                f"{API}/invitations/{base.invite_token()}/accept",
                json={"full_name": person, "password": secret},
            )
        )
        member[person.split()[0]] = {"client": client, "id": joined["membership_id"]}
    base.verify_emails([t[1] for t in TEAM])
    accepted(
        owner.patch(f"{API}/team/members/{member['Fahad']['id']}", json={"status": "deactivated"}),
        200,
        204,
    )
    areeba, zain = member["Areeba"], member["Zain"]
    mahnoor, saad = member["Mahnoor"], member["Saad"]
    sellers = [mahnoor["id"], saad["id"], zain["id"]]
    ok(
        owner.post(
            f"{API}/assignment-groups",
            json={"name": "Web & Mobile team", "member_ids": [mahnoor["id"], saad["id"]]},
        ),
        201,
    )
    ok(
        owner.post(
            f"{API}/team/invitations", json={"email": PENDING_INVITE, "role_key": analyst_key}
        ),
        201,
    )

    # ------------------------------------------------------------ pipelines
    print("Setting up pipelines…")
    with SessionLocal() as db, system_context(db):
        pipeline_id = db.scalar(
            select(Pipeline.id).where(Pipeline.organization_id == org_id, Pipeline.is_default)
        )
    accepted(
        owner.post(
            f"{API}/pipelines/{pipeline_id}/stages", json={"name": "Negotiation", "color": "teal"}
        ),
        200,
        201,
        204,
    )
    accepted(owner.post(f"{API}/pipelines", json={"name": "Retainers & support"}), 200, 201)
    with SessionLocal() as db, system_context(db):
        stages = {
            s.name: s.id
            for s in db.scalars(
                select(PipelineStage).where(PipelineStage.pipeline_id == pipeline_id)
            )
        }

    # ------------------------------------------------------------ automations
    print("Adding automations…")
    workflows: dict[str, str] = {}
    for template in ok(owner.get(f"{API}/workflow-templates")):
        created = ok(owner.post(f"{API}/workflows", json={"template_key": template["key"]}), 201)
        workflows[template["key"]] = created["id"]
    for key in ("returning_customer", "sentiment_escalation", "demo_always_fails"):
        if key in workflows:
            ok(owner.post(f"{API}/workflows/{workflows[key]}/activate"))
    ok(
        owner.post(
            f"{API}/leads",
            json={"first_name": "Retry", "last_name": "Demo", "email": "retry.demo@example.com"},
        ),
        201,
    )
    for minutes in (0, 1, 5, 15):
        run_jobs(org_id, rounds=1, minutes=minutes)
    if "demo_always_fails" in workflows:
        ok(owner.post(f"{API}/workflows/{workflows['demo_always_fails']}/deactivate"))

    # ------------------------------------------------------------ leads
    print("Adding 55 website inquiries and 35 leads added by hand…")
    visitor = TestClient(app, base_url="http://testserver")
    people: list[dict[str, Any]] = []
    for i in range(90):
        first, last = FIRST[i % len(FIRST)], LAST[(i * 7) % len(LAST)]
        service = SERVICES[(i * 5) % len(SERVICES)]
        person = {
            "name": f"{first} {last}",
            "first": first,
            "last": last,
            "email": f"{first.lower()}.{last.lower()}{i + 1}@example.com",
            "phone": f"+92 3{rng.choice('01234')}{rng.randint(0, 9)} "
            f"{rng.randint(1000000, 9999999)}",
            "company": COMPANIES[i % len(COMPANIES)],
            "city": rng.choice(CITIES),
            "service": service,
            "web": i < 55,
        }
        if person["web"]:
            visitor.headers["X-Forwarded-For"] = f"198.51.100.{i + 1}"
            ok(
                visitor.post(
                    f"{API}/public/forms/{form_slug}/inquiries",
                    json={
                        "submission_id": str(uuid.uuid4()),
                        "full_name": person["name"],
                        "email": person["email"],
                        "phone": person["phone"],
                        "company_name": person["company"],
                        "interest": service[0],
                        "budget": service[1],
                        "location": person["city"],
                        "timeline": rng.choice(TIMELINES),
                        "message": f"{service[3]} We are {person['company']}, {person['city']}.",
                        "consent": True,
                    },
                ),
                201,
            )
        else:
            adder = owner if i % 2 else zain["client"]
            ok(
                adder.post(
                    f"{API}/leads",
                    json={
                        "first_name": first,
                        "last_name": last,
                        "email": person["email"],
                        "phone": person["phone"],
                        "company_name": person["company"],
                        "source": rng.choice(
                            ["referral", "phone_call", "social_media", "campaign", "email"]
                        ),
                        "budget": service[1],
                        "location": person["city"],
                        "requirements": f"{service[0]}. {service[3]}",
                        "owner_membership_id": sellers[i % len(sellers)],
                    },
                ),
                201,
            )
        people.append(person)
        if i % 15 == 14:
            run_jobs(org_id, rounds=1)
    run_jobs(org_id, rounds=2)

    print("Importing a CSV file (30 rows, a few bad ones) and cancelling another…")
    rows = ["Name,Email,Mobile,Company,City,Interest,Budget,Priority"]
    for i in range(27):
        first, last = FIRST[(i + 11) % len(FIRST)], LAST[(i * 3 + 2) % len(LAST)]
        service = SERVICES[i % len(SERVICES)]
        rows.append(
            f"{first} {last},{first.lower()}.{last.lower()}.expo{i}@example.com,"
            f"+92 33{i % 10} {4000000 + i * 1371},{COMPANIES[(i * 3) % len(COMPANIES)]},"
            f"{CITIES[i % len(CITIES)].split(',')[0]},{service[0]},{service[1]},"
            f"{['high', 'medium', 'low'][i % 3]}"
        )
    rows.append(f"{people[60]['name']},{people[60]['email']},,,,,,")  # already a lead → attached
    rows.append("Broken Row,not-an-email,,,,,,")  # skipped with a reason
    rows.append(",,,,Lahore,,,")  # no name, email or phone → skipped
    upload = ok(
        owner.post(
            f"{API}/lead-imports",
            content="\n".join(rows).encode(),
            headers={"Content-Type": "text/csv", "X-Filename": "itcn-expo-visitors.csv"},
        ),
        201,
    )
    mapping = {
        "Name": "full_name",
        "Email": "email",
        "Mobile": "phone",
        "Company": "company_name",
        "City": "location",
        "Interest": "interest",
        "Budget": "budget",
        "Priority": "priority",
    }
    ok(
        owner.post(
            f"{API}/lead-imports/{upload['id']}/preview",
            json={"mapping": mapping, "options": {"owner_membership_id": saad["id"]}},
        )
    )
    accepted(owner.post(f"{API}/lead-imports/{upload['id']}/start"), 200, 202)
    small = ok(
        owner.post(
            f"{API}/lead-imports",
            content=b"Name,Email\nTest Person,test.person@example.com\n",
            headers={"Content-Type": "text/csv", "X-Filename": "old-contacts.csv"},
        ),
        201,
    )
    ok(owner.post(f"{API}/lead-imports/{small['id']}/cancel"))
    run_jobs(org_id, rounds=2)

    ids = lead_ids(org_id)
    web = [p for p in people if p["web"]]
    print("Giving leads owners, deal values, priorities and follow-ups…")
    now = datetime.now(UTC)
    for index, person in enumerate(people):
        lead_id = ids[person["email"]]
        change: dict[str, Any] = {
            "deal_value": person["service"][2] + rng.choice([0, 50_000, 150_000, 300_000]),
            "interest": person["service"][0],
        }
        if person["web"] and index % 7 != 6:  # a few website leads stay unassigned
            change["owner_membership_id"] = sellers[index % len(sellers)]
        if index % 4 == 0:
            change["priority"] = rng.choice(["high", "high", "medium", "low"])
        if index % 5 == 0:  # overdue
            change["next_follow_up_at"] = (now - timedelta(days=1 + index % 4)).isoformat()
            change["next_follow_up_note"] = "Call back about the proposal"
        elif index % 5 == 1:  # today
            change["next_follow_up_at"] = (now + timedelta(hours=1 + index % 5)).isoformat()
            change["next_follow_up_note"] = "Send the revised quote"
        elif index % 5 == 2:  # upcoming
            change["next_follow_up_at"] = (now + timedelta(days=2 + index % 9)).isoformat()
            change["next_follow_up_note"] = "Check if they reviewed the portfolio"
        ok(owner.patch(f"{API}/leads/{lead_id}", json=change))

    # A few customers fill the website form again (returning customer automation).
    for n, person in enumerate(web[:5]):
        visitor.headers["X-Forwarded-For"] = f"203.0.113.{n + 1}"
        ok(
            visitor.post(
                f"{API}/public/forms/{form_slug}/inquiries",
                json={
                    "submission_id": str(uuid.uuid4()),
                    "full_name": person["name"],
                    "email": person["email"],
                    "phone": person["phone"],
                    "interest": "Mobile app (iOS + Android)",
                    "message": "Following up: we'd also like a quote for a mobile app version.",
                    "consent": True,
                },
            ),
            201,
        )
    run_jobs(org_id, rounds=2)

    # ------------------------------------------------------------ pipeline moves
    print("Moving leads through the pipeline…")
    plan = (
        ["Qualified"] * 14
        + ["Contacted"] * 14
        + ["Proposal"] * 10
        + ["Negotiation"] * 7
        + ["Won"] * 12
        + ["Lost"] * 8
    )
    moved: dict[str, str] = {}
    for person, target in zip(people[5:], plan, strict=False):
        if target not in stages:
            continue
        lead = ok(owner.get(f"{API}/leads/{ids[person['email']]}"))
        extra = (
            {"lost_reason": LOST_REASONS[len(moved) % len(LOST_REASONS)]}
            if target == "Lost"
            else {}
        )
        ok(
            owner.patch(
                f"{API}/leads/{lead['id']}/stage",
                json={"stage_id": str(stages[target]), "version": lead["version"], **extra},
            )
        )
        moved[person["email"]] = target
    run_jobs(org_id, rounds=1)

    # ------------------------------------------------------------ notes
    print("Writing notes…")
    writers = [owner, areeba["client"], zain["client"]]
    for n, person in enumerate(people[:40]):
        ok(
            writers[n % 3].post(
                f"{API}/leads/{ids[person['email']]}/notes",
                json={"body": LEAD_NOTES[n % len(LEAD_NOTES)]},
            ),
            201,
        )

    # ------------------------------------------------------------ inbox
    print("Adding customer replies, AI drafts, approvals and summaries…")
    replied = web[:20] + [p for p in people[55:90:5]]  # website leads and some manual ones
    for n, person in enumerate(replied):
        ok(
            owner.post(
                f"{API}/dev/inbound-email",
                json={
                    "from_email": person["email"],
                    "subject": f"Re: {person['service'][0]} for {person['company']}",
                    "body": REPLIES[n % len(REPLIES)],
                },
            ),
            201,
        )
    run_jobs(org_id, rounds=3)

    def conversation(person: dict[str, Any]) -> str:
        found = conversation_of(ids[person["email"]])
        if found is None:
            raise SystemExit(f"No conversation for {person['email']}")
        return str(found)

    def ai_draft(client: TestClient, conv: str, instructions: str | None = None) -> dict:
        body = {"instructions": instructions} if instructions else {}
        accepted(client.post(f"{API}/conversations/{conv}/drafts", json=body), 200, 202)
        run_jobs(org_id, rounds=1)
        draft = ok(client.get(f"{API}/conversations/{conv}"))["active_draft"]
        if not draft or draft["status"] != "draft":
            raise SystemExit(f"The AI draft for conversation {conv} wasn't ready: {draft}")
        return draft

    def owned_by(membership: str) -> list[dict[str, Any]]:
        mine = []
        for person in web[37:]:  # not the read / closed ones below
            lead = ok(owner.get(f"{API}/leads/{ids[person['email']]}"))
            if (lead.get("owner") or {}).get("membership_id") == membership:
                mine.append(person)
        return mine

    # Approved and sent (you), then the customer answers again.
    for n, person in enumerate(web[:6]):
        conv = conversation(person)
        draft = ai_draft(owner, conv, "Thank them and suggest a 30-minute call this week.")
        ok(owner.post(f"{API}/drafts/{draft['id']}/submit"))
        ok(owner.post(f"{API}/drafts/{draft['id']}/approve", json={"comment": "Looks good"}))
        if n < 4:
            ok(
                owner.post(
                    f"{API}/dev/inbound-email",
                    json={
                        "from_email": person["email"],
                        "subject": "Re: your reply",
                        "body": FOLLOW_UPS[n],
                        "conversation_id": conv,
                    },
                ),
                201,
            )
    # Ready for review, not sent yet (you).
    for person in web[6:9]:
        ai_draft(owner, conversation(person))
    # Mahnoor's drafts: waiting for your approval, and one you sent back.
    mahnoor_leads = owned_by(mahnoor["id"])
    for n, person in enumerate(mahnoor_leads[:4]):
        conv = conversation(person)
        draft = ai_draft(mahnoor["client"], conv)
        ok(mahnoor["client"].post(f"{API}/drafts/{draft['id']}/submit"))
        if n == 3:
            ok(
                owner.post(
                    f"{API}/drafts/{draft['id']}/reject",
                    json={"comment": "Please add our maintenance price and a timeline."},
                )
            )
    # Zain writes manual replies; you approve them.
    for person in web[9:12]:
        conv = conversation(person)
        draft = ok(
            zain["client"].post(
                f"{API}/conversations/{conv}/drafts/manual",
                json={
                    "subject": f"Next steps for {person['company']}",
                    "body": f"Hi {person['first']},\n\nThanks for your message. I've attached "
                    "our phased plan; phase 1 can start within two weeks.\n\nBest regards,\n"
                    "Zain Malik",
                },
            ),
            201,
        )
        ok(zain["client"].post(f"{API}/drafts/{draft['id']}/submit"))
        ok(owner.post(f"{API}/drafts/{draft['id']}/approve", json={}))
    # Internal notes, summaries, read / closed / archived.
    for n, person in enumerate(web[12:17]):
        ok(
            owner.post(
                f"{API}/conversations/{conversation(person)}/notes",
                json={"body": CONVERSATION_NOTES[n]},
            ),
            201,
        )
    for person in web[:8]:
        accepted(owner.post(f"{API}/conversations/{conversation(person)}/summarize"), 200, 202)
    run_jobs(org_id, rounds=3)
    for person in web[20:32]:
        accepted(owner.post(f"{API}/conversations/{conversation(person)}/read"), 204)
    for person in web[32:36]:
        ok(owner.patch(f"{API}/conversations/{conversation(person)}", json={"status": "closed"}))
    ok(owner.patch(f"{API}/conversations/{conversation(web[36])}", json={"status": "archived"}))

    # ------------------------------------------------------------ meetings
    print("Scheduling meetings (past and upcoming)…")
    hosts = [my_membership, zain["id"], mahnoor["id"], saad["id"]]
    kinds = [
        ("Discovery call", "call"),
        ("Proposal walkthrough", "proposal"),
        ("Office visit", "site_visit"),
        ("MVP demo", "call"),
    ]
    upcoming: list[str] = []
    past: list[str] = []
    shift = timedelta(days=91)  # 13 weeks: past meetings are made in the future, then moved back

    def meeting(n: int, start: datetime, lead_person: dict[str, Any] | None, **extra: Any) -> str:
        title, kind = kinds[n % len(kinds)]
        body: dict[str, Any] = {
            "title": f"{title}: {lead_person['company']}" if lead_person else "Weekly sales review",
            "type": kind if lead_person else "internal",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(hours=1)).isoformat(),
            "host_membership_id": hosts[n % len(hosts)],
            "location": "Google Meet" if kind == "call" else f"{org} office, Lahore",
            "allow_outside_hours": True,
            **extra,
        }
        if lead_person:
            body["lead_id"] = str(ids[lead_person["email"]])
        return str(ok(owner.post(f"{API}/meetings", json=body), 201)["id"])

    for n in range(20):
        start = workday(1 + n).replace(hour=10 + (n % 4) * 2)
        person = people[(n * 3 + 1) % 90] if n % 6 != 5 else None
        upcoming.append(meeting(n, start, person, needs_confirmation=n % 5 == 2))
    for n, meeting_id in enumerate(upcoming[3::8]):
        ok(
            owner.post(
                f"{API}/meetings/{meeting_id}/cancel",
                json={
                    "reason": ["Client asked to move it to next month", "Duplicate booking"][n % 2]
                },
            )
        )
    for n in range(16):
        start = workday(-(2 + n * 3)).replace(hour=10 + (n % 4) * 2) + shift
        person = people[(n * 5 + 2) % 90] if n % 6 != 5 else None
        past.append(meeting(n, start, person))
    with SessionLocal() as db, system_context(db):
        moved_ids = [uuid.UUID(m) for m in past]
        db.execute(delete(MeetingReminder).where(MeetingReminder.meeting_id.in_(moved_ids)))
        db.execute(
            update(Meeting)
            .where(Meeting.id.in_(moved_ids))
            .values(
                starts_at=Meeting.starts_at - shift,
                ends_at=Meeting.ends_at - shift,
                blocked_until=Meeting.blocked_until - shift,
                status="completed",
            )
        )
        db.commit()

    # ------------------------------------------------------------ archive, history
    print("Archiving a few leads and spreading the history over 12 weeks…")
    lost = [p for p in people if moved.get(p["email"]) == "Lost"]
    for person in lost[:3]:
        ok(owner.post(f"{API}/leads/{ids[person['email']]}/archive"))
    run_jobs(org_id, rounds=2)

    with SessionLocal() as db, system_context(db):
        rows_ = db.execute(
            select(Lead, PipelineStage.kind)
            .join(PipelineStage, PipelineStage.id == Lead.stage_id)
            .where(Lead.organization_id == org_id)
        ).all()
        for lead, kind in rows_:
            created = now - timedelta(days=rng.randint(1, 83), hours=rng.randint(0, 23))
            lead.created_at = created
            lead.last_activity_at = max(created, now - timedelta(days=rng.randint(0, 10)))
            if kind != "open" or lead.stage.name in ("Contacted", "Proposal", "Negotiation"):
                lead.last_contacted_at = created + timedelta(hours=rng.randint(2, 48))
            if kind in ("won", "lost"):
                lead.closed_at = min(now, created + timedelta(days=rng.randint(5, 30)))
        db.commit()

    # The daily nudge starts working from tomorrow morning.
    if "daily_follow_up" in workflows:
        ok(owner.post(f"{API}/workflows/{workflows['daily_follow_up']}/activate"))
    run_jobs(org_id, rounds=1)

    for client in clients:  # the seed's sign-ins don't need to stay in "Active sessions"
        client.post(f"{API}/auth/logout")

    with SessionLocal() as db, system_context(db):
        total = db.scalar(
            select(func.count()).select_from(Lead).where(Lead.organization_id == org_id)
        )
    print(f"\nDone: {org} has {total} leads. Sign in at http://localhost:3000 with:")
    print(f"  {email:<28} Owner          {name}")
    for person, mail, role, active in TEAM:
        label = role.replace("_", " ").title() + ("" if active else " (deactivated)")
        print(f"  {mail:<28} {label:<14} {person}")
    print(f"  {PENDING_INVITE:<28} invited, not joined yet (Marketing Analyst)")
    print("Everyone uses the password you typed.")


if __name__ == "__main__":
    main()
