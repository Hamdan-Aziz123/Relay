# Relay — Mukammal Guide (Roman Urdu, aasaan alfaaz mein)

> Yeh guide do hisson mein hai:
> **Hissa 1 – Crux:** 2 minute mein poori app samajhne aur kisi ko bhi samjhane ke liye.
> **Hissa 2 – Poori tafseel:** har page, har button, aur andar kya ho raha hai. Saath saath "khud kar ke dekho" steps bhi hain, taa ke aap apne haath se poori app chala saken.

---

# HISSA 1 — CRUX (sab se pehle yeh yaad kar lein)

## 1. Relay hai kya? (ek line mein)

**Relay ek online "sales ka daftar" hai, jis mein AI ek samajhdar assistant ki tarah madad karta hai.**
Jab koi customer kisi company se kuch khareedna chahta hai, Relay us customer ko pakad kar rakhta hai, AI se uski pehchaan karwata hai, sales team ko batata hai ke aage kya karna hai, aur emails, meetings aur follow-ups sab ek jagah sambhalta hai.

## 2. Masla kya tha? (purpose)

Chhoti companies (property dealer, software house, school, clinic) ke paas roz bohat se log aate hain: website form, phone, WhatsApp, email. Phir yeh hota hai:
- customers ki details Excel, register aur WhatsApp mein bikhri rehti hain,
- koi bhool jata hai ke kis customer ko wapas call karni thi,
- pata nahi chalta ke kaun sa customer sach mein khareedne wala hai aur kaun sirf pooch raha hai,
- har customer ko alag alag email likhne mein waqt lagta hai.

**Relay yeh sab ek jagah le aata hai**, aur AI se kaam tez aur aasaan kar deta hai.

## 3. Kaun istemal karta hai? (use)

Ek company (Relay mein isay **Organization** kehte hain) ki sales team:
- **Owner** (malik): sab kuch kar sakta hai.
- **Admin**: settings aur team sambhalta hai.
- **Sales Manager**: poori team ki leads dekhta hai aur emails approve karta hai.
- **Sales Agent**: sirf apne customers ke saath kaam karta hai.

Har company ka data **bilkul alag** rehta hai. Ek company doosri company ka data kabhi nahi dekh sakti.

## 4. App kaise chalti hai? (seedha flow)

1. **Customer aata hai.** Website ka form bharta hai, ya salesman usay haath se add karta hai, ya CSV file se bohat se customers ek saath aate hain.
2. **Relay "Lead" banata hai.** Lead yani ek mumkina customer. Agar wohi banda dobara aaye to nayi lead nahi banti, purani wali mein jud jata hai.
3. **AI lead parhta hai.** Batata hai ke budget kya hai, kab tak chahiye, kya chahiye. Phir Relay ke rules (AI nahi) **score (0–100)** aur **priority** (High/Medium/Low) dete hain.
4. **Team kaam karti hai:**
   - lead ko pipeline mein aage le jati hai: New → Qualified → Contacted → Proposal → Won/Lost,
   - Inbox mein customer ke emails parhti hai,
   - AI se reply likhwati hai, **lekin bhejne se pehle insaan approve karta hai**,
   - Calendar mein meeting book karti hai.
5. **Automations** khud kaam karti hain, jaise "naya customer aaye to agent ko de do" ya "naraz customer ho to manager ko batao".
6. **Dashboard** sab ka hisaab dikhata hai: kitni leads aayin, kitni jeeti, kitna paisa bana.

## 5. Bari bari khoobiyan (major features)

| Feature | Aasaan matlab |
|---|---|
| Leads | Customers ki list: search, filter, owner, follow-up date, notes |
| Website form | Har company ka apna public form; bharne par khud lead banti hai |
| Duplicate se bachao | Wohi email/phone dobara aaye to nayi lead nahi banti |
| AI Qualification | AI customer ka message parh kar budget, timeline, zaroorat nikalta hai; rules score dete hain |
| CRM Pipeline | Kanban board: lead ko kheench kar agle stage mein daalo |
| Inbox | Customer ke emails ek jagah; AI mood (khush/naraz) aur summary batata hai |
| AI Email Draft | AI reply likhta hai, insaan check aur approve kar ke bhejta hai |
| Calendar | Meetings, takrao ki warning, reminders, .ics file |
| Automations | Bina code ke "agar yeh ho to woh karo" wale flows, diagram bana kar |
| Dashboard | Graphs aur numbers: leads, won deals, sources, next steps |
| CSV Import | Excel/CSV se bohat se customers ek saath, pehle preview ke saath |
| Team aur Roles | Kaun kya dekh sakta hai aur kya kar sakta hai |
| Notifications | Ghanti mein alerts; roz subah summary email |
| ⌘K Search | Kahin se bhi kuch bhi dhoondo |
| Dark mode | Raat ke liye kala theme |
| Security | Har company ka data alag, mazboot passwords, sessions, audit log |

## 6. Stack (kin cheezon se bani hai), aasaan alfaaz mein

| Hissa | Technology | Kaam |
|---|---|---|
| Screen (Frontend) | **Next.js, React, TypeScript, Tailwind** | Jo aap browser mein dekhte aur click karte hain |
| Dimagh (Backend) | **Python, FastAPI** | Har request check karta hai, rules lagata hai, data save karta hai |
| Yaadasht (Database) | **PostgreSQL** | Saara data hamesha ke liye rakhta hai |
| Peeche ke mazdoor | **Celery + Redis** | Lambe kaam (AI, emails, automations) peeche chala dete hain, taa ke screen na ruke |
| Alarm clock | **Celery Beat** | Waqt par kaam chalata hai: reminders, roz ki summary |
| AI | **Ollama (llama3.2:3b)** | Aap ke Mac par chalne wala muft AI model; internet par kuch nahi jata |
| Nakli dakkhana | **Mailpit** | Saari emails yahan pakri jati hain; asli customers ko kuch nahi jata |
| Dabba | **Docker** | Sab cheezein ek command se chalti hain |
| Testing | **pytest, Vitest, Playwright, axe** | Khud ba khud check karte hain ke app sahi chal rahi hai |

