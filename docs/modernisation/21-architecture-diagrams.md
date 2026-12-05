# 21. Architecture diagrams (C4): today to the target

Status: redrawn 2026-12-05 in the [C4 model](https://c4model.com) style, from doc 15 (the plan through round 158), doc 20 (delivery) and doc 16 (the post-NSW sketch). The diagrams follow those docs; where they disagree, the docs win.

## How to read these diagrams

C4 describes a system at a few levels of zoom. Each diagram stays at one level and shows one scope:

| Level | Answers | Diagrams here |
|---|---|---|
| 1. System context | Who uses Democracy Sausage, and which other systems does it depend on? | §1 |
| 2. Container | What are the separately running or deployed things (apps, data stores, functions), and how do they talk? | §2 today, §4 NSW, §7 pre-federal, §8 target |
| Deployment | Where does each container run (which provider, account, VM or service) in a given environment? | §3 staging while building, §5 production for NSW |
| Dynamic | In what order do containers collaborate for one important flow? | §6 publish, submit a stall |

The level 3 (component) and level 4 (code) diagrams are left out on purpose. The C4 guidance is to draw only the levels that add value, and the code is the better source at those levels.

### Key (applies to every flowchart below)

```mermaid
flowchart LR
  P(["<b>Person</b><br/>[Person]<br/><br/>A human user"]):::person
  S["<b>Software system</b><br/>[Software System]<br/><br/>The system in scope"]:::system
  C["<b>Container</b><br/>[Container: technology]<br/><br/>What it does"]:::container
  D[("<b>Data store</b><br/>[Container: technology]<br/><br/>What it holds")]:::container
  X["<b>External system</b><br/>[Software System]<br/><br/>Owned by someone else"]:::external
  N["<b>Changed in this stage</b><br/><br/>Orange border"]:::container
  N:::changed
  subgraph B[Boundary: system or deployment node]
    I[" "]:::invisible
  end
  P -->|"Relationship: what it does<br/>[protocol]"| S
  C -.->|"Asynchronous: job, event or alert"| X

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  classDef changed stroke:#f5a623,stroke-width:4px
  classDef invisible fill:none,stroke:none
  style B fill:none,stroke:#444,stroke-dasharray:5 5
```

- Every element shows its **name**, its **[type: technology]**, and a short description.
- Every relationship is one-way and labelled with **what it does**, plus the protocol where that matters.
- Solid lines are synchronous requests; dotted lines are asynchronous (queued jobs, webhooks, alerts, deploys).
- Dashed boxes are boundaries: the system in scope on context and container diagrams, deployment nodes (provider, account, host) on deployment diagrams.
- An **orange border** marks what's new or changed since the previous stage. This isn't part of C4; it's added because these diagrams show change over time.
- Colours follow the common C4 convention (person `#08427b`, system `#1168bd`, container `#438dd5`, external `#999999`).

### Stages

| Stage | When | Status | Diagrams |
|---|---|---|---|
| Today | Now (December 2026) | As running | §1, §2 |
| Building | 7 December 2026 to the switchover | Decided | §3 |
| NSW | From the switchover (16-17 January 2027) through NSW polling day (27 March 2027) | Decided | §1, §4, §5, §6 |
| Before the federal election | After NSW, by about August 2027 | Decided in outline (doc 15 §13) | §7 |
| Target: the VM retired | After the federal election | A sketch, not decided (doc 16) | §8 |

---

## 1. System context diagram for Democracy Sausage (today and NSW)

Scope: the whole Democracy Sausage system. At this level, today and NSW look the same: the people and the outside systems don't change. Only the inside changes, which is what the container diagrams show.

```mermaid
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]<br/><br/>Finds sausage sizzles and cake stalls<br/>near a polling place; reports stalls"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]<br/><br/>Load polling places, review<br/>submissions, publish elections"]):::person
  TP(["<b>Third parties</b><br/>[Person]<br/><br/>Media, scripts and link previews<br/>that read the old public API"]):::person

  DS["<b>Democracy Sausage</b><br/>[Software System]<br/><br/>Public map and stall reporting site,<br/>plus the admin site"]:::system

  MB["<b>Mapbox</b><br/>[Software System]<br/><br/>Map tiles and address search"]:::external
  MG["<b>Mailgun</b><br/>[Software System]<br/><br/>Sends stall emails; posts<br/>delivery webhooks"]:::external
  SE["<b>Sentry</b><br/>[Software System]<br/><br/>Error reports"]:::external
  CR["<b>Cronitor</b><br/>[Software System]<br/><br/>Uptime and freshness checks"]:::external
  DC["<b>Discord</b><br/>[Software System]<br/><br/>Alerts channel, also<br/>the phone push"]:::external
  EC["<b>Electoral commissions</b><br/>[Software System]<br/><br/>Publish polling place lists"]:::external

  PUB -->|"Views the map, reports stalls<br/>[HTTPS]"| DS
  TP -->|"Reads polling places and stalls<br/>[HTTPS, JSON]"| DS
  ADM -->|"Manages elections and stalls<br/>[HTTPS]"| DS
  PUB -->|"Loads tiles, searches addresses<br/>[HTTPS]"| MB
  DS -.->|"Sends emails<br/>[HTTPS API]"| MG
  MG -.->|"Delivery webhooks<br/>[HTTPS]"| DS
  DS -.->|"Reports errors"| SE
  CR -.->|"Checks the site is up and fresh<br/>[HTTPS]"| DS
  CR -.->|"Alerts"| DC
  ADM -->|"Downloads polling place files"| EC

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef system fill:#1168bd,stroke:#0b4884,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
```

---

## 2. Container diagram for Democracy Sausage, today (December 2026)

Scope: inside Democracy Sausage as it runs now. Everything public goes through Django on one DigitalOcean VM. Cloudflare is in front but caches almost nothing (it doesn't cache JSON or HTML by default), so nginx and memcached absorb the load.

```mermaid
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP(["<b>Third parties</b><br/>[Person]"]):::person

  CF["<b>Cloudflare</b><br/>[Software System: Free plan]<br/><br/>DNS, proxy, one rate-limit rule;<br/>caches almost nothing"]:::external

  subgraph DS[Democracy Sausage]
    WEB["<b>Public site</b><br/>[Container: React, Vite SPA]<br/><br/>Map, search, stall forms"]:::container
    ADMUI["<b>Admin site</b><br/>[Container: React SPA]<br/><br/>Election and stall management"]:::container
    NG["<b>Web server</b><br/>[Container: nginx]<br/><br/>Serves both SPAs; answers some API<br/>reads straight from memcached"]:::container
    API["<b>API</b><br/>[Container: Django, gunicorn]<br/><br/>Public API, admin API, auth"]:::container
    MC[("<b>Cache</b><br/>[Container: memcached]<br/><br/>Published map GeoJSON, map images")]:::container
    Q[("<b>Job queue</b><br/>[Container: Redis]")]:::container
    W["<b>Worker</b><br/>[Container: RQ, Python]<br/><br/>Publishes to memcached; Selenium<br/>screenshots; polling place loader"]:::container
    DB[("<b>Database</b><br/>[Container: Postgres on AWS EC2]<br/><br/>Elections, polling places, stalls;<br/>IP allowlist")]:::container
  end

  MB["<b>Mapbox</b><br/>[Software System]"]:::external
  MG["<b>Mailgun</b><br/>[Software System]"]:::external

  PUB -->|"Uses<br/>[HTTPS]"| WEB
  ADM -->|"Uses<br/>[HTTPS]"| ADMUI
  WEB -->|"Reads and writes<br/>[HTTPS, JSON]"| CF
  ADMUI -->|"Calls the admin API<br/>[HTTPS, JSON]"| CF
  TP -->|"Reads /api/0.1<br/>[HTTPS, JSON]"| CF
  CF -->|"Forwards everything"| NG
  NG -->|"Reads cached responses"| MC
  NG -->|"Proxies misses, writes, admin"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Enqueues jobs"| Q
  Q -.->|"Delivers jobs"| W
  W -.->|"Writes GeoJSON and PNGs"| MC
  W -->|"Reads and writes<br/>[SQL]"| DB
  WEB -->|"Tiles, address search"| MB
  API -.->|"Sends emails"| MG

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  style DS fill:none,stroke:#1168bd,stroke-width:2px,stroke-dasharray:5 5
```

Staging today is the same stack on a Raspberry Pi, reached through Cloudflare Tunnel at `staging.` hostnames.

---

## 3. Deployment diagram for Democracy Sausage, staging while building (7 December 2026 to the switchover)

Scope: the staging environment. Production stays exactly as in §2 until the switchover: nothing is promoted to `production` until then, apart from cherry-picked hotfixes (round 157). The new stack is built and tested here first, in a new AWS account in Sydney, behind Cloudflare Access.

```mermaid
flowchart TB
  MNT(["<b>Maintainer</b><br/>[Person]"]):::person

  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    CFS["<b>staging. hostname</b><br/>[Proxy rules]<br/><br/>Access, cache rule,<br/>secret header, Logpush"]:::changed
    CFB["<b>staging-backend. hostname</b><br/>[Proxy rules]"]:::changed
    TUN["<b>Cloudflare Tunnel</b>"]:::container
  end

  subgraph AWSN[AWS: new account, ap-southeast-2]
    CFD["<b>CloudFront distribution: staging</b><br/>[CDN + CloudFront Function]"]:::changed
    subgraph S3N[Amazon S3]
      S3S[("<b>Site bucket</b><br/>[S3]<br/><br/>Public site build")]:::changed
      S3D[("<b>Data bucket</b><br/>[S3]<br/><br/>Published versions,<br/>compat copies, map images")]:::changed
      S3L[("<b>Log bucket</b><br/>[S3]<br/><br/>Logpush, kept forever")]:::changed
    end
  end

  subgraph PI[Maintainer's Raspberry Pi: docker]
    API["<b>API</b><br/>[Container: Django]"]:::container
    W["<b>Worker</b><br/>[Container: RQ]<br/><br/>Now also publishes to S3"]:::changed
    DB[("<b>Database</b><br/>[Container: Postgres]<br/><br/>Copy of production")]:::container
  end

  subgraph GH[GitHub Actions]
    TF["<b>Terraform workflow</b><br/>[CI]<br/><br/>Plan on PR, apply on merge"]:::changed
    SD["<b>Site deploy workflow</b><br/>[CI]"]:::changed
  end

  MNT -->|"Uses the site<br/>[HTTPS]"| CFS
  MNT -->|"Writes stalls<br/>[HTTPS]"| CFB
  CFS -->|"Forwards with secret header"| CFD
  CFD -->|"Reads via OAC"| S3S
  CFD -->|"Reads via OAC"| S3D
  CFS -.->|"Pushes request logs"| S3L
  CFB --> TUN -->|"Forwards"| API
  API --> DB
  W -.->|"publish_election: files, PNGs<br/>[S3 API, IAM key]"| S3D
  TF -.->|"Applies<br/>[OIDC role]"| CFD
  TF -.->|"Applies records<br/>[API token]"| CFS
  SD -.->|"Uploads build<br/>[OIDC role]"| S3S

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef changed fill:#438dd5,stroke:#f5a623,stroke-width:4px,color:#fff
  style CFN fill:none,stroke:#444,stroke-dasharray:5 5
  style AWSN fill:none,stroke:#444,stroke-dasharray:5 5
  style S3N fill:none,stroke:#888,stroke-dasharray:3 3
  style PI fill:none,stroke:#444,stroke-dasharray:5 5
  style GH fill:none,stroke:#444,stroke-dasharray:5 5
```

What exists by the end of this stage (doc 20 §2): the AWS account baseline, Terraform and CI, the staging stack, the publisher (parts A12-A17, A24), the site reading files (part B), and the production stack applied but not yet live (D8, applied in the switchover window).

---

## 4. Container diagram for Democracy Sausage, NSW 2027 (from the switchover, 16-17 January 2027)

Scope: inside Democracy Sausage during NSW. Reads come from published static files and never touch Django. Writes go straight from the site to Django through `backend.democracysausage.org`. Admin still goes straight to the VM. Memcached is gone (A25).

```mermaid
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP(["<b>Third parties</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    WEB["<b>Public site</b><br/>[Container: React, Vite SPA]<br/><br/>Reads published files;<br/>posts writes cross-origin"]:::changed
    EDGE["<b>Edge</b><br/>[Container: CloudFront + CloudFront Function]<br/><br/>Rejects requests without the secret header;<br/>maps old API URLs and app routes to files"]:::changed
    FILES[("<b>Published files</b><br/>[Container: S3]<br/><br/>Site build, versioned election data,<br/>compat copies, map images")]:::changed
    ADMUI["<b>Admin site</b><br/>[Container: React SPA]"]:::container
    NG["<b>Web server</b><br/>[Container: nginx]<br/><br/>Admin, plus a backend. block:<br/>stall and opt-out routes only"]:::changed
    API["<b>API</b><br/>[Container: Django, gunicorn]<br/><br/>Admin API, stall writes"]:::container
    Q[("<b>Job queue</b><br/>[Container: Redis]")]:::container
    W["<b>Worker</b><br/>[Container: RQ, Python]<br/><br/>publish_election writes files to S3;<br/>second queue: screenshots, loader"]:::changed
    DB[("<b>Database</b><br/>[Container: Postgres on AWS EC2]")]:::container
    LOGS[("<b>Access logs</b><br/>[Container: S3]<br/><br/>Every Cloudflare request field, forever")]:::changed
  end

  CF["<b>Cloudflare</b><br/>[Software System: Free plan]<br/><br/>Caches by origin headers; adds the<br/>secret header; rate limits backend."]:::external
  MB["<b>Mapbox</b><br/>[Software System]"]:::external
  MG["<b>Mailgun</b><br/>[Software System]"]:::external

  PUB -->|"Uses<br/>[HTTPS]"| WEB
  ADM -->|"Uses<br/>[HTTPS]"| ADMUI
  WEB -->|"Reads files<br/>[HTTPS, democracysausage.org]"| CF
  TP -->|"Reads /api/0.1<br/>[HTTPS]"| CF
  CF -->|"Forwards cache misses<br/>with the secret header"| EDGE
  EDGE -->|"Reads via OAC"| FILES
  WEB -->|"Submits and edits stalls<br/>[HTTPS, backend.democracysausage.org]"| CF
  ADMUI -->|"Calls the admin API<br/>[HTTPS, admin.democracysausage.org]"| CF
  CF -->|"Forwards backend. and admin."| NG
  NG -->|"Proxies"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Enqueues publish after commit"| Q
  Q -.->|"Delivers jobs"| W
  W -->|"Reads<br/>[SQL]"| DB
  W -.->|"Writes files and PNGs<br/>[S3 API, IAM key]"| FILES
  CF -.->|"Pushes request logs<br/>[Logpush]"| LOGS
  WEB -->|"Tiles, address search"| MB
  API -.->|"Sends emails"| MG
  MG -.->|"Webhooks, now on the admin host"| CF

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef changed fill:#438dd5,stroke:#f5a623,stroke-width:4px,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  style DS fill:none,stroke:#1168bd,stroke-width:2px,stroke-dasharray:5 5
```

If Django or Postgres is down in this stage, the map and every read keep working, at the last published version. Submissions, edits and admin fail until it's back (doc 15 §1).

---

## 5. Deployment diagram for Democracy Sausage, production for NSW 2027

Scope: the production environment from the switchover. This maps the containers in §4 onto the infrastructure they run on, across three providers. Staging (§3) has the same shape, with the Pi in place of the DigitalOcean VM and EC2.

```mermaid
flowchart TB
  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    H1["<b>democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Cache rule: follow origin headers;<br/>transform rule: secret header"]:::node
    H2["<b>backend.democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Rate-limit rule"]:::node
    H3["<b>admin.democracysausage.org</b><br/>[Proxied hostname]"]:::node
    LP["<b>Logpush job</b><br/>[HTTP requests dataset]"]:::node
  end

  subgraph AWSN[AWS: new account, ap-southeast-2, managed by Terraform]
    EDGE["<b>Edge</b><br/>[CloudFront, price class All,<br/>CloudFront Function, custom 404]"]:::container
    subgraph S3N[Amazon S3]
      SITE[("<b>Site bucket</b>")]:::container
      DATA[("<b>Data bucket</b><br/>prevent_destroy")]:::container
      LOGS[("<b>Log bucket</b><br/>Glacier IR after 90 days;<br/>prevent_destroy")]:::container
    end
  end

  subgraph DO[DigitalOcean: one VM, docker]
    NG["<b>Web server</b><br/>[nginx]"]:::container
    API["<b>API</b><br/>[Django, gunicorn]"]:::container
    Q[("<b>Job queue</b><br/>[Redis]")]:::container
    W["<b>Worker</b><br/>[RQ, Selenium]"]:::container
  end

  subgraph AWSOLD[AWS: existing account]
    DB[("<b>Database</b><br/>[Postgres on EC2,<br/>IP allowlist]")]:::container
  end

  subgraph GH[GitHub Actions]
    TF["<b>Terraform workflow</b><br/>apply-production role"]:::node
    SD["<b>Site deploy workflow</b>"]:::node
    CD["<b>Production CI/CD</b><br/>[builds VM images]"]:::node
  end

  H1 --> EDGE
  EDGE --> SITE
  EDGE --> DATA
  LP -.-> LOGS
  H2 --> NG
  H3 --> NG
  NG --> API
  API --> DB
  API -.-> Q -.-> W
  W --> DB
  W -.->|"IAM user key"| DATA
  TF -.->|"OIDC"| EDGE
  SD -.->|"OIDC"| SITE
  CD -.->|"Deploys images"| NG

  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef node fill:#fff,stroke:#444,color:#222
  style CFN fill:none,stroke:#444,stroke-dasharray:5 5
  style AWSN fill:none,stroke:#444,stroke-dasharray:5 5
  style S3N fill:none,stroke:#888,stroke-dasharray:3 3
  style DO fill:none,stroke:#444,stroke-dasharray:5 5
  style AWSOLD fill:none,stroke:#444,stroke-dasharray:5 5
  style GH fill:none,stroke:#444,stroke-dasharray:5 5
```

White boxes are infrastructure (hostnames, jobs, workflows); blue boxes are the containers from §4, placed on the node they run on. The relationships are the same as in §4, so they're left unlabelled here.

---

## 6. Dynamic diagrams for Democracy Sausage, NSW 2027

C4 allows dynamic diagrams as sequence diagrams. These show the two flows the NSW design depends on most.

### 6.1 Publishing an election after an admin edit

```mermaid
sequenceDiagram
  autonumber
  actor A as Admin
  participant API as API<br/>[Django]
  participant DB as Database<br/>[Postgres]
  participant Q as Job queue<br/>[Redis]
  participant W as Worker<br/>[RQ]
  participant S3 as Published files<br/>[S3]
  participant CF as Cloudflare
  actor P as Public site

  A->>API: Approves a stall [HTTPS]
  API->>DB: Commits the change [SQL]
  API-)Q: Enqueues publish_election after commit
  Q-)W: Delivers the job
  W->>DB: Reads the election's booths and stalls
  W->>S3: Writes a new version folder v{n}-{timestamp}
  W->>S3: Writes compat copies and map image files
  W->>S3: Writes elections.json last (points at the new version)
  P->>CF: Requests elections.json
  CF->>S3: Revalidates after 5 seconds (via CloudFront)
  CF-->>P: New version pointer, then the site loads the immutable version files
```

### 6.2 A member of the public submits a stall

```mermaid
sequenceDiagram
  autonumber
  actor P as Public site
  participant CF as Cloudflare<br/>backend. hostname
  participant NG as Web server<br/>[nginx]
  participant API as API<br/>[Django]
  participant DB as Database<br/>[Postgres]
  participant MG as Mailgun

  P->>CF: OPTIONS preflight (cross-origin)
  CF->>NG: Forwards (rate-limit rule applies)
  NG-->>P: CORS headers, cached for the preflight max age
  P->>CF: POST /api/0.1/stalls/ [HTTPS, JSON]
  CF->>NG: Forwards
  NG->>API: Proxies (only stall and opt-out routes allowed on backend.)
  API->>DB: Saves the pending stall
  API-)MG: Sends the confirmation email (links to the booth URL)
  API-->>P: Success response
  Note over P,DB: The stall appears on the map only after an admin approves it, which triggers 6.1.
```

---

## 7. Container diagram for Democracy Sausage, before the federal election (by about August 2027)

Scope: inside Democracy Sausage once part C, the serverless write path, lands (if it didn't for NSW). Decided in outline only (doc 15 §13). Public submissions survive a VM outage: they queue durably and Django ingests them when it's back. The election-period database moves to a managed service; between elections it lives on the maintainer's Raspberry Pi. The provider (RDS or DigitalOcean) is still open (doc 15 §10).

```mermaid
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person

  CF["<b>Cloudflare</b><br/>[Software System]<br/><br/>Reads as in NSW; write hostname<br/>with Turnstile and a rate limit"]:::external

  subgraph DS[Democracy Sausage]
    WEB["<b>Public site</b><br/>[Container: React SPA]"]:::container
    EDGE["<b>Edge</b><br/>[Container: CloudFront + Function]"]:::container
    FILES[("<b>Published files</b><br/>[Container: S3]")]:::container
    GW["<b>Write API</b><br/>[Container: API Gateway]"]:::changed
    FN["<b>Write functions</b><br/>[Container: Python Lambdas]<br/><br/>Submit, token read, edit,<br/>opt-out, notifier"]:::changed
    DDB[("<b>Stall store</b><br/>[Container: DynamoDB]<br/><br/>Stalls by ULID")]:::changed
    SQS[("<b>Ingest queue</b><br/>[Container: SQS + dead-letter queue]")]:::changed
    ADMUI["<b>Admin site</b><br/>[Container: React SPA]"]:::container
    API["<b>API</b><br/>[Container: Django on the VM]<br/><br/>Admin API; ingests from SQS"]:::changed
    W["<b>Worker</b><br/>[Container: RQ on the VM]<br/><br/>Publish, screenshots, loader"]:::container
    DB[("<b>Database</b><br/>[Container: managed Postgres in elections,<br/>Pi between]")]:::changed
  end

  MG["<b>Mailgun, then SES</b><br/>[Software System]"]:::external

  PUB -->|"Uses"| WEB
  ADM -->|"Uses"| ADMUI
  WEB -->|"Reads files [HTTPS]"| CF
  CF --> EDGE --> FILES
  WEB -->|"Submits and edits stalls [HTTPS]"| CF
  CF -->|"Forwards writes"| GW --> FN
  FN -->|"Reads and writes"| DDB
  FN -.->|"Queues new and edited stalls"| SQS
  FN -.->|"Sends confirmation emails"| MG
  SQS -.->|"VM pulls"| API
  ADMUI -->|"Admin API [HTTPS]"| CF
  CF -->|"Forwards admin."| API
  API -->|"[SQL]"| DB
  W -.->|"Publishes"| FILES

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef changed fill:#438dd5,stroke:#f5a623,stroke-width:4px,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  style DS fill:none,stroke:#1168bd,stroke-width:2px,stroke-dasharray:5 5
```

Django's public stall endpoints and the `backend.` hostname are removed when the site's `VITE_API_BASE_URL` moves to the write API (doc 15 §6.0a).

---

## 8. Container diagram for Democracy Sausage, target with the VM retired (after the federal election; a sketch, not decided)

Scope: doc 16's sketch, following Mapa's pattern. Every piece that needs a server today moves to managed services, then the VM is switched off. The phase order is in doc 16 §6.

```mermaid
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  CF["<b>Cloudflare</b><br/>[Software System]"]:::external

  subgraph DS[Democracy Sausage: all in AWS]
    WEB["<b>Public site</b><br/>[Container: SPA on S3 + CloudFront]"]:::container
    FILES[("<b>Published files</b><br/>[Container: S3]")]:::container
    WR["<b>Write API</b><br/>[Container: API Gateway + Lambdas]"]:::container
    DDB[("<b>Stall store</b><br/>[Container: DynamoDB]")]:::container
    SQS[("<b>Ingest queue</b><br/>[Container: SQS]")]:::container
    ADMUI["<b>Admin site</b><br/>[Container: SPA on S3 + CloudFront]"]:::changed
    API["<b>Admin API</b><br/>[Container: Django in Lambda]<br/><br/>Dual-stack VPC, no NAT,<br/>IPv6 to Postgres"]:::changed
    ING["<b>Ingest</b><br/>[Container: Lambda]"]:::changed
    PUBL["<b>Publisher</b><br/>[Container: SQS on commit +<br/>EventBridge sweep]"]:::changed
    IMG["<b>Map images</b><br/>[Container: Pillow, no Selenium]"]:::changed
    LOAD["<b>Loader</b><br/>[Container: Lambda or Fargate]"]:::changed
    DB[("<b>Database</b><br/>[Container: Postgres, managed in<br/>elections, Pi between]")]:::container
  end

  PUB -->|"Uses"| CF --> WEB
  WEB -->|"Reads"| FILES
  WEB -->|"Writes"| WR
  WR --> DDB
  WR -.-> SQS -.-> ING --> DB
  ADM -->|"Uses"| ADMUI
  ADMUI -->|"Admin API"| API
  API --> DB
  API -.->|"Triggers"| PUBL
  PUBL -.-> FILES
  PUBL -.-> IMG -.-> FILES
  API -.-> LOAD --> DB

  classDef person fill:#08427b,stroke:#052e56,color:#fff
  classDef container fill:#438dd5,stroke:#2e6295,color:#fff
  classDef changed fill:#438dd5,stroke:#f5a623,stroke-width:4px,color:#fff
  classDef external fill:#999999,stroke:#6b6b6b,color:#fff
  style DS fill:none,stroke:#1168bd,stroke-width:2px,stroke-dasharray:5 5
```

What goes away by this stage: the DigitalOcean VM, nginx, Redis, RQ and rq-dashboard, Selenium and Firefox, and cron (doc 16 §6). Open questions, such as egress from a VPC with no NAT, sessions and Postgres hosting, are in doc 16 §3-§7.

---

## What changes between stages

| | Today | Building (production) | NSW | Pre-federal | Target |
|---|---|---|---|---|---|
| Public reads | Django, memcached | as today | **S3 via CloudFront** | S3 | S3 |
| Public writes | Django | as today | **Django via `backend.`** | **Lambdas, DynamoDB, SQS** | Lambdas |
| Admin | VM | VM | VM | VM | **Lambda + S3** |
| Publishing | RQ → memcached | as today | **RQ → S3** | RQ → S3 | **SQS + EventBridge** |
| Map images | Selenium → memcached | as today | **Selenium → S3** | Selenium or Pillow | **Pillow** |
| Database | EC2 | EC2 | EC2 | **Managed in elections, Pi between** | same |
| Access logs | nginx on the VM | nginx | **Cloudflare Logpush → S3** | Logpush | Logpush |
| Infrastructure | By hand | **Terraform (new pieces)** | Terraform | Terraform | **Terraform, existing pieces imported** |
| Survives a VM outage | Nothing | Nothing | **Every read** | **Reads and public writes** | No VM |

## How these were drawn

- The style follows the C4 model's notation guidance: every diagram has a title stating its type and scope, a key, one-way labelled relationships, and elements showing name, type, technology and description. Each diagram stays at one level of abstraction, and infrastructure is shown in deployment diagrams (containers placed on deployment nodes) rather than as a wall of cloud icons.
- They use Mermaid `flowchart` with C4 colours rather than Mermaid's own `C4Context`/`C4Container` syntax, which is still experimental and lays out poorly on GitHub. The dynamic diagrams use Mermaid `sequenceDiagram`, one of the forms C4 allows.
- Before changing a diagram, render it locally (for example with `@mermaid-js/mermaid-cli`) to check that it parses and reads well; GitHub shows a parse error in place of a broken diagram.
