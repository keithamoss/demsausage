# 22. Architecture pack for reviewers

Status: written 2026-12-05 for people who don't know Democracy Sausage and are asked to review its architecture for the NSW state election (27 March 2027). It summarises docs 15, 20 and 21. Where they disagree, those docs win. Facts about today's behaviour are taken from the code on the `staging` branch.

**How to use this pack:**
1. Read §1 (10 minutes). It says what the site is, what's changing, the constraints, and the decisions already taken, with the reason for each.
2. Skim the diagrams in §2-§7, and doc 21 for the full C4 views.
3. Answer whichever "Questions for reviewers" fit your experience. Feedback is most useful where you think a decision is **wrong for the constraints**, not just different from how you'd do it.

Send feedback as comments on the pull request that adds this pack, or as a GitHub issue that names the section.

Diagram colours follow doc 21's key:
- **green:** people;
- **blue:** Democracy Sausage's own parts;
- **red:** third-party services;
- **orange:** other organisations;
- **grey:** infrastructure;
- **pale yellow fill:** new or changed for NSW.

---

## 1. Start here

### 1.1 What Democracy Sausage is

A volunteer-run website that maps sausage sizzles and cake stalls at Australian polling places on election day. The public reports stalls; a few volunteer admins check each report before it appears on the map. Traffic is tiny most of the year and spikes very hard on polling day morning. It's run by one maintainer in their spare time, on a hobby budget.

### 1.2 What's changing for NSW, and why

Today everything, the public map included, is served by Django on one DigitalOcean VM. If that VM has a bad morning on polling day, the whole site is down when it matters most.

For NSW the public map becomes a **static site reading published files** from Amazon S3, behind Cloudflare and CloudFront. Django stays for submissions, admin and publishing. If the VM fails, the map and every read keep working at the last published version; only submissions and admin stop. The switchover is the weekend of 16-17 January 2027, before NSW submissions open.

### 1.3 Constraints

| Constraint | Detail |
|---|---|
| People | One maintainer, part-time. Code is mostly written by AI agents (Claude, GitHub Copilot) from drafted issues, reviewed by the maintainer. |
| Budget | About US$20 a month for the new AWS account, with a cost-anomaly alert. The original goal was at most US$5 idle and US$30 in an election month. |
| Deadline | Switchover by 16-17 January 2027; polling day 27 March 2027 can't move. |
| Load | Near zero most of the year; a sharp national-scale spike on polling day. |
| Outages | Reads must survive a VM or database outage. Submissions may fail during one for NSW. |
| Freshness | Ideally 5-15 seconds from an admin approval to the public map; 30-60 seconds is acceptable. |
| Database | Postgres accepts connections only from allowlisted IPs. Nothing may need an open database. |
| Data residency | Australia (Sydney) preferred. |
| Old API users | The fixed `/api/0.1` read URLs keep working for third parties. |
| Agents | Build agents get synthetic data only and never hold staging or production credentials. |

### 1.4 Decisions already taken