## 7. AI kahan kahan hai? (crux)

1. **Lead Qualification**: naye customer ke message se facts nikalna (budget, timeline, zaroorat).
2. **Sentiment**: customer ki email ka mood: khush, theek, ya naraz.
3. **Summary**: lambi email baat cheet ka khulasa.
4. **Reply Draft**: customer ko jawab likhna (bhejta insaan hai).

**Sunehri usool:** AI sirf madad karta hai, faisla nahi karta. Score Python ke rules dete hain, permissions system deta hai, aur email insaan approve karta hai.

## 8. Kisi ko 30 second mein kaise samjhayein

> "Relay ek AI wala sales system hai. Company ke paas jo bhi customer aaye, chahe website se ya phone se, Relay usay ek jagah save karta hai. AI us customer ki baat parh kar batata hai ke yeh kitna serious hai, aur team ko batata hai ke pehle kis se baat karni hai. Emails ka jawab AI likh deta hai lekin bhejne se pehle insaan check karta hai. Meetings, follow-ups aur automatic kaam bhi yahin hote hain, aur dashboard par poori report milti hai. Yeh Next.js aur Python FastAPI par bana hai, PostgreSQL database hai, aur AI muft aur local hai (Ollama), is liye koi kharcha nahi aur data bahar nahi jata."

---

# HISSA 2 — POORI TAFSEEL (har cheez, qadam ba qadam)

## Hissa 2.0 — Zaroori alfaaz (pehle yeh samajh lein)

| Lafz | Matlab |
|---|---|
| **Organization** | Ek company ka workspace (jaise "Anchorsoft"). Har company ka data alag |
| **Member** | Company ka koi banda jo Relay mein login karta hai |
| **Role** | Member ka darja (Owner, Admin, Sales Manager, Sales Agent, ya aap ka banaya hua) |
| **Lead** | Mumkina customer |
| **Inquiry** | Customer ka bheja hua form / sawal. Ek lead ki kai inquiries ho sakti hain |
| **Owner (lead ka)** | Woh salesman jis ke zimme yeh lead hai ("Assigned to") |
| **Stage** | Pipeline mein lead kahan hai: New, Qualified, Contacted, Proposal, Won, Lost |
| **Score** | 0–100 number: lead kitni achhi hai |
| **Priority** | High / Medium / Low |
| **Conversation** | Ek customer ke saath emails ka silsila (Inbox mein) |
| **Draft** | AI ya insaan ka likha hua jawab, jo abhi bheja nahi gaya |
| **Approval** | Bhejne se pehle manager ki "haan" |
| **Workflow / Automation** | "Agar yeh ho to woh karo" wala khud chalne wala flow |
| **Run** | Automation ka ek dafa chalna |
| **Follow-up** | Customer se dobara rabta karne ki tareekh |

---

## Hissa 2.1 — App chalana (Mac par)

Terminal kholein (Mac par: ⌘ + Space → "Terminal"), phir project folder mein jayein:

```
cd "/Users/dev/Public/Relay project/relay"
```
*Yeh command terminal ko project ke folder mein le jati hai. Neeche ki saari commands isi folder mein chalti hain.*

**Qadam 1: Docker Desktop app kholein** (whale wala icon) aur intezar karein jab tak woh "running" na ho jaye. Saara backend Docker ke andar chalta hai.

**Qadam 2: Backend chalayein**
```
make up
```
Yeh PostgreSQL (database), Redis, Mailpit, API, workers aur Beat start karta hai. Data mehfooz rehta hai, band karne se delete nahi hota.

**Qadam 3: Demo data daalein** (sirf ek dafa)
```
make seed-workspace NAME="Hamdan Aziz" EMAIL=hamdanaziz330@gmail.com ORG="Anchorsoft"
```
Password do dafa poochega. Is se Anchorsoft mein taqriban 125 leads, team, emails, meetings aur automations ban jati hain. Purani demo (Skyline Realty) ke liye `make seed` chalayein.

**Qadam 4: Frontend (screen) chalayein**, ek naye terminal tab mein (⌘ + T):
```
make web
```
Yeh Next.js ko http://localhost:3000 par chalata hai. Yeh terminal khula rehne dein.

**Qadam 5 (optional): Ollama app kholein.** Asli AI tab hi chalega. Is ke baghair bhi app chalti hai: AI ke kaam "queued/failed" dikhenge, aur aap "Re-analyze" se baad mein chala sakte hain.

**Kaam ke links**

| Link | Kya hai |
|---|---|
| http://localhost:3000 | Relay app |
| http://localhost:8025 | Mailpit: Relay ki bheji hui saari emails yahan dikhti hain |
| http://localhost:8000/docs | API ki documentation (developers ke liye) |

**Band karna:** `make down` (data rehta hai). **Sab kuch mita kar naye siray se:** `make reset` (saara local data delete; pehle poochta hai).

---

## Hissa 2.2 — App andar se kaise bani hai (ek restaurant ki misaal)

