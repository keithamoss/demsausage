# 21. Architecture diagrams: today to the target

Status: drawn 2026-12-05 from doc 15 (the plan through round 158), doc 20 (delivery) and doc 16 (the post-NSW sketch). The diagrams follow those docs; where they disagree, the docs win. They use Mermaid, which GitHub renders, including on mobile.

| Stage | When | Status |
|---|---|---|
| 1. Today | Now (December 2026) | As running |
| 2. Building | 7 December 2026 to the switchover | Decided |
| 3. NSW | From the switchover (16-17 January 2027) through NSW polling day (27 March 2027) | Decided |
| 4. Before the federal election | After NSW, by about August 2027 | Decided in outline (doc 15 §13); details later |
| 5. Target: the VM retired | After the federal election | A sketch, not decided (doc 16) |

Legend for every diagram:
- solid arrows: requests or data;
- dotted arrows: background jobs, alerts or deploys;
- **bold** labels in the diagrams: what changed from the previous stage.

---

## 1. Today

Everything public goes through Django on one DigitalOcean VM. Cloudflare is in front but caches almost nothing (it doesn't cache JSON or HTML by default), so nginx and memcached absorb the load. Postgres runs on a separate EC2 instance in AWS, reachable only from allowlisted IPs.

```mermaid
flowchart TB
  subgraph Users
    P[Public browser]
    A[Admin browser]
    X[Third parties<br/>link previews, scripts]
  end

  CF[Cloudflare Free<br/>DNS, proxy, rate-limit rule<br/>caches almost nothing]

  subgraph VM[DigitalOcean VM, docker]
    NG[nginx<br/>public site and admin builds<br/>memcached-served API responses]
    DJ[Django + gunicorn<br/>public API, admin API, auth]
    MC[(memcached<br/>map GeoJSON, map images)]
    RQ[RQ worker<br/>publish to memcached<br/>Selenium screenshots, loader]
    RD[(Redis)]
    RQD[rq-dashboard]
  end

  PG[(Postgres on AWS EC2<br/>IP allowlist)]

  P -->|democracysausage.org| CF
  A -->|admin.democracysausage.org| CF
  X -->|/api/0.1/...| CF
  CF --> NG
  NG -->|cache hit| MC
  NG -->|miss, writes, admin| DJ
  DJ --> PG
  DJ -.->|enqueue| RD
  RD -.-> RQ
  RQ -.->|GeoJSON, PNGs| MC
  RQ --> PG

  P -->|tiles, address search| MB[Mapbox]
  DJ -.->|email| MG[Mailgun]
  MG -.->|webhook on public host| CF
  DJ -.-> SE[Sentry]
  CR[Cronitor] -.->|checks lookup/ and map image| CF
  CR -.-> DS[Discord]
```

Staging today is the same stack on a Raspberry Pi, reached through Cloudflare Tunnel at `staging.` hostnames.

---

## 2. Building (7 December 2026 to the switchover)

Production is unchanged: nothing is promoted to `production` until the switchover (round 157), apart from cherry-picked hotfixes. All new work lands on `staging`, which gets the new stack in a new AWS account (Sydney).

```mermaid
flowchart TB
  subgraph Prod[Production: unchanged from stage 1]
    PCF[Cloudflare] --> PVM[DigitalOcean VM<br/>Django, nginx, memcached, RQ]
    PVM --> PPG[(Postgres on EC2)]
  end

  subgraph Staging[Staging: the new stack, behind Cloudflare Access]
    SB[Maintainer's browser] -->|staging.democracysausage.org| SCF[<b>Cloudflare</b><br/><b>Access, cache rule,</b><br/><b>secret header, Logpush</b>]
    SCF --> SCFR[<b>CloudFront staging</b><br/><b>+ CloudFront Function</b>]
    SCFR --> SS3[(<b>S3 staging</b><br/><b>site and data buckets</b>)]
    SB -->|<b>staging-backend.</b>| SCF2[Cloudflare] -->|Tunnel| PI[Raspberry Pi<br/>Django, RQ, Postgres<br/>production copy]
    PI -.->|<b>publish_election</b><br/><b>IAM key</b>| SS3
  end

  subgraph CI[GitHub Actions]
    TF[<b>Terraform</b><br/>plan on PR, apply on merge]
    SD[<b>Site deploy workflow</b>]
  end
  TF -.->|OIDC| SCFR
  TF -.->|token| SCF
  SD -.->|OIDC| SS3
  SCF -.->|<b>Logpush</b>| LOGS[(<b>S3 log bucket</b><br/><b>kept forever</b>)]
```

What exists by the end of this stage (doc 20 §2): the AWS account baseline, Terraform and CI, the staging stack, the publisher (parts A12-A17, A24), the site reading files (part B), and the production stack applied but not yet live (D8, applied in the switchover window).

---

## 3. NSW (from the switchover, 16-17 January 2027)

Reads come from static files on S3 and never touch Django. Writes go straight from the site to Django through `backend.democracysausage.org`. Admin still goes straight to the VM and never touches AWS. Memcached is gone (A25).

```mermaid
flowchart TB
  subgraph Users
    P[Public browser]
    X[Third parties]
    A[Admin browser]
  end

  subgraph CFZ[Cloudflare Free zone: democracysausage.org]
    CFR[democracysausage.org<br/><b>cache rule: follow origin headers</b><br/><b>transform rule: secret header</b>]
    CFB[<b>backend.democracysausage.org</b><br/>rate-limit rule]
    CFA[admin.democracysausage.org]
  end

  subgraph AWS[New AWS account, Sydney]
    CFD[<b>CloudFront</b> price class All, OAC<br/><b>Function:</b> 403 without secret header,<br/>compat query strings → files,<br/>deep links → index.html,<br/>map image routes → files, 410s<br/><b>custom 404.html</b>]
    S3S[(<b>S3 site bucket</b><br/>app build)]
    S3D[(<b>S3 data bucket</b><br/>/data versions, compat copies,<br/>map images)]
    S3L[(<b>S3 log bucket</b><br/>Logpush, forever)]
  end

  subgraph VM[DigitalOcean VM]
    NG[nginx<br/>admin, plus <b>backend. block:</b><br/><b>stall and opt-out routes only</b>]
    DJ[Django<br/>admin API, stall writes]
    RD[(Redis)]
    RQ[RQ worker<br/><b>publish_election → S3</b><br/><b>second queue: screenshots, loader</b>]
  end

  subgraph DBH[Database host]
    PG[(Postgres on EC2<br/>IP allowlist)]
  end

  subgraph Ext[External services]
    MB[Mapbox]
    MG[Mailgun]
    CR[Cronitor]
    DS[Discord: alerts and phone push]
  end

  P -->|reads| CFR
  X -->|/api/0.1 reads| CFR
  CFR --> CFD
  CFD --> S3S
  CFD --> S3D
  CFR -.->|<b>Logpush</b>| S3L
  P -->|<b>writes, cross-origin</b>| CFB --> NG
  A --> CFA --> NG
  NG --> DJ --> PG
  DJ -.->|enqueue after commit| RD -.-> RQ
  RQ -.->|<b>IAM key: files, PNGs</b>| S3D
  P -->|tiles, address search| MB
  DJ -.-> MG
  MG -.->|webhook, <b>admin host</b>| CFA
  CR -.->|<b>elections.json</b> and map image| CFR
  CR -.-> DS
```

If Django or Postgres is down in this stage, the map and every read keep working, at the last published version. Submissions, edits and admin fail until it's back (doc 15 §1).

---

## 4. Before the federal election (by about August 2027)

Part C, the serverless write path, lands, if it didn't for NSW. Public submissions survive a VM outage: they queue durably and Django ingests them when it's back. The election-period database moves to a managed service; between elections it lives on the maintainer's Raspberry Pi (doc 15 §13). The provider (RDS or DigitalOcean) is still open (doc 15 §10).

```mermaid
flowchart TB
  P[Public browser]
  A[Admin browser]

  subgraph CFZ[Cloudflare]
    CFR[democracysausage.org<br/>reads, as stage 3]
    CFW[<b>write API hostname</b><br/><b>Turnstile</b>, rate limit]
    CFA[admin.democracysausage.org]
  end

  subgraph AWS[AWS, Sydney]
    CFD[CloudFront + Function] --> S3D[(S3 site and data)]
    APIG[<b>API Gateway</b>]
    FN[<b>Python Lambdas</b><br/><b>submit, token read, edit,</b><br/><b>opt-out, notifier</b>]
    DDB[(<b>DynamoDB</b><br/><b>stalls by ULID</b>)]
    SQS[(<b>SQS + dead-letter queue</b>)]
  end

  subgraph VM[DigitalOcean VM]
    DJ[Django<br/>admin, <b>ingest from SQS</b>]
    RQ[RQ worker<br/>publish, screenshots, loader]
  end

  DB[(<b>Managed Postgres in elections</b><br/><b>RDS or DigitalOcean</b><br/><b>Pi between elections</b>)]

  P -->|reads| CFR --> CFD
  P -->|<b>writes</b>| CFW --> APIG --> FN
  FN --> DDB
  FN --> SQS
  FN -.->|<b>confirmation email</b>| MG[Mailgun, then SES]
  SQS -.->|<b>VM pulls</b>| DJ
  A --> CFA --> DJ
  DJ --> DB
  RQ -.->|publish| S3D
```

Django's public stall endpoints and the `backend.` hostname are removed when the site's `VITE_API_BASE_URL` moves to the write API (doc 15 §6.0a).

---

## 5. Target: the VM retired (after the federal election; a sketch, not decided)

Doc 16's sketch, following Mapa's pattern: every piece that needs a server today moves to managed services, then the VM is switched off. The phase order is in doc 16 §6.

```mermaid
flowchart TB
  P[Public browser]
  A[Admin browser]

  CF[Cloudflare]

  subgraph AWS[AWS, Sydney]
    CFP[CloudFront: public site] --> S3P[(S3 site and data)]
    CFA[<b>CloudFront: admin SPA</b>] --> S3A[(<b>S3 admin build</b>)]
    APIW[API Gateway: public writes] --> FNW[Write Lambdas] --> DDB[(DynamoDB)]
    FNW --> SQS[(SQS)]
    ADM[<b>Django admin in Lambda</b><br/><b>dual-stack VPC, no NAT,</b><br/><b>IPv6 to Postgres</b>]
    ING[<b>Ingest Lambda</b>]
    PUB[<b>Publish: SQS on commit</b><br/><b>+ EventBridge sweep</b>]
    LOAD[<b>Loader: Lambda or Fargate</b>]
    IMG[<b>Pillow map images</b><br/><b>no Selenium</b>]
  end

  DB[(Postgres<br/>managed in elections, Pi between)]

  P --> CF --> CFP
  P -->|writes| CF --> APIW
  A --> CF --> CFA
  A -->|admin API| CF --> ADM
  SQS -.-> ING --> DB
  ADM --> DB
  ADM -.-> PUB -.-> S3P
  PUB -.-> IMG -.-> S3P
  ADM -.-> LOAD --> DB
```

What goes away by this stage: the DigitalOcean VM, nginx, Redis, RQ and rq-dashboard, Selenium and Firefox, and cron (doc 16 §6). Open questions, such as egress from a VPC with no NAT, sessions and Postgres hosting, are in doc 16 §3-§7.

---

## What changes between stages

| | 1. Today | 2. Building | 3. NSW | 4. Pre-federal | 5. Target |
|---|---|---|---|---|---|
| Public reads | Django, memcached | Django (production) | **S3 via CloudFront** | S3 | S3 |
| Public writes | Django | Django | **Django via `backend.`** | **Lambdas, DynamoDB, SQS** | Lambdas |
| Admin | VM | VM | VM | VM | **Lambda + S3** |
| Publishing | RQ → memcached | RQ → memcached (production) | **RQ → S3** | RQ → S3 | **SQS + EventBridge** |
| Map images | Selenium → memcached | as today (production) | **Selenium → S3** | Selenium or Pillow | **Pillow** |
| Database | EC2 | EC2 | EC2 | **Managed in elections, Pi between** | same |
| Access logs | nginx on the VM | nginx | **Cloudflare Logpush → S3** | Logpush | Logpush |
| Infrastructure | By hand | **Terraform (new pieces)** | Terraform | Terraform | **Terraform, existing pieces imported** |
| Survives a VM outage | Nothing | Nothing | **Every read** | **Reads and public writes** | No VM |