| # | Decision | Why | Considered instead |
|---|---|---|---|
| 1 | **The public map reads versioned static files** from S3 | Survives VM outages, costs almost nothing, scales for polling day without capacity planning | Better caching in front of Django; a full serverless rebuild |
| 2 | **Cloudflare Free stays in front; CloudFront and S3 sit behind it** in a new AWS account ("Hybrid 1") | Cloudflare already runs DNS, caching, the rate limit and logs for free; S3 and CloudFront are reliable, cheap object storage with private-bucket access control | Cloudflare-only (R2, Workers); AWS-only (Route 53, WAF) |
| 3 | **Submissions stay in Django for NSW,** through a new `backend.` hostname | The serverless write path (Lambda, DynamoDB, SQS) is too much to build safely by January; it's a stretch goal, otherwise done before the federal election | Building the serverless write path now |
| 4 | **Publishing stays in Django's existing job queue:** each publish writes a new version folder, then updates `elections.json` last | No visitor ever sees half a publish; version files can be cached for a year | Publishing from Lambda; overwriting files in place |
| 5 | **Admin stays on the VM, with no AWS involvement** | Keeps the change small; admin is a handful of people | Moving admin now |
| 6 | **All new infrastructure is Terraform,** applied automatically on merge | Reviewable, repeatable, and the maintainer can't fat-finger the console on polling day | Console set-up; manual apply |
| 7 | **Old `/api/0.1` reads are kept as published copies;** query-style reads return 410 Gone | Third parties keep working without the API server | Retiring the old API |
| 8 | **Every Cloudflare request log is kept forever** in S3 (Logpush) | Replaces today's nginx logs, which the maintainer relies on | Shorter retention; no logs |
| 9 | **No new alerting for NSW:** the existing Discord channel, Cronitor checks and budget emails | Time; new alarms are on the post-NSW list | Building alarms now (see §4.4 for the gap this leaves) |
| 10 | **A full dress rehearsal** of polling day on staging, 20-21 February, then a code freeze | Find problems while there's time to fix them | Testing in production |

### 1.5 Out of scope for NSW

The serverless write path, moving admin off the VM, retiring the VM, moving the database, live map updates (new data appears on reload), and a public open-data feed. Doc 16 sketches the later target.

### 1.6 What we most want feedback on

- Is anything in §1.4 a mistake given the constraints in §1.3?
- Security (§4) and personal data (§5): anything exposed that shouldn't be, or a credential that's too powerful?
- Operations: what happens at 7 am on polling day when something breaks, and would the maintainer know (§4.4, §6)?
- Anything a newcomer can't follow in these diagrams. That's a bug in the docs.

---

## 2. Stall lifecycle

How a stall report moves from a member of the public to the map. Everything here is as the code works today. The only NSW change is that approval now triggers a publish to S3 instead of refreshing a cache.

Who can submit:
- **stall owners**, about their own stall;
- **tip-offs** from anyone else;
- **polling day only:** "they've run out of food" and "there's no stall here" tip-offs. These two can't be edited afterwards.

### 2.1 States

```mermaid
---
title: "Stall states"
---
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#ffffff','primaryBorderColor':'#1168bd','primaryTextColor':'#1168bd','lineColor':'#444444','noteBkgColor':'#fff4cc','noteBorderColor':'#444444','noteTextColor':'#444444','fontFamily':'Arial','fontSize':'17px'},'themeCSS':'.statediagramTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
stateDiagram-v2
  [*] --> Pending : Submitted on the public site
  Pending --> Approved : Admin approves (merged into the polling place)
  Pending --> Declined : Admin declines
  Approved --> Pending : Submitter edits via the emailed link
  Declined --> Pending : Submitter edits via the emailed link
  Approved --> Closed : Polling day ends
  Declined --> Closed : Polling day ends
  Pending --> Closed : Polling day ends
  Closed --> [*]

  note right of Pending
    Waiting for an admin.
    Discord ping and a reminder email
    tell admins the queue isn't empty.
  end note
  note right of Approved
    The polling place's food details are updated.
    The map shows them after the next publish,
    usually within seconds.
  end note
  note left of Declined
    No email is sent.
  end note
  note left of Closed
    Edit links now say the election
    has finished. The record is kept.
  end note
```

Things a reviewer might not expect:
- **The map shows the polling place, not the stall report.** Approving copies the report's details onto the polling place. So if an approved stall is edited, the map keeps showing the approved details until an admin approves the edit.
- **Approval has three kinds:**
  - merged automatically into the polling place's details;
  - merged by hand;
  - for a report with a location but no matching polling place, added as an "unofficial" polling place.
- **Two admins can't approve the same report:** a second approval is refused with "already approved by ...".

### 2.2 Who does what (NSW)