- **Frontend (Next.js)** = **waiter**. Aap ke saamne menu (screens) rakhta hai aur aap ka order (click) andar le jata hai.
- **Backend (FastAPI)** = **head chef**. Har order check karta hai (login hai? permission hai?), phir kaam karta hai.
- **PostgreSQL** = **godaam**. Har cheez yahan rakhi jati hai.
- **Redis + Celery workers** = **kitchen helpers**. Jo kaam lamba ho (AI se poochna, email bhejna, automation chalana) woh helpers ko de diya jata hai, taa ke waiter aap ko intezar na karaye.
  - `worker`: aam kaam (emails, automations).
  - `worker-ai`: sirf AI ke kaam, ek waqt mein ek.
- **Celery Beat** = **deewar ki ghari**. Har kuch der baad kaam yaad dilati hai: reminders, roz ki summary, phanse hue kaam dobara chalana.
- **Ollama** = **bahar se aaya expert**, jo aap ke Mac par hi baitha hai. Sirf parhta aur likhta hai, faisle nahi karta.
- **Mailpit** = **nakli post office**. Relay jo bhi email bhejta hai woh yahan ruk jati hai. Asli internet par tab tak nahi jati jab tak `ALLOW_EXTERNAL_SMTP=true` na kiya jaye.

**"Outbox" ka usool:** jab bhi kuch hota hai (nayi lead, nayi email, stage badla), backend database mein ek chhota "event" likh deta hai. Ek "dispatcher" har 5 second mein events uthata hai aur AI ya automations ko de deta hai. Is se koi kaam gum nahi hota, chahe beech mein server band ho jaye.

---

## Hissa 2.3 — Login, Signup aur account ke pages

### Signup (`/signup`)
- **Kya hai:** nayi company aur pehla account banana.
- **Fields:** poora naam, email, password, company ka naam, industry, terms.
- **Password ke usool:** kam az kam 12 haroof, aur aap ka email na ho. Screen par saath saath ✓ lagte jate hain.
- **Kya hota hai:** organization banti hai, aap **Owner** bante hain, default pipeline (6 stages), roles aur AI settings khud ban jati hain, aur verification email jati hai (Mailpit mein).
- **Khud kar ke dekho:** private window mein `/signup` kholein, nayi company banayein, phir Mailpit mein verification email dekhein.

### Verify email (`/verify-email`)
Email wala link kholne par account "verified" ho jata hai. Jab tak verify na ho, upar ek peeli patti (banner) dikhti hai jis mein **Resend** ka button hai (ghante mein zyada se zyada 3 dafa).

### Login (`/login`)
Email + password. "Sign in" button tab hi chalta hai jab dono bhare hon. Ghalat password par saaf message aata hai. Baar baar ghalat koshish par rate limit lag jata hai (hackers se bachao).

### Forgot / Reset password
`/forgot-password` par email daalein. Mailpit mein reset link aata hai, `/reset-password` par naya password.

### Invite (`/invite/<token>`)
Owner/Admin jab kisi ko team mein bulata hai to us ko link jata hai. Woh naam + password rakh kar join karta hai, aur usi role ke saath andar aata hai jo invite mein tha.

---

## Hissa 2.4 — App ka dhaancha (har page par yeh cheezein hoti hain)

### Baayein taraf: Sidebar (navy rang)
- **Organization switcher** (sab se upar): agar aap kai companies ke member hain to yahan se badlein, ya nayi organization banayein.
- **Menu:** Overview, CRM Pipeline, Leads, Inbox, Calendar, Automations, AI Agent, Settings, aur neeche System status.
  - Jo cheez aap ka role nahi dekh sakta, woh menu mein dikhti hi nahi.
- **Collapse button:** sidebar ko chhota (sirf icons) kar deta hai.
- **User card** (neeche): aap ka naam aur email, aur **Log out**.

### Upar: Header (top bar)
- **Breadcrumb:** aap kahan hain (jaise "Anchorsoft › CRM Pipeline"). Chhoti screen par yeh header se hat kar page ke upar aa jata hai.
- **Search (⌘K ya Ctrl+K):** leads, conversations aur pages dhoondo. Arrow keys se chuno, Enter se kholo.
- **New menu (+):** New lead, New meeting, New automation, Import leads.
  - **Shortcuts:** `L` = nayi lead, `M` = nayi meeting, `W` = nayi automation, `N` = menu kholo. Yeh tab nahi chalte jab aap kahin type kar rahe hon.
- **🌙/☀️ Theme:** ek click se light ↔ dark. Light mode mein chaand dikhta hai (dabao to dark), dark mode mein suraj (dabao to light).
- **🔔 Ghanti (Notifications):** naye alerts, jaise nayi lead aap ko di gayi, email approval chahiye, import mukammal hua, meeting reminder. Laal number = parhe nahi gaye.

### Banners (upar ki patti)
- "Worker offline": peeche ke mazdoor band hain, yani AI aur emails ruk jayenge.
- "Ollama down": AI band hai.
- "Verify your email".

### Phone par
Sidebar chhup jati hai. ☰ (Open menu) se drawer khulta hai, aur leads table ki jagah cards dikhte hain.

---

## Hissa 2.5 — Overview (Dashboard) `/dashboard`

**Kaam:** poori sales ka hisaab ek nazar mein.

