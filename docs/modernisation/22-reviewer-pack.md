# 22. Architecture pack for reviewers

Status: written 2026-12-05 for people who don't know Democracy Sausage and are asked to review its architecture for the NSW state election (27 March 2027). It summarises [doc 15](15-serverless-public-site.md) (the design), [doc 20](20-nsw-implementation-plan.md) (the NSW plan) and [doc 21](21-architecture-diagrams.md) (C4 diagrams). Where they disagree, those docs win. Facts about today's behaviour are taken from the code on the `staging` branch.

Codes like A23, B11 and D13 are work items: part A is Django changes ([doc 18](18-part-a-issues-draft.md)), part B the static site, part D the infrastructure and switchover (both in doc 20). Part C, the serverless write path, is a stretch goal for NSW and is otherwise built before the federal election.

**How to use this pack:** read §1 first (about 10 minutes). It says what the site is, what's changing, the constraints, and the decisions already taken, with the reason for each. Then read doc 21 §4 (NSW containers) and §5 (NSW production deployment) for what runs where. §2-§7 here cover lifecycles, security, personal data, freshness and delivery. The rest of doc 21 is optional.

Diagram colours follow doc 21's key:
- **green:** people;
- **blue:** Democracy Sausage's own parts;
- **red:** third-party services;
- **grey:** infrastructure;
- **pale yellow fill:** new or changed for NSW.

---

## 1. Start here

### 1.1 What Democracy Sausage is

A volunteer-run website that maps sausage sizzles and cake stalls at Australian polling places on election day. The public reports stalls; a few volunteer admins check each report before it appears on the map. Traffic is tiny most of the year and spikes very hard on polling day morning. It's run by one maintainer in their spare time, on a hobby budget.

### 1.2 What's changing for NSW, and why

Today everything, the public map included, is served by Django on one DigitalOcean VM. If that VM has a bad morning on polling day, the whole site is down when it matters most.

For NSW the public map becomes a **static site reading published files** from Amazon S3, behind Cloudflare and CloudFront. Django stays for submissions, admin and publishing. If the VM fails, the map and every read keep working at the last published version; only submissions and admin stop. The switchover is the weekend of 30-31 January 2027, before NSW submissions open.

### 1.3 Constraints

| Constraint | Detail |
|---|---|
| People | One maintainer, part-time. Code is mostly written by AI agents (Claude, GitHub Copilot) from drafted issues, reviewed by the maintainer. |
| Budget | Estimated AWS cost is well under US$1 a month, even in an election month (doc 15 §7). The new account has a US$20 monthly budget alert and a cost-anomaly alert. |
| Deadline | Switchover by 30-31 January 2027; polling day 27 March 2027 can't move. |
| Load | Near zero most of the year, with a sharp spike on polling day. Estimate for NSW, scaled from Victoria's November 2026 election by population (about 1.2x: Victoria about 7.2M, NSW about 8.8M by March 2027, ABS): about 2.6M requests and 70 GB at Cloudflare in the election month, a third of it on polling day. CloudFront sees about 0.5M requests, because Cloudflare serves the rest from cache. |
| Outages | Reads must survive a VM or database outage. Submissions may fail during one for NSW. |
| Freshness | Ideally 5-15 seconds from an admin approval to the public map; 30-60 seconds is acceptable. |
| Database | Postgres accepts connections only from allowlisted IPs. Nothing may need an open database. |
| Data residency | Australia (Sydney) preferred. |
| Old API users | The fixed `/api/0.1` read URLs keep working for third parties. |
| Agents | Build agents get synthetic data only and hold nothing that can change staging or production. Their PRs can run read-only Terraform plans and Cloudflare reads. |

### 1.4 Decisions already taken