```mermaid
---
title: "Stall lifecycle: who does what (NSW 2027)"
---
%%{init: {'theme':'base','themeVariables':{'actorBkg':'#ffffff','actorBorder':'#1168bd','actorTextColor':'#1168bd','actorLineColor':'#444444','signalColor':'#444444','signalTextColor':'#444444','labelBoxBkgColor':'#ffffff','labelBoxBorderColor':'#444444','noteBkgColor':'#fff4cc','noteBorderColor':'#444444','noteTextColor':'#444444','sequenceNumberColor':'#ffffff','fontFamily':'Arial','fontSize':'17px'},'themeCSS':'text:not([class]) { font-size: 28px; font-weight: bold; fill: #222; text-anchor: middle; }'}}%%
sequenceDiagram
  autonumber
  actor S as Submitter
  participant WEB as Public site<br/>[browser]
  participant DJ as Django<br/>[on the VM]
  participant DB as Postgres
  participant MG as Mailgun
  participant DC as Discord
  actor A as Admin
  participant PUB as Publisher<br/>[RQ worker]
  participant S3 as Published files<br/>[S3]

  S->>WEB: Fills in the stall form
  WEB->>DJ: POST to backend. (cross-origin)
  DJ->>DB: Saves the stall as Pending
  DJ-)MG: "Thanks" email with a private edit link
  DJ-)DC: "New submission, N waiting"
  A->>DJ: Opens the queue in the admin site
  A->>DJ: Approves (or declines)
  DJ->>DB: Updates the polling place, stall now Approved
  DJ-)MG: "Approved" email (none on decline)
  DJ-)PUB: Publish job, after the database commit
  PUB->>DB: Reads the election
  PUB->>S3: New version folder, then elections.json last
  S->>WEB: Reloads the map
  WEB->>S3: Fetches elections.json (via Cloudflare), then the new files
  Note over S,S3: Editing later: the edit link sends the stall back to Pending, emails "edited", pings Discord, and an admin triages it again.
```

**Questions for reviewers:**
- Is it acceptable that an edited stall keeps showing the old approved details until re-approval?
- Is an emailed private link (no account) the right way to let submitters edit?
- Should a decline tell the submitter?

---

## 3. Election lifecycle

What happens over one election. It shows which parts of the system matter at each stage. Dates are for NSW 2027.

```mermaid
---
title: "NSW 2027 election lifecycle"
---
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#ffffff','primaryBorderColor':'#1168bd','primaryTextColor':'#1168bd','taskBkgColor':'#ffffff','taskBorderColor':'#1168bd','taskTextColor':'#1168bd','taskTextOutsideColor':'#1168bd','activeTaskBkgColor':'#fff4cc','activeTaskBorderColor':'#1168bd','critBkgColor':'#ffffff','critBorderColor':'#bf101d','sectionBkgColor':'#f4f8fc','altSectionBkgColor':'#ffffff','sectionBkgColor2':'#f4f8fc','gridColor':'#dddddd','todayLineColor':'#ed8609','fontFamily':'Arial','fontSize':'16px'},'themeCSS':'.titleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
gantt
  dateFormat YYYY-MM-DD
  axisFormat %d %b
  section Platform
    Switchover to the static map   :milestone, m1, 2027-01-16, 1d
    Code freeze                    :freeze, 2027-02-28, 2027-03-31
  section Election
    Election set up, polling places loaded :setup, 2027-01-18, 2027-02-06
    Submissions open, admins triage        :open, 2027-02-06, 2027-03-27
    Dress rehearsal on staging             :milestone, m2, 2027-02-20, 2d
    Polling-day change freeze              :crit, cf, 2027-03-20, 2027-03-29
    Polling day                            :milestone, crit, m3, 2027-03-27, 1d
  section Afterwards
    Election closed, map kept as a record  :after, 2027-03-28, 2027-04-30
```