**Kya dikhta hai:**
- **Key numbers:** Total leads, New leads, Qualified (score ≥ 60), Awaiting contact, Won, Lost, Conversion rate, Won value (PKR), aur agle 7 din ki meetings. Har number ke saath pichle period se farq (↑/↓).
- **Lead performance:** har hafte New / Qualified / Won ka graph.
- **Pipeline overview:** har stage mein kitni leads aur kitni value.
- **Lead sources:** donut chart, leads kahan se aayin (website, referral, import…).
- **Next steps:** Relay ki batayi hui agli harkatein, jaise "yeh follow-up late hai", "is lead ka koi owner nahi", "yeh draft approval ka intezar kar raha hai". Click karo to seedha us cheez par.
- **AI activity:** kitne AI kaam hue, kitne fail, kitne review mangte hain, average waqt.
- **Automations:** runs, kamyab, fail, approval ke intezar mein.
- **Recent activity:** taaza kaam.

**Buttons:**
- **Period:** 7 din / 30 din / 12 mahine.
- **Customize:** kaun se dabbe dikhen ("Saved for you only", yani sirf aap ke liye).
- **Export:** report download.

**Andar kya hota hai:** backend database se ginti kar ke numbers bhejta hai. Sales Agent ko sirf apni leads ke numbers dikhte hain.

**Khud kar ke dekho:** period badlein aur dekhein graph kaise badalta hai. "Next steps" mein kisi late follow-up par click karein.

---

## Hissa 2.6 — Public website form `/f/<company-slug>`

**Kaam:** yeh woh form hai jo customer bharta hai. Company apni website par iska link ya embed laga sakti hai. Login nahi chahiye.

**Fields:** naam, email, phone, company, interest, budget, location, timeline, message, aur consent ✓.

**Jab customer "Send" karta hai:**
1. Backend check karta hai (spam se bachao: ek IP se ek minute mein had, ek form par ghante mein had).
2. **Duplicate check:** kya yeh email ya phone pehle se kisi lead ka hai?
   - **Haan:** nayi lead nahi banti. Inquiry purani lead mein jud jati hai ("returning customer").
   - **Nahi:** nayi lead "New" stage mein banti hai.
3. Inbox mein conversation ban jati hai (customer ka message).
4. Event likha jata hai, phir AI qualification shuru, automations check, aur team ko notification.

**Khud kar ke dekho:**
1. Private window mein `/f/anchorsoft` (ya jo slug ho) kholein, form bhejein. Relay mein Leads aur 🔔 dekhein.
2. **Wohi email** se dobara bhejein. Nayi lead **nahi** banegi, purani lead ke "Inquiries" tab mein doosri inquiry dikhegi.

---

## Hissa 2.7 — Leads page `/leads`

**Kaam:** saare customers ki list.

**Upar ke tabs (views):**
- **All leads**
- **My leads**: mere zimme wali.
- **Unassigned**: jin ka koi owner nahi.
- **Needs review**: AI ko yaqeen nahi tha, insaan dekhe.
- **Archived**: band ki hui.

**Search:** naam, email, phone se.

**Filters:** stage, priority, source, owner… **Clear filters** se sab saaf.

**Table ke columns:** Name, Company, Email/phone, Stage, AI Score, Priority, Source, Assigned To, Next Step, Last Activity, Created.
- **Show columns** se chhupa ya dikha sakte hain.

**Bulk actions:** kai leads par ✓ lagao, phir ek saath owner badlo, stage badlo, ya archive karo.

**Pagination:** neeche pages, aur "Rows per page".

**Add Lead** (ya shortcut `L`), daayein se drawer khulta hai:
- Pehla/aakhri naam, email, phone, company, source, budget, location, requirements, assigned salesperson.
- "Save lead": agar wohi email/phone pehle se ho to Relay batata hai ke duplicate hai.

**AI score ke saath nishan:**
- "Queued" (line mein), "Analyzing…" (AI parh raha hai)
- "Needs review"
- "AI failed" (Re-analyze ka mauqa)

**Permissions:** Sales Agent sirf apni leads dekhta hai. Doosri company ki lead ka link kholne par "Lead not found".

---

## Hissa 2.8 — Lead ka detail page `/leads/<id>`

Kisi lead par click karein. Yeh us customer ki poori kahani hai.

**Upar:** naam, stage, score, priority, owner, aur **Quick actions**: email, meeting, stage badlo, archive.

**Tabs:**
- **Overview:**
  - **Lead summary:** contact, budget, location, requirements, deal value, follow-up.
  - **AI Qualification card:**
    - score aur us ka hisaab (har factor ke points),
    - AI ka nikala hua har fact aur us par AI ka yaqeen (confidence),
    - "Missing information": kya maloom nahi,
    - "Suggested next action". Yeh sirf mashwara hai, khud kuch nahi hota.
    - **Re-analyze** button: AI ko dobara chalao.
  - **Next follow-up:** tareekh, waqt aur note. Late ho to laal.
- **Activity:** timeline. Lead kab bani, stage kab badla, kisne kya kiya, AI ne kya kaha, emails, meetings.
- **Notes:** team ke andar ke notes. Customer ko nahi dikhte. Edit bhi kar sakte hain.
- **Inquiries:** customer ne kitni dafa form bhara.
- **Meetings:** is customer ki meetings.

**Archive / Restore:** lead ko band karo; "Archived" view se wapas lao ("Reopen this lead?").

**Khud kar ke dekho:** kisi lead ka follow-up kal ka rakhein, ek note likhein, phir Activity tab mein dekhein ke sab record ho gaya.

---

## Hissa 2.9 — CSV Import `/leads/import`

**Kaam:** Excel/CSV file se bohat se customers ek saath daalna.