| # | Decision | Why | Considered instead |
|---|---|---|---|
| 1 | **The public map reads versioned static files** from S3 | Survives VM outages, costs almost nothing, scales for polling day without capacity planning | Better caching in front of Django; a full serverless rebuild |
| 2 | **Cloudflare Free stays in front; CloudFront and S3 sit behind it** in a new AWS account | Cloudflare already runs DNS, caching, the rate limit and logs for free. On the Free plan it can't fetch from a private S3 bucket (the needed host override is Enterprise-only), so CloudFront with Origin Access Control sits between them | Cloudflare-only (R2, Workers); AWS-only (Route 53, WAF) |
| 3 | **Submissions stay in Django for NSW,** through a new `backend.` hostname | The serverless write path (Lambda, DynamoDB, SQS) is too much to build safely by January; it's a stretch goal, otherwise done before the federal election | Building the serverless write path now |
| 4 | **Publishing stays in Django's existing job queue:** each publish writes a new version folder, then updates `elections.json` last | No visitor ever sees half a publish; version files can be cached for a year | Publishing from Lambda; overwriting files in place |
| 5 | **Admin stays on the VM, with no AWS involvement** | Keeps the change small; admin is a handful of people | Moving admin now |
| 6 | **All new infrastructure is Terraform,** applied automatically on merge | Reviewable, repeatable, and the maintainer can't fat-finger the console on polling day | Console set-up; manual apply |
| 7 | **Old `/api/0.1` reads are kept as published copies;** query-style reads return 410 Gone | Third parties keep working without the API server | Retiring the old API |
| 8 | **Every Cloudflare request log is kept forever** in S3 (Logpush) | Replaces today's nginx logs, which the maintainer relies on | Shorter retention; no logs |
| 9 | **No new alerting for NSW:** the existing Discord channel, Cronitor checks and budget emails, plus one new Cronitor health check on `backend.` so a VM outage alerts (§4.4) | Time; other new alarms are on the post-NSW list | Building alarms now |
| 10 | **A full dress rehearsal** of polling day on staging, 20-21 February, then a code freeze | Find problems while there's time to fix them | Testing in production |

### 1.5 Out of scope for NSW

The serverless write path, moving admin off the VM, retiring the VM, moving the database, live map updates (new data appears on reload), and a public open-data feed. Doc 16 sketches the later target.

---

## 2. Stall lifecycle