| Stage | What happens | Parts of the system that matter |
|---|---|---|
| Set up | An admin creates the election (hidden until announced) and loads polling places from the NSW Electoral Commission's files with the loader | Admin site, Django, the loader job, Postgres, the publisher |
| Submissions open | The election shows on the map; reports arrive and are triaged; every approval publishes | Everything in §2; the static map and its caches |
| Dress rehearsal | A polling-day load test and runbook practice on staging | Staging (the Raspberry Pi and the staging AWS stack) |
| Change freeze | Urgent fixes only, 20-29 March | Runbooks (doc 20, D14) |
| Polling day | Peak traffic. The "run out of food" and "no stall here" tip-offs open, for that day only | The static map (most load), `backend.` for submissions, admins triaging fast |
| Afterwards | Submissions and edit links close when polling day ends; the map stays up as a record | Static files only |

**Questions for reviewers:**
- Is a code freeze from the end of February, about four weeks before polling day, the right length?
- Is anything missing from polling-day readiness?

---

## 4. Security, network boundaries and credentials

C4's container and deployment diagrams (doc 21) show *what runs where*. This section shows *who is trusted to talk to what, and with which credential*. That's where security groups, firewalls and network boundaries belong.

There are **no VPCs or security groups in the new AWS account for NSW**. CloudFront and S3 are managed services that don't run in a VPC. Access to them is controlled by policy:
- Origin Access Control, so only this CloudFront distribution can read the buckets;
- S3 "block public access";
- IAM.

A VPC only appears in the post-federal sketch, if Django moves into Lambda (doc 16). The network-level controls that do exist are on the DigitalOcean VM and the EC2 database (§4.3).

### 4.1 Trust boundaries (NSW production)