**Steps:**
1. **File chuno** ("Drop a CSV file here"). Project mein misaal ki file hai: `docs/samples/sample_leads_50.csv`.
2. **Columns milao:** "Column in your file" → "Import as". Relay khud andaza laga deta hai (Name → full name, Mobile → phone).
3. **Options:** "Assign new leads to" (kis salesman ko), "Qualify with AI", "Run automations".
4. **Preview ("Check before importing"):**
   - **New leads**: nayi banengi.
   - **Added to existing leads**: pehle se hain, jud jayengi.
   - **Repeated in the file**: file mein do dafa.
   - **Will be skipped**: ghalat email, ya naam/email/phone kuch nahi. Wajah ke saath.
5. **Import** button. Progress bar, phir report ("View imported leads").

**Recent imports:** purane imports ki history (completed / cancelled).

**Andar:** file ka har row check hota hai. Duplicate ka usool wohi hai jo form ka. Koi bhi ghalat row poora import kharab nahi karti.

---

## Hissa 2.10 — CRM Pipeline `/pipeline`

**Kaam:** Kanban board. Har column ek stage hai: **New → Qualified → Contacted → Proposal → (Negotiation, agar banaya ho) → Won / Lost.**

**Kaise chalayein:**
- Lead card ko **mouse se kheench kar** doosre column mein chhodo. Keyboard se bhi ho sakta hai.
- Ya card ke menu mein **Move to**.
- **Lost** mein daalo to Relay **wajah** poochta hai (Budget, Competitor, Not responding…).
- **Won** par deal ki value dashboard ki "won value" mein jud jati hai.
- Har column ke upar ginti aur kul raqam.
- **Board / List** view, search, aur filters (owner, priority, waqt).
- Upar se **Pipelines** chuno, agar kai pipelines hain.

**Andar:** har move par backend check karta hai ke aap ko permission hai, aur lead ka "version" check karta hai. Agar kisi aur ne usi waqt badal diya ho to aap ko batata hai, taa ke data kharab na ho. Timeline entry banti hai, event jata hai, aur "Lead stage changed" wali automations chal sakti hain.

**Khud kar ke dekho:** ek lead ko Proposal, phir Won mein daalein, phir Dashboard dekhein. Ek ko Lost mein daal kar wajah chunein.

---

## Hissa 2.11 — Inbox `/inbox` (emails + AI)

**Kaam:** customers ke saath saari email baat cheet ek jagah.

### Baayein: conversations ki list
- Views: All, Unread, Mine, **Needs response**, Archived.
- Search.
- Nishan: **Needs approval** (peela: draft manager ke paas hai), **Needs response** (neela: customer jawab ka intezar kar raha hai), aur mood ka nishan.

### Daayein: khuli conversation
- Upar: lead ka naam, **Open lead**, mood ka badge ("Customer mood, as read by AI").
- **Summarize:** AI poori baat ka khulasa banata hai: overview, requirements, faisle, khule sawal, waade, agle steps.
- Messages: customer ke aur hamare.
- **Simulate customer reply** (sirf development): aisa banata hai jaise customer ne email ka jawab diya ho. Testing ke liye.
- **Internal note:** team ke liye note. Customer ko nahi jata.

### Reply / Draft ka poora safar (sab se aham hissa)
1. **Generate reply:** AI jawab likhta hai. "Instructions for the AI (optional)" mein hidayat de sakte hain, jaise "Thank them and suggest a call".
2. Draft dikhta hai. Aap khud **edit** kar sakte hain, ya AI se:
   - **Make shorter**, **More professional**, **Improve tone**, **Regenerate**.
3. Agar AI ko koi baat maloom nahi thi (jaise qeemat), to woh "Add before sending" mein likh deta hai. **AI qeemat ya waade khud nahi gharta.**
4. **Submit for approval:** draft "Needs approval" ban jata hai. Manager ko notification jata hai.
5. Manager / Owner:
   - **Approve & send**: email bhej di jati hai (Mailpit mein).
   - **Send back for changes**: comment ke saath wapas.
6. Agar settings mein approval band ho, ya agent ko khud approve ki ijazat ho, to seedha bhej sakte hain.
7. Aap khud bhi likh sakte hain: Subject + Message, phir wohi approval ka raasta.

**Khud kar ke dekho:**
1. Koi conversation kholo → **Generate reply** → thoda edit → **Submit for approval**.
2. Owner ki hasiyat se **Approve & send**.
3. http://localhost:8025 (Mailpit) mein email dekho.
4. **Simulate customer reply** mein naraz sa message likho ("I am not happy, nobody called me"). Thori der baad mood "negative" ho jayega, aur agar "Unhappy customer escalation" automation chal rahi ho to manager ko alert aur priority High.

---

## Hissa 2.12 — Calendar `/calendar`

**Kaam:** meetings: calls, proposal meetings, site/office visits, andar ki (internal) meetings.

**Views:** Month, Week, Day, Agenda. Upar filters: "Everyone" ya koi ek salesperson, "All types".

**Side panels:** Today, **Pending confirmation** (customer ne abhi pakka nahi kiya), Recently rescheduled.

**Schedule** (ya `M`):
- Lead chuno (ya internal meeting), type, salesperson, din aur waqt, lambai, jagah.
- Relay **khaali slots** dikhata hai, aur working hours se bahar ho to batata hai.
- **Takrao (conflict):** agar us salesperson ki pehle se meeting ho to warning. Do meetings ke beech "buffer" (maslan 15 minute) ka khayal rakhta hai.
- "Needs confirmation": customer ko confirm karne ka kehna.

**Meeting kholo:** reschedule, cancel (wajah ke saath), completed. **.ics** download karo, jo Google/Apple calendar mein khul jati hai. History mein sab tabdeeliyan.