How a stall report moves from a member of the public to the map. Everything here is as the code works today, except that for NSW approval triggers a publish to S3 instead of refreshing a cache, edit and opt-out links point at `backend.`, and "closed" follows the new open rule (open until the end of polling day in the state's time zone).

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
    Not a stored status: worked out
    from the election date. Edit links
    say the election has finished.
  end note
```

Things a reviewer might not expect:
- **The map shows the polling place, not the stall report.** Approving copies the report's details onto the polling place. So if an approved stall is edited, the map keeps showing the approved details until an admin approves the edit.
- **Before polling places are loaded** (about 20 February, after submissions open), reports with a location are approved as "unofficial" polling places.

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
    Switchover to the static map   :milestone, m1, 2027-01-30, 2d
    Code freeze                    :freeze, 2027-02-27, 2027-03-31
  section Election
    Election set up                        :setup, 2027-01-18, 2027-02-06
    Polling places loaded                  :milestone, m4, 2027-02-20, 1d
    Submissions open, admins triage        :open, 2027-02-06, 2027-03-27
    Dress rehearsal on staging             :milestone, m2, 2027-02-20, 2d
    Polling-day change freeze              :crit, cf, 2027-03-20, 2027-03-29
    Polling day                            :milestone, crit, m3, 2027-03-27, 1d
  section Afterwards
    Election closed, map kept as a record  :after, 2027-03-28, 2027-04-30
```

| Stage | What happens | Parts of the system that matter |
|---|---|---|
| Set up | An admin creates the election (hidden until announced) | Admin site, Django, the publisher |
| Submissions open | The election shows on the map; reports arrive and are triaged; every approval publishes. Until polling places are loaded, located reports become unofficial polling places | Everything in §2; the static map and its caches |
| Polling places loaded | About 20 February, from the NSW Electoral Commission's files, with submissions already open | The loader job, Postgres, the publisher |
| Dress rehearsal | A polling-day load test and runbook practice on staging | Staging (the Raspberry Pi and the staging AWS stack) |
| Code freeze | From 27 February: fixes only; loader and publisher fixes are exempt | The release process (§7) |
| Polling-day change freeze | Urgent fixes only, 20-29 March | Runbooks (doc 20, D14) |
| Polling day | Peak traffic. The "run out of food" and "no stall here" tip-offs open, for that day only | The static map (most load), `backend.` for submissions, admins triaging fast |
| Afterwards | Submissions and edit links close when polling day ends; the map stays up as a record | Static files only |

---

## 4. Security, network boundaries and credentials

This section shows who is trusted to talk to what, and with which credential.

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
    MG("<b>Mailgun</b><br/>[Email provider]"):::external
  end

  subgraph CFZ[Cloudflare: TLS ends here]
    CFR("<b>democracysausage.org</b><br/>[proxied hostname]<br/><br/>Adds the secret origin header"):::node
    CFB("<b>backend.democracysausage.org</b><br/>[proxied hostname]<br/><br/>Rate limit: 5 requests per 10 s<br/>per IP on public write paths"):::node
    CFA("<b>admin.democracysausage.org</b><br/>[proxied hostname]"):::node
  end

  subgraph AWSN[New AWS account: policy-controlled, no VPC]
    EDGE("<b>CloudFront + Function</b><br/><br/>403 without the secret header"):::changed
    S3S[("<b>Site and data buckets</b><br/><br/>Private; block public access;<br/>readable only by this distribution")]:::changed
    S3L[("<b>Log bucket</b><br/><br/>Private; plan role can't read it")]:::changed
  end

  subgraph DOZ[DigitalOcean VM]
    NG("<b>nginx</b><br/><br/>backend.: only stall, opt-out<br/>and health routes"):::changed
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
  MG -->|"Delivery webhooks<br/>[HTTPS, signed, no login]"| CFA
  CFR -->|"[HTTPS + secret header]"| EDGE
  EDGE -->|"[Origin Access Control]"| S3S
  CFR -.->|"[Logpush, write-only to the bucket]"| S3L
  CFB -->|"[HTTPS to the VM]"| NG
  CFA -->|"[HTTPS to the VM]"| NG
  NG -->|"[HTTP, inside the VM]"| DJ
  DJ -->|"[SQL, IP allowlist]"| PG
  W -->|"[SQL, IP allowlist]"| PG
  W -.->|"[IAM user key, this environment's data bucket only]"| S3S
  CI -.->|"[OIDC roles: plan, apply-staging, apply-production;<br/>no stored AWS keys]<br/>Terraform for the whole account"| EDGE
  CI -.->|"[Cloudflare API tokens: read-only for plans,<br/>edit only in the terraform-staging environment]"| CFR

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

Every boundary box is a place where something is checked. The red dotted box is the untrusted internet. Staging has the same shape, with a Cloudflare Tunnel to the Raspberry Pi (no open inbound ports). D6 adds Cloudflare Access (a login) in front of `staging.`, `staging-admin.` and `preview.`. `staging-backend.` stays public, because writes carry no credentials and test emails link to it, so it's protected only by the nginx route list and the rate limit.

### 4.2 Credentials

| Credential | Lets its holder | Held by | Notes |
|---|---|---|---|
| Secret origin header | Reach CloudFront at all | Cloudflare (transform rule), CloudFront Function | Generated by Terraform. Stops people bypassing Cloudflare's cache and logs. |
| Worker IAM user key | Write to one environment's data bucket | The VM's secrets file (production) and the Pi's (staging) | One per environment; created by hand so it isn't in Terraform state; rotated after NSW or on any suspected leak |
| GitHub OIDC roles | Plan or apply Terraform; deploy the site | GitHub Actions workflows, by branch or environment | No long-lived AWS keys in GitHub. The plan role is denied the log and CloudTrail buckets. |
| Cloudflare API tokens | Read the zone (plans) or edit it (applies) | GitHub secrets; the edit token only in the `terraform-staging` environment, limited to `staging` | |
| Edit link token and signature | Edit one stall | The submitter's email inbox | Sent in the "thanks" email. Doesn't expire until the election closes. |
| Admin login | Triage stalls, manage elections | Google or Microsoft accounts on an allowlist | A19 removes a possible Microsoft login takeover |
| Mailgun webhook signing key | Post delivery events | Mailgun, checked by Django | |
| Database password | Read and write everything | The VM's and Pi's secrets files | Plus the IP allowlist |
| Cloudflare Access service token | Get past Access to staging, which holds a copy of production's personal data | The Pi's secrets file (the screenshot job uses it) | New for NSW; created by hand |
| Mailgun API key | Send email as the project | The VM's and Pi's secrets files | |
| Discord webhook URL | Post to the admins' channel | The VM's and Pi's secrets files | |

### 4.3 Network controls outside AWS

| Where | Control | Status |
|---|---|---|
| DigitalOcean VM, inbound | Which ports are open and to whom (only 80 and 443? only from Cloudflare's IP ranges?) | **To confirm.** Not recorded in the repo. If the VM accepts traffic from anywhere, someone can skip Cloudflare's rate limit by hitting its IP directly. |
| DigitalOcean VM, SSH | How the maintainer gets in | **To confirm** |
| EC2 database, security group | Postgres port open only to allowlisted IPs (the VM, the Pi, and Mapa, another of the maintainer's projects that shares the database host) | Exists today. It's managed outside this repo (possibly in Mapa's AWS account, doc 16). |
| Database TLS | Encrypt connections to Postgres | Planned behind a setting in A18, once both databases are confirmed to have TLS on |
| Raspberry Pi (staging) | No inbound ports; Cloudflare Tunnel; Access on the staging hostnames except `staging-backend.` | Tunnel exists; Access added by D6 |
| Docker on the VM | Only nginx should publish ports; Django, Redis and the worker stay on the internal network | **To confirm** on the VM (the production compose file isn't in the repo) |

### 4.4 Known gaps

- **VM outage alerting is new and untested** (doc 21 §6.3; doc 20 §10 question 9). Both S3-served uptime checks keep passing when the VM is down, so a third Cronitor check on a database-touching health route on `backend.` was added (D13, A23). It's tested once on staging before submissions open.
- **Security fixes waiting for the switchover:** A4+A5 (holes in creating and resubmitting stalls), A6 (HTML injection in emails) and A19 (Microsoft login) stay on production until the switchover (30 January) unless hotfixed (doc 20 §10 question 2).
- **The VM's firewall rules** aren't written down (§4.3).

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
    PG[("<b>Postgres</b><br/><br/>Submitter emails; IP on every change;<br/>admin names and emails; venue contacts;<br/>Mailgun events")]:::container
    LOGS[("<b>Access logs in S3</b><br/><br/>Cloudflare: every request with IP, forever.<br/>CloudFront: cache misses, 30 days")]:::changed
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
| Submitter and admin IP addresses | Postgres (every change to any tracked record is stored in its history with the IP) | Indefinitely | |
| Submitter IP address | nginx logs on the VM, for `backend.` and admin | As today | |
| Visitor IP address | Cloudflare request logs in S3 | **Forever** (moved to cheaper storage after 90 days) | A decision (§1.4 #8); the privacy wording on the site is updated at the switchover to say so |
| Visitor IP address | CloudFront logs (Cloudflare's cache misses only; the visitor's IP is in the `X-Forwarded-For` field) | 30 days | |
| Errors with IP and user | Sentry | Sentry's retention | Django sends personal data to Sentry (`send_default_pii=True`). The browser SDK doesn't turn that on, but its feedback dialog lets a visitor add their name and email. |
| Session recordings | Sentry Session Replay, from the public site | Sentry's retention | **On today** (0.5% of sessions, all sessions with an error), with all text masked. Removed by B11, because the stall form holds names and emails |
| Admin identity | Postgres (users; who triaged each stall) | Indefinitely | From Google or Microsoft login |
| Venue contact emails | Postgres (the polling-place contacts register) | Indefinitely | Admin only |
| Email delivery events | Postgres (Mailgun webhook payloads, which include the recipient address) | Indefinitely | |
| Stall details | Published files, public | Forever, as a record | Name, description, opening hours, website, the food on offer. Submitter-only fields are hidden (A9). |

---

## 6. How fresh is the map?

What happens between an admin pressing Approve and a visitor seeing it, and what happens when a step fails.

The steps:
1. An admin approves and Django commits.
2. A publish job is queued after the commit (about instant).
3. The worker writes a new version folder to S3 (about 6 seconds for a federal-size election).
4. `elections.json` is rewritten last, pointing at the new folder.
5. Caches: `elections.json` is cached for 5 seconds, then refreshed in the background (usually about 5 seconds more).
6. The visitor sees it on their next load or reload. There are no live updates.

Why it's built this way:
- **A new folder for every publish,** never overwriting. A folder's files never change, so they can be cached for a year. Folders older than 24 hours are deleted, except the current one; they're kept that long because open tabs keep requesting their own version's files. A visitor gets either the old version or the new one, never half of each.
- **`elections.json` is the only short-cached file.** It's the single pointer that changes.
- **Bursts of approvals don't pile up.** There's at most one running and one waiting publish job per election, so twenty approvals on polling morning become at most two publishes, the second including all of them.
- **The target is 5-15 seconds from approval to public; 30-60 seconds is acceptable.** It's measured after NSW from the publish timestamps.

| If this fails | What visitors see | Who notices |
|---|---|---|
| A publish job errors | The previous version; the whole publish retries 3 times | The error is recorded and shown by the runbook's publish-lag command; no alarm for NSW |
| The worker is stuck | The previous version | The runbook's publish-lag command; no alarm for NSW |
| The VM or database is down | The previous version; submissions fail | Cronitor's health check on `backend.`, to Discord |
| S3 or CloudFront has errors | Files already cached at Cloudflare are served stale for up to a day (`stale-if-error`). Whether this covers connection failures as well as 5xx errors is tested on staging. | Cronitor, if it lasts |
| Cloudflare is down | Nothing; the site is unreachable | Cronitor |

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

- **Until the switchover (30 January), nothing is promoted to production** except cherry-picked urgent fixes (doc 20 §7). The switchover itself is one planned release in a window of about 4-5 hours (doc 20 §5).
- **Both environments apply Terraform automatically on merge.** The data and log buckets are protected from accidental deletion (`prevent_destroy`).
- **One Cloudflare zone serves both environments,** and it's applied on merges to `staging` (Free allows one zone and one ruleset per phase). So a staging merge can change production's DNS and rules; those PRs get the maintainer's closest review.
- **Rollback:** before the switchover's DNS flip, rollback means restarting the old images. After it, there's no going back to Django for reads; problems are fixed forward (doc 20 §5).