```mermaid
---
title: "Trust boundaries and credentials (NSW 2027 production)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  subgraph INET[Internet: untrusted]
    PUB(["<b>Public browsers</b><br/>[Person]"]):::person
    TP(["<b>Third parties</b><br/>[Person]"]):::person
    ADM(["<b>Admins</b><br/>[Person]"]):::person
  end

  subgraph CFZ[Cloudflare: TLS ends here]
    CFR("<b>democracysausage.org</b><br/>[proxied hostname]<br/><br/>Adds the secret origin header"):::node
    CFB("<b>backend.democracysausage.org</b><br/>[proxied hostname]<br/><br/>Rate-limit rule"):::node
    CFA("<b>admin.democracysausage.org</b><br/>[proxied hostname]"):::node
  end

  subgraph AWSN[New AWS account: policy-controlled, no VPC]
    EDGE("<b>CloudFront + Function</b><br/><br/>403 without the secret header"):::changed
    S3S[("<b>Site and data buckets</b><br/><br/>Private; block public access;<br/>readable only by this distribution")]:::changed
    S3L[("<b>Log bucket</b><br/><br/>Private; plan role can't read it")]:::changed
  end

  subgraph DOZ[DigitalOcean VM]
    NG("<b>nginx</b><br/><br/>backend.: only stall and<br/>opt-out routes"):::changed
    DJ("<b>Django</b><br/><br/>Admin needs Google or Microsoft<br/>login, allowlisted users, CSRF"):::container
    W("<b>RQ worker</b>"):::container
  end

  subgraph DBZ[Existing AWS account]
    PG[("<b>Postgres on EC2</b><br/><br/>Security group: allowlisted IPs only")]:::container
  end

  subgraph GHZ[GitHub Actions]
    CI("<b>Terraform and deploy workflows</b>"):::node
  end

  PUB -->|"Reads<br/>[HTTPS, public]"| CFR
  TP -->|"Reads /api/0.1<br/>[HTTPS, public]"| CFR
  PUB -->|"Submits stalls<br/>[HTTPS, CORS: only the site's origin]"| CFB
  ADM -->|"Admin<br/>[HTTPS, session cookie]"| CFA
  CFR -->|"[HTTPS + secret header]"| EDGE
  EDGE -->|"[Origin Access Control]"| S3S
  CFR -.->|"[Logpush, write-only to the bucket]"| S3L
  CFB -->|"[HTTPS to the VM]"| NG
  CFA -->|"[HTTPS to the VM]"| NG
  NG -->|"[HTTP, inside the VM]"| DJ
  DJ -->|"[SQL, IP allowlist]"| PG
  W -->|"[SQL, IP allowlist]"| PG
  W -.->|"[IAM user key, this environment's data bucket only]"| S3S
  CI -.->|"[OIDC roles: plan, apply-staging, apply-production;<br/>no stored AWS keys; manage every AWS resource]"| EDGE
  CI -.->|"[Cloudflare API tokens: read-only for plans,<br/>edit only in the cloudflare-apply environment]"| CFR

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  style INET fill:none,stroke:#bf101d,stroke-width:2px,stroke-dasharray:2 4,color:#bf101d
  style CFZ fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style DOZ fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style DBZ fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style GHZ fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Every boundary box is a place where something is checked. The red dotted box is the untrusted internet. Staging has the same shape, with Cloudflare Access (a login) in front of every staging hostname and a Cloudflare Tunnel to the Raspberry Pi, so the Pi has no open inbound ports.

### 4.2 Credentials

| Credential | Lets its holder | Held by | Notes |
|---|---|---|---|
| Secret origin header | Reach CloudFront at all | Cloudflare (transform rule), CloudFront Function | Generated by Terraform. Stops people bypassing Cloudflare's cache and logs. |
| Worker IAM user key | Write to one environment's data bucket | The VM's secrets file | One per environment; created by hand so it isn't in Terraform state; rotated after NSW or on any suspected leak |
| GitHub OIDC roles | Plan or apply Terraform; deploy the site | GitHub Actions workflows, by branch or environment | No long-lived AWS keys in GitHub. The plan role is denied the log and CloudTrail buckets. |
| Cloudflare API tokens | Read the zone (plans) or edit it (applies) | GitHub secrets; the edit token only in the `cloudflare-apply` environment, limited to `staging` | |
| Edit link token and signature | Edit one stall | The submitter's email inbox | Sent in the "thanks" email. Doesn't expire until the election closes. |
| Admin login | Triage stalls, manage elections | Google or Microsoft accounts on an allowlist | A19 removes a possible Microsoft login takeover |
| Mailgun webhook signing key | Post delivery events | Mailgun, checked by Django | |
| Database password | Read and write everything | The VM's and Pi's secrets files | Plus the IP allowlist |

### 4.3 Network controls outside AWS

| Where | Control | Status |
|---|---|---|
| DigitalOcean VM, inbound | Which ports are open and to whom (only 80 and 443? only from Cloudflare's IP ranges?) | **To confirm.** Not recorded in the repo. If the VM accepts traffic from anywhere, someone can skip Cloudflare's rate limit by hitting its IP directly. |
| DigitalOcean VM, SSH | How the maintainer gets in | **To confirm** |
| EC2 database, security group | Postgres port open only to allowlisted IPs (the VM, the Pi, Mapa) | Exists today. It's managed outside this repo (possibly in Mapa's account, doc 16). |
| Database TLS | Encrypt connections to Postgres | Planned behind a setting in A18, once both databases are confirmed to have TLS on |
| Raspberry Pi (staging) | No inbound ports; Cloudflare Tunnel plus Access | Exists |
| Docker on the VM | Only nginx should publish ports; Django, Redis and the worker stay on the internal network | **To confirm** on the VM (the production compose file isn't in the repo) |

### 4.4 Known gaps

- **Nothing alerts if the VM goes down during NSW** (doc 21 §6.3; open question 9 in doc 20 §10). Both uptime checks are served from S3 and keep passing.
- **Security fixes waiting for the switchover:** A4+A5 (holes in creating and resubmitting stalls), A6 (HTML injection in emails) and A19 (Microsoft login) stay on production until 16 January unless hotfixed (doc 20 §10 question 2).
- **The VM's firewall rules** aren't written down (§4.3).

**Questions for reviewers:**
- Is a shared secret header between Cloudflare and CloudFront enough, or is it worth more?
- Is a long-lived IAM user key on the VM acceptable for NSW, given it's limited to one bucket?
- Which of the "to confirm" items in §4.3 would you treat as must-fix before polling day?

---

## 5. Personal data map

What personal data the system holds, where, and for how long. The project is exempt from the Privacy Act (a small organisation), but the aim is to behave as if it weren't.

```mermaid
---
title: "Where personal data goes (NSW 2027)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  SUB(["<b>Submitter</b><br/>[Person]"]):::person
  VIS(["<b>Visitor</b><br/>[Person]"]):::person
  ADM(["<b>Admin</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    PG[("<b>Postgres</b><br/><br/>Submitter emails; IP on each stall change;<br/>admin names and emails; Mailgun events")]:::container
    LOGS[("<b>Access logs in S3</b><br/><br/>Every request with IP, kept forever")]:::changed
    PUBF[("<b>Published files</b><br/><br/>Public stall details only;<br/>no emails or IPs")]:::changed
  end

  MG("<b>Mailgun</b><br/><br/>Email addresses, message logs"):::external
  SE("<b>Sentry</b><br/><br/>Errors; Django sends IP<br/>and user details"):::external
  AN("<b>Google Analytics,<br/>Cloudflare Web Analytics</b>"):::external

  SUB -->|"Email address, stall details"| PG
  PG -.->|"Emails"| MG
  VIS -->|"IP on every request"| LOGS
  VIS -.->|"Usage"| AN
  VIS -.->|"Errors"| SE
  ADM -->|"Login name and email"| PG
  PG -.->|"Publisher copies public fields only"| PUBF

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

| Data | Where | Kept for | Notes |
|---|---|---|---|
| Submitter email | Postgres (stall and its history); Mailgun's logs; staging's copy on the Pi | Indefinitely; there's no deletion job in the code | Never published. Once A10 lands, staging only emails an allowlist, so real submitters are never emailed from staging. |
| Submitter IP address | Postgres (each change to a stall is recorded with the IP) | Indefinitely | |
| Visitor IP address | Cloudflare request logs in S3 | **Forever** (moved to cheaper storage after 90 days) | A decision (§1.4 #8); the privacy wording on the site is updated at the switchover to say so |
| Visitor IP address | CloudFront logs | 30 days | |
| Errors with IP and user | Sentry | Sentry's retention | Django sends personal data to Sentry (`send_default_pii=True`). The browser SDK doesn't turn that on, but its feedback dialog lets a visitor add their name and email. |
| Session recordings | Sentry Session Replay, from the public site | Sentry's retention | **On today** (0.5% of sessions, all sessions with an error), with all text masked. Removed by B11, because the stall form holds names and emails |
| Admin identity | Postgres (users; who triaged each stall) | Indefinitely | From Google or Microsoft login |
| Email delivery events | Postgres (Mailgun webhook payloads, which include the recipient address) | Indefinitely | |
| Stall details | Published files, public | Forever, as a record | Name, description, opening hours, website, the food on offer. Submitter-only fields are hidden (A9). |

**Questions for reviewers:**
- Is keeping visitor IPs forever proportionate? It was chosen so the maintainer can always investigate abuse.
- Should submitter emails be deleted some time after an election closes?
- Is sending IPs and user details to Sentry from Django still wanted?

---

## 6. How fresh is the map?

What happens between an admin pressing Approve and a visitor seeing it, and what happens when a step fails.

```mermaid
---
title: "From approval to the public map (NSW 2027)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  A("<b>1. Approve</b><br/><br/>Admin approves;<br/>Django commits"):::container
  B("<b>2. Queue</b><br/><br/>Publish job enqueued<br/>after the commit<br/><i>about instant</i>"):::container
  C("<b>3. Publish</b><br/><br/>Worker writes a new version<br/>folder to S3<br/><i>seconds; timed before NSW</i>"):::changed
  D("<b>4. Switch</b><br/><br/>elections.json rewritten last,<br/>pointing at the new folder"):::changed
  E("<b>5. Caches</b><br/><br/>elections.json cached 5 s,<br/>then refreshed in the background<br/><i>usually about 5 s more</i>"):::changed
  F("<b>6. Visitor</b><br/><br/>Sees it on the next load<br/>or reload; no live updates"):::container
  A --> B --> C --> D --> E --> F

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Why it's built this way:
- **A new folder for every publish,** never overwriting. A folder's files never change, so they can be cached for a year. Folders older than 24 hours are deleted, except the current one. A visitor gets either the old version or the new one, never half of each.
- **`elections.json` is the only short-cached file.** It's the single pointer that changes.
- **The target is 5-15 seconds from approval to public; 30-60 seconds is acceptable.** It's measured after NSW from the publish timestamps.

| If this fails | What visitors see | Who notices |
|---|---|---|
| A publish job errors | The previous version; the whole publish retries 3 times | The error is recorded and shown by the runbook's publish-lag command; no alarm for NSW |
| The worker is stuck | The previous version | The runbook's publish-lag command; no alarm for NSW |
| The VM or database is down | The previous version; submissions fail | Nobody is alerted (§4.4) |
| S3 or CloudFront has errors | Cloudflare keeps serving cached copies for up to a day (`stale-if-error`) | Cronitor, if it lasts |
| Cloudflare is down | Nothing; the site is unreachable | Cronitor |

**Questions for reviewers:**
- Is "new data on reload" acceptable on polling day, or should an open map refresh itself?
- Is a day of `stale-if-error` the right fallback?

---

## 7. How changes ship

```mermaid
---
title: "How a change reaches production"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  DEV("<b>Agent or maintainer</b><br/><br/>Works on a branch;<br/>synthetic data only"):::container
  PR("<b>Pull request into staging</b><br/><br/>CI tests, Terraform plan,<br/>review agent, maintainer review"):::container

  subgraph STG[After merge to staging: automatic]
    TFS("<b>Terraform apply</b><br/>staging"):::node
    SDS("<b>Site deploy</b><br/>to the staging bucket"):::node
    IMS("<b>Images built</b><br/>staging_cicd.yml, for the Pi"):::node
  end

  subgraph PRD[Production]
    REL("<b>Release PR: staging into production</b><br/><br/>None until the switchover;<br/>after it, normal promotion"):::changed
    HF("<b>Hotfix PR into production</b><br/><br/>Cherry-picked from staging;<br/>urgent fixes only"):::node
    TFP("<b>Terraform apply</b><br/>production"):::node
    SDP("<b>Site deploy</b><br/>to the production bucket"):::node
    IMP("<b>Images built</b><br/>prod_cicd.yml, to Docker Hub"):::node
    VM("<b>Maintainer pulls images</b><br/>on the VM"):::node
  end

  DEV --> PR --> STG
  STG -->|"Checked on staging"| REL
  REL --> TFP
  REL --> SDP
  REL --> IMP
  HF --> IMP
  IMP --> VM

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  style STG fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style PRD fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

- **Until the switchover (16 January), nothing is promoted to production** except cherry-picked urgent fixes (doc 20 §7). The switchover itself is one planned release in a window of about 4-5 hours (doc 20 §5).
- **Both environments apply Terraform automatically on merge.** The data and log buckets are protected from accidental deletion (`prevent_destroy`).
- **Agents never hold staging or production credentials.** Anything that touches real infrastructure happens in CI after a merge, or by the maintainer.

**Questions for reviewers:**
- Is applying production infrastructure automatically on merge too risky for a one-person project, or a good guard against manual mistakes?
- Is a single big-bang switchover release the right call, versus shipping pieces earlier?