**Calendar settings:**
- Working days aur hours, default lambai, buffer.
- **Reminders:** host ko app mein X minute pehle, customer ko email X ghante pehle (Mailpit mein).

**Andar:** database khud double booking rokta hai (ek hi salesperson ki do meetings ek waqt par mumkin hi nahi). Beat reminders waqt par bhejta hai.

---

## Hissa 2.13 — Automations `/automations`

**Kaam:** "agar yeh ho to woh karo", bina code likhe, diagram bana kar.

### List page
- Har workflow: naam, Active ya nahi, last run, success rate.
- Upar numbers: active workflows, runs today, success rate (7 din), waiting for approval.
- **New workflow:** "Choose a template" ya "Start from scratch".
- Templates, maslan:
  - **Returning customer**: purana customer dobara aaye to owner ko batao.
  - **Unhappy customer escalation**: naraz email aaye to priority High aur manager ko alert.
  - **Daily follow-up**: roz subah late follow-ups ki yaad.
  - **Qualify and draft**: nayi lead par AI qualify kare aur jawab ka draft banaye, phir insaan approve kare.
  - **Demo: always fails**: retry seekhne ke liye.
- **Assignment groups:** salesmen ka group (maslan "Web & Mobile team"). Nayi leads bari bari (round-robin) baanti jati hain.

### Builder (workflow kholo)
- **Canvas:** dabbe (steps) aur un ke beech teer (arrows). Baayein **Step library** se step kheencho.
- Step ki qismein (rang se pehchano):
  - **Trigger** (neela): kab shuru ho. New lead created, inquiry received, customer email received, meeting scheduled, stage changed, priority changed, ya schedule (har ghante / roz).
  - **Condition** (peela): If/else. Jaise "score ≥ 60". Raaste: **Yes / No / Missing**.
  - **AI** (jamni): qualify lead, sentiment, summary, reply draft.
  - **Action** (hara): assign lead, notify team, add note, move stage, set priority, **Send approved email**.
  - **Flow**: **Human approval** (insaan ki haan ka intezar), **Wait** (kuch der ruko).
- Step par click karo to daayein **Settings**. Text mein `{{lead.name}}` jaise placeholders.
- **Validation:** Relay ghaltiyan batata hai: trigger nahi, loop ban gaya, step juda nahi. **Sab se aham usool:** "Send approved email" se pehle har raaste par "Write reply draft" aur "Human approval" hona **lazmi** hai. Yani automation bhi insaan ke baghair email nahi bhej sakti.
- Edits khud **draft** mein save hote hain ("Edits are saved as a draft automatically").
- **Activate:** sirf tab jab 0 errors hon. Har activate par naya **version** (v1, v2…). Chalta hua run purane version par hi poora hota hai.
- **Test run:** kisi lead par azmao.
- **Deactivate**, **Duplicate**, **Versions**.

### Runs (`/automations/runs`)
- Har run: lead, status (Queued, Running, Waiting, Waiting for approval, Success, Failed), shuru ka waqt.
- Run kholo to **Timeline**: har step, us ka Input/Output, attempts, aur "What went wrong".
- **Retry** (fail hua to dobara), **Cancel**.
- Fail step 3 dafa koshish karta hai (30 sec, 2 min…), phir Failed.

**Andar:** event → dispatcher → matching active workflows → run banta hai. Har step Celery worker mein chalta hai. Ek event par ek workflow ek lead ke liye sirf ek dafa chalta hai, taa ke double kaam na ho.

**Khud kar ke dekho:** "All runs" mein failed run kholo, dekho kya ghalat hua, **Retry** karo.

---

## Hissa 2.14 — AI Agent `/ai-agent` (sirf Owner/Admin)

**Kaam:** AI ki settings aur AI ke kaam ki report.

- **General:** AI agent ka naam, business ka naam, description, industry, services. AI yeh sab jawab likhte waqt istemal karta hai.
- **Communication Style:** tone (friendly / professional), lambai (Short / Medium / Detailed), zubaan (English / Urdu), email signature.
- **Lead Qualification:**
  - nayi leads par khud AI chalaye ya nahi ("When off, use Re-analyze…"),
  - confidence threshold ("Below this, results go to manual review"),
  - required fields.
- **Lead Scoring:** har factor ka weight (kul 100):
  - purchase intent 30
  - budget 25
  - timeline 20
  - contact completeness 15
  - requirement clarity 10

  Is ke ilawa **Priority & budget range** set hoti hai: High kitne score se, Medium kitne se, aur budget ki range (PKR).
- **Approval Settings:**
  - "Require approval before sending emails" (default ON)
  - "Allow Sales Agents to approve their own drafts"
- **Sentiment:** "Read the mood of customer messages" ON/OFF.
- **AI Model Settings:** connection (Ollama chal raha hai?), model ka naam, timeout. **Try it:** ek misaal par AI azmao.
- **AI Activity:** har AI kaam ki list: operation (qualification / sentiment / summary / draft), status (Queued, Running, Succeeded, Needs review, Failed), waqt.

---

## Hissa 2.15 — Settings `/settings`

- **Profile:**
  - naam, photo, password.
  - **Notifications:** kaunse alerts chahiye.
  - **Daily summary email:** roz subah Mailpit mein khulasa.
- **Organization:**
  - naam, logo (PNG/JPEG/WebP, 512 KB tak), phone, description, time zone, currency (PKR, USD…).
  - **Danger zone:** organization delete (sirf Owner, pakki tasdeeq ke saath).
- **Team:**
  - members ki list, role badlo, deactivate.
  - **Invite team member:** email, role, message. Link Mailpit mein jata hai.
  - Pending invitations.
- **Roles & Permissions:** built-in roles (Owner, Admin, Sales Manager, Sales Agent) aur **custom roles**.
  - Har permission ke liye darja: **All** (sab ka), **Assigned** (sirf apni leads), ya band.
  - Maslan "Marketing Analyst" sirf leads aur dashboard dekh sake.
- **Pipelines:** stage ka naam badlo, naya stage (rang ke saath), upar neeche karo, nayi pipeline, default pipeline.
- **Integrations:** email (Mailpit / SMTP ki halat) aur AI (Ollama) ki halat.
- **Security:**
  - **Signed-in sessions**: kahan kahan login hai, "This browser", door se logout.
  - Owner/Admin ke liye poori company ke sessions.
  - **Audit log**: kisne kab kya badla.

---

## Hissa 2.16 — System status `/system-status`

Har service ki sehat: API, database, Redis, worker, AI worker, Beat, Mailpit, Ollama. Har ek ka status likh kar bhi batata hai, sirf rang se nahi. Koi cheez band ho to yahan pata chalta hai.

---

## Hissa 2.17 — Dark mode

Header mein 🌙/☀️ ka ek button hai: ek click se light ↔ dark. Shuru mein theme computer ki setting ke mutabiq hoti hai. Pasand isi browser mein yaad rehti hai. Page khulte hi sahi theme lagti hai (safed chamak nahi aati). Saare rang "tokens" se aate hain, is liye har page badalta hai. Contrast WCAG AA ke mutabiq hai.

---

## Hissa 2.18 — AI: kahan, kaise, aur kyun mehfooz

| AI kaam | Kab chalta hai | AI kya deta hai | Faisla kaun karta hai |
|---|---|---|---|
| **Qualification** | Nayi lead par (ya Re-analyze) | Budget, timeline, location, zaroorat, intent, har cheez ka confidence | **Python rules** score aur priority dete hain |
| **Sentiment** | Har customer email par (agar ON) | positive / neutral / negative + wajah | Automation decide karti hai kya karna hai |
| **Summary** | "Summarize" button | overview, requirements, faisle, sawal, agle steps | Sirf parhne ke liye |
| **Reply draft** | "Generate reply" / automation | subject, body, aur kya maloom nahi | **Insaan** approve kar ke bhejta hai |

**Kaise chalta hai (qualification ki misaal):**
1. Lead bani → event → `ai_tasks` mein kaam "Queued".
2. `worker-ai` kaam uthata hai → "Analyzing…".
3. Prompt banta hai: customer ka message `<customer_message>` ke andar band, taa ke AI usay hukam na samjhe (**prompt injection se bachao**).
4. Ollama (`llama3.2:3b`, aap ke Mac par) JSON mein jawab deta hai.
5. **Pydantic** jawab check karta hai. Ghalat shakal ho to ek dafa sahi karne ko kehta hai, phir bhi ghalat to "Needs review".
6. AI ka yaqeen threshold (0.70) se kam ho to "Needs review", aur insaan dekhta hai.
7. **Python** score nikalta hai (weights × factors). Maslan: "2-bed apartment, Lahore, 2 crore, 3 months" + email + phone = 92, High.
8. Lead update, timeline entry, event, notification.

**Agar Ollama band ho:** 3 dafa koshish (15 sec, 30 sec), phir "AI failed" aur **Re-analyze** ka button. App nahi rukti.

**Muft aur local:** koi paid AI nahi, data internet par nahi jata. `:cloud` wale Ollama models kabhi mat chunein, woh paid hain.

**Rules provider:** demo/seed ke liye ek nakli "rules wala AI" bhi hai (keyword dekh kar). Yeh asli AI nahi, sirf demo ke liye hai.

---

## Hissa 2.19 — Security aur data ki hifazat (interview mein zaroor batayein)

- **Har company ka data alag (multi-tenant):** PostgreSQL **Row-Level Security**. Database khud har query mein sirf aap ki company ki rows deta hai. Agar code mein ghalti bhi ho jaye, phir bhi doosri company ka data nahi milta.
- **Roles aur permissions:** har API par check ("All / Assigned").
- **Login:** cookies (HttpOnly), CSRF token, rate limits, mazboot password, email verification, sessions ki list.
- **Headers:** browser ko hidayat ke page ko iframe mein na chalaye, waghera.
- **Emails:** default sirf Mailpit. Asli bahar ki email tab tak band hai jab tak `ALLOW_EXTERNAL_SMTP=true` na ho.
- **AI kabhi khud email nahi bhejta.** Automation mein bhi approval lazmi hai.
- **Secrets:** `.env` file git mein nahi jati.
- **Audit log:** aham tabdeeliyon ka record.

---

## Hissa 2.20 — Tests (app sahi chal rahi hai, kaise pata?)

| Command | Kya check karta hai |
|---|---|
| `make test` | Backend ke 245+ tests (pytest) + frontend unit tests (Vitest) |
| `make e2e` | Playwright asli browser mein app chalata hai (signup, leads, access, search, import, mobile) + axe accessibility, light aur dark dono mein |
| `make perf` | 5,000 leads ke saath speed (har page 300 ms se kam hona chahiye) |
| `make test-ollama` | Asli AI ke saath test (Ollama app khuli honi chahiye) |
| `make lint`, `make typecheck`, `make security` | Code ka saleeqa, types, security scan |

---

## Hissa 2.21 — Poori app apne haath se: ek mukammal tour (Anchorsoft data ke saath)

> Pehle Hissa 2.1 ke steps se app chalayein aur `make seed-workspace` se data daalein.

1. **Login:** http://localhost:3000 par `hamdanaziz330@gmail.com` aur aap ka password.
2. **Overview:** numbers aur graph dekhein. Period "12 months" karein. "Next steps" mein kisi item par click karein.
3. **Theme:** 🌙 dabayein, saare pages dark ho jayenge. Ab ☀️ dikhega; dabayein to wapas light.
4. **⌘K:** kisi customer ka naam likhein → Enter → us ka page khul jayega.
5. **Lead page:**
   - AI Qualification card mein score ka hisaab dekhein.
   - Notes mein ek note likhein.
   - Follow-up kal ka rakhein.
   - Activity tab dekhein.
6. **Leads list:** "Needs review" aur "Unassigned" views dekhein. 3 leads par ✓ lagayein, Bulk actions se kisi agent ko dein.
7. **Naya customer:** private window mein `/f/anchorsoft` par form bharein, phir 🔔 aur Leads dekhein. Wohi email dobara bhejein, duplicate nahi banega.
8. **Pipeline:** ek lead ko Negotiation, phir Won mein kheenchein. Ek ko Lost mein (wajah chunein). Dashboard par farq dekhein.
9. **Inbox:**
   - "Needs approval" wali conversation (Mahnoor ka draft) kholein → **Approve & send** → Mailpit (8025) mein email dekhein.
   - Doosri conversation par **Generate reply** → "Make shorter" → **Submit for approval** → Approve.
   - **Summarize** dabayein.
   - **Simulate customer reply** se naraz message bhejein, aur mood badalta dekhein.
10. **Calendar:** Week view. **Schedule** se kisi lead ki meeting banayein. Usi salesperson ke usi waqt par doosri banane ki koshish karein, conflict warning aayegi. .ics download karein.
11. **Automations:**
    - "Unhappy customer escalation" kholein, diagram dekhein, har step par click kar ke settings dekhein.
    - **All runs** mein failed run kholein → **Retry**.
    - "New workflow" → template se banayein → Activate.
12. **AI Agent:** Lead Scoring ke weights dekhein. "Try it" mein ek misaal azmayein (Ollama chal raha ho to). AI Activity list dekhein.
13. **Import:** Leads → Import → `docs/samples/sample_leads_50.csv` → preview → Import → report.
14. **Roles ka farq:**
    - Log out karein aur `mahnoor@anchorsoft.pk` (Sales Agent) se login karein. Sirf us ki leads dikhengi, aur Settings mein team ka koi option nahi.
    - Phir `zain@anchorsoft.pk` (Manager) se login kar ke dekhein ke us ko sab leads dikhti hain.
15. **Team aur Security:**
    - Settings → Team: pending invite (Talha), deactivated Fahad.
    - Roles: "Marketing Analyst".
    - Security: sessions aur audit log.
16. **System status:** saari services sabz honi chahiyein. Ollama band ho to woh likha aayega.

---

## Hissa 2.22 — Aksar poochay jane wale sawal (interview ke liye)

- **Sawal: AI ghalat ho jaye to?**
  Jawab: AI sirf facts nikalta hai. Score rules dete hain. Kam yaqeen ho to "Needs review" mein insaan dekhta hai. Email insaan approve karta hai.
- **Sawal: Do companies ka data mix ho sakta hai?**
  Jawab: Nahi. PostgreSQL Row-Level Security har query par company ki shart lagata hai. Is ke tests bhi hain.
- **Sawal: Lambe kaam se app slow kyun nahi hoti?**
  Jawab: Celery workers peeche kaam karte hain. Screen foran jawab deti hai aur status (Queued, Analyzing) dikhati hai.
- **Sawal: Server beech mein band ho jaye to?**
  Jawab: Outbox events database mein hain, aur dispatcher har 5 second baad uthata hai. Phanse kaam "sweeper" dobara chalata hai. Automation steps retry hote hain.
- **Sawal: Kharcha kitna?**
  Jawab: Zero. Sab open-source aur local: Ollama, PostgreSQL, Redis, Mailpit, Docker.
- **Sawal: Sab se mushkil hissa kya tha?**
  Jawab: Workflow engine (validation, versions, retries, ek event par ek run), multi-tenant security (RLS), aur AI ko mehfooz banana (JSON schema, prompt injection se bachao, insaan ki approval).

---

## Hissa 2.23 — Masle aur un ka hal

| Masla | Hal |
|---|---|
| Page nahi khulta (3000) | `make web` chal raha hai? Terminal khula rakhein |
| "Worker offline" banner | `make up` dobara; `make logs-worker` dekhein |
| AI "Queued" mein phansa | Ollama app kholein; `make logs-ai`; lead par **Re-analyze** |
| "AI_MODEL_MISSING" | Terminal: `ollama pull llama3.2:3b` |
| Email nahi aayi | Mailpit (http://localhost:8025) dekhein. Asli inbox mein jaati hi nahi |
| Login nahi hota | Password 12+ haroof; `make seed-workspace` wala password |
| Seed dobara chalana | `make reset` (sab delete), `make up`, phir seed |
| Tests fail | `make test` ka poora output bhej kar madad lein |

---

*Yeh guide Relay ke code aur docs (`docs/ARCHITECTURE.md`, `docs/AI_INTEGRATION.md`, `docs/WORKFLOW_ENGINE.md`, `docs/SECURITY.md`, `docs/DEMO_GUIDE.md`) se likhi gayi hai. Tafseeli English docs `docs/` folder mein hain.*
