# 21. Architecture diagrams (C4): today to the target

Status: redrawn 2026-12-05 in the [C4 model](https://c4model.com) style, from doc 15 (the plan through round 158), doc 20 (delivery), doc 23 (part C) and doc 24 (post-NSW hosting); §7, §8 and the stages table updated 2026-12-31 for doc 24's answers and the simplicity review; §9-§11 added then. The diagrams follow those docs; where they disagree, the docs win.

## How to read these diagrams

C4 describes a system at a few levels of zoom. Each diagram stays at one level and shows one scope:

| Level | Answers | Diagrams here |
|---|---|---|
| 1. System context | Who uses Democracy Sausage, and which other systems does it depend on? | §1 |
| 2. Container | What are the separately running or deployed things (apps, data stores, functions), and how do they talk? | §2 today, §4 NSW, §7 part C landed, §8 target, §11 email |
| Deployment | Where does each container run (which provider, account, VM or service) in a given environment? | §3 staging while building, §5 production for NSW, §9 target, §10 its supporting services |
| Dynamic | In what order do containers collaborate for one important flow? | §6 publish, submit a stall |

The level 3 (component) and level 4 (code) diagrams are left out on purpose. The C4 guidance is to draw only the levels that add value, and the code is the better source at those levels.

### Key (applies to every flowchart below)

The colours and styling mirror the example diagrams on [c4model.com](https://c4model.com/diagrams/container): white boxes with a coloured outline, and text in the same colour as the outline.

```mermaid
---
title: "Key for every diagram in this document"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  P(["<b>Person</b><br/>[Person]<br/><br/>A human user"]):::person
  S("<b>Software system or container</b><br/>[Container: technology]<br/><br/>Part of Democracy Sausage"):::container
  D[("<b>Data store</b><br/>[Container: technology]<br/><br/>What it holds")]:::container
  X("<b>External service</b><br/>[Software System]<br/><br/>A third-party service"):::external
  Y("<b>External organisation</b><br/>[Software System]<br/><br/>Another organisation's system"):::externalorg
  N("<b>Changed in this stage</b><br/>[any element type]<br/><br/>Highlighted fill<br/><i>★ changed in this stage</i>"):::changed
  IN("<b>Infrastructure node</b><br/>[hostname, job or workflow]<br/><br/>Deployment diagrams only"):::node
  subgraph SB[System boundary: Democracy Sausage]
    I1[" "]:::invisible
  end
  subgraph PB[Provider boundary: Cloudflare, AWS, DigitalOcean]
    subgraph NB[Deployment node: account, VM or service]
      I2[" "]:::invisible
    end
  end
  P -->|"Synchronous request: what it does<br/>[protocol]"| S
  S -.->|"Asynchronous: job, event, alert or deploy<br/>[protocol]"| X

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef invisible fill:none,stroke:none
  style SB fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  style PB fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style NB fill:none,stroke:#444444,stroke-width:1px,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

- Every element shows its **name**, its **[type: technology]**, and a short description.
- Every relationship is one-way and labelled with **what it does**, plus the protocol where that matters.
- Colours by element type, as on c4model.com:
  - **green** (`#297e06`): people;
  - **blue** (`#1168bd`): Democracy Sausage itself, and the containers inside it;
  - **red** (`#bf101d`): third-party services (Cloudflare, Mapbox, Mailgun, Sentry, Cronitor, Discord);
  - **orange** (`#ed8609`): other organisations' systems (the electoral commissions);
  - **grey** (`#444444`): infrastructure nodes, deployment boundaries and every line.
- Lines: solid lines are synchronous requests; dotted lines are asynchronous (queued jobs, webhooks, alerts, deploys).
- Boundaries:
  - a solid blue box is the Democracy Sausage system boundary;
  - a dotted grey box is a provider or organisation (Cloudflare, AWS, DigitalOcean, GitHub, the maintainer's Pi);
  - a solid grey box inside one is a deployment node (for example, Amazon S3).
- **A pale yellow fill plus "★ changed in this stage"** marks what's new or changed since the previous stage. The text is there so the marking survives colour blindness and black-and-white printing. This isn't part of C4; it's added because these diagrams show change over time.
- Shapes:
  - rounded ends for people;
  - cylinders for data stores;
  - rounded rectangles for everything else.
- Box sizes carry no meaning; they follow the text.
- On the container diagrams, Sentry, Cronitor and Discord are grouped into one **Monitoring** box to keep the lines readable. The system context diagram (§1) shows them separately.
- Cloudflare sits in front of every request. On the container diagrams it appears on the lines as "via Cloudflare", not as a box, because C4 treats proxies and CDNs as deployment detail. The deployment diagrams (§3, §5) show it in full.
- In the sequence diagrams (§6): solid arrows are requests, dashed arrows are responses, open arrowheads are asynchronous messages, and numbers give the order.

### Acronyms and terms

| Term | Meaning |
|---|---|
| SPA | Single-page application: the React site, served as static files |
| CloudFront Function | A small JavaScript function that runs on every CloudFront request (not a Lambda) |
| OAC | Origin Access Control: lets only CloudFront read the S3 buckets |
| OIDC role | An AWS role GitHub Actions takes on without a stored key |
| IAM user key | A long-lived AWS access key, used by the worker on the VM to write to S3 |
| RQ | Redis Queue: the Python background job runner |
| Logpush | Cloudflare's feature that copies every request log to storage (here, S3) |
| Tunnel | Cloudflare Tunnel: reaches the Pi without opening ports |
| `backend.`, `admin.`, `staging.` | Subdomains of democracysausage.org |
| compat copies | Copies of published files at the old `/api/0.1` URLs, for third parties |
| SQS, Lambda, EventBridge, Fargate | AWS managed services: queue, functions, scheduler/event bus, containers |
| ULID | A sortable unique ID, planned for stalls after NSW |
| SES | Amazon Simple Email Service |
| Glacier IR | S3 Glacier Instant Retrieval: cheaper storage for old logs |

### Stages

| Stage | When | Status | Diagrams |
|---|---|---|---|
| Today | Now (December 2026) | As running | §1, §2 |
| Building | 7 December 2026 to the switchover | Decided | §3 |
| NSW | From the switchover (16-17 January 2027) through NSW polling day (27 March 2027) | Decided | §1, §4, §5, §6 |
| Part C landed, VM still running | After doc 24's steps 1 and 2 | Decided (doc 23; doc 24 Q8-Q11) | §7 |
| Target: the VM retired | After doc 24's step 3c, before the next federal election (Q2) | Decided (doc 24) | §8-§11 |

---

## 1. System context diagram for Democracy Sausage (today and NSW)

Scope: the whole Democracy Sausage system. At this level, today and NSW look the same: the people and the outside systems don't change. Only the inside changes, which is what the container diagrams show.

```mermaid
---
title: "System context diagram for Democracy Sausage (today and NSW 2027)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]<br/><br/>Finds sausage sizzles and cake stalls<br/>near a polling place; reports stalls"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]<br/><br/>Load polling places, review<br/>submissions, publish elections"]):::person
  TP(["<b>Third parties</b><br/>[Person]<br/><br/>Media, scripts and link previews<br/>that read the old public API"]):::person

  DS("<b>Democracy Sausage</b><br/>[Software System]<br/><br/>Public map and stall reporting site,<br/>plus the admin site"):::system

  MB("<b>Mapbox</b><br/>[Software System]<br/><br/>Map tiles and address search"):::external
  MG("<b>Mailgun</b><br/>[Software System]<br/><br/>Sends stall emails; posts<br/>delivery webhooks"):::external
  SE("<b>Sentry</b><br/>[Software System]<br/><br/>Error reports"):::external
  CR("<b>Cronitor</b><br/>[Software System]<br/><br/>Uptime and freshness checks"):::external
  DC("<b>Discord</b><br/>[Software System]<br/><br/>Alerts channel, also<br/>the phone push"):::external
  EC("<b>Electoral commissions</b><br/>[Software System]<br/><br/>Publish polling place lists"):::externalorg

  PUB -->|"Views the map, reports stalls<br/>[HTTPS]"| DS
  TP -->|"Reads polling places and stalls<br/>[HTTPS, JSON]"| DS
  ADM -->|"Manages elections and stalls<br/>[HTTPS]"| DS
  PUB -->|"Loads tiles, searches addresses<br/>[HTTPS]"| MB
  DS -.->|"Sends emails<br/>[HTTPS API]"| MG
  MG -.->|"Delivery webhooks<br/>[HTTPS]"| DS
  DS -.->|"Reports errors<br/>[HTTPS]"| SE
  CR -.->|"Checks the site is up and fresh<br/>[HTTPS]"| DS
  CR -.->|"Posts alerts<br/>[HTTPS webhook]"| DC
  ADM -->|"Downloads polling place files<br/>[HTTPS]"| EC

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef system fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

---

## 2. Container diagram for Democracy Sausage, today (December 2026)

Scope: inside Democracy Sausage as it runs now. Everything public goes through Django on one DigitalOcean VM. Cloudflare is in front of every request (shown as "via Cloudflare" on the lines; it's drawn as infrastructure in the deployment diagrams) but caches almost nothing, because it doesn't cache JSON or HTML by default. So nginx and memcached absorb the load.

```mermaid
---
title: "Container diagram for Democracy Sausage, today (December 2026)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP(["<b>Third parties</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    WEB("<b>Public site</b><br/>[Container: React, Vite SPA]<br/><br/>Map, search, stall forms"):::container
    ADMUI("<b>Admin site</b><br/>[Container: React SPA]<br/><br/>Election and stall management"):::container
    NG("<b>Web server</b><br/>[Container: nginx]<br/><br/>Serves both SPAs; answers some API<br/>reads straight from memcached"):::container
    API("<b>API</b><br/>[Container: Django, gunicorn]<br/><br/>Public API, admin API, auth"):::container
    MC[("<b>Cache</b><br/>[Container: memcached]<br/><br/>Published map GeoJSON, map images")]:::container
    Q[("<b>Job queue</b><br/>[Container: Redis]")]:::container
    W("<b>Worker</b><br/>[Container: RQ, Python]<br/><br/>Publishes to memcached; Selenium<br/>screenshots; polling place loader"):::container
    DB[("<b>Database</b><br/>[Container: Postgres on AWS EC2]<br/><br/>Elections, polling places, stalls;<br/>IP allowlist")]:::container
  end

  MB("<b>Mapbox</b><br/>[Software System]"):::external
  MG("<b>Mailgun</b><br/>[Software System]"):::external
  MON("<b>Monitoring</b><br/>[Software Systems: Sentry, Cronitor, Discord]<br/><br/>Errors, uptime checks, alerts<br/>to the phone"):::external

  PUB -->|"Views the map, reports stalls<br/>[browser]"| WEB
  ADM -->|"Manages elections and stalls<br/>[browser]"| ADMUI
  WEB -->|"Reads and writes<br/>[HTTPS via Cloudflare, JSON]"| NG
  ADMUI -->|"Calls the admin API<br/>[HTTPS via Cloudflare, JSON]"| NG
  TP -->|"Reads /api/0.1<br/>[HTTPS via Cloudflare, JSON]"| NG
  NG -->|"Reads cached responses<br/>[memcached protocol]"| MC
  NG -->|"Proxies misses, writes, admin<br/>[HTTP]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Sends edit-received and approval emails<br/>[HTTPS API]"| MG
  API -.->|"Enqueues jobs<br/>[Redis protocol]"| Q
  Q -.->|"Delivers jobs<br/>[Redis protocol]"| W
  W -.->|"Writes GeoJSON and PNGs<br/>[memcached protocol]"| MC
  W -->|"Reads and writes<br/>[SQL]"| DB
  WEB -->|"Loads tiles, searches addresses<br/>[HTTPS]"| MB
  API -.->|"Sends emails<br/>[HTTPS API]"| MG
  MG -.->|"Posts delivery webhooks<br/>[HTTPS via Cloudflare]"| NG
  WEB -.->|"Reports errors<br/>[HTTPS]"| MON
  API -.->|"Reports errors<br/>[HTTPS]"| MON
  MON -.->|"Cronitor checks lookup and a map image<br/>[HTTPS via Cloudflare]"| NG

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Staging today is the same stack on a Raspberry Pi, reached through Cloudflare Tunnel at `staging.` hostnames.

---

## 3. Deployment diagram for Democracy Sausage, staging while building (7 December 2026 to the switchover)

Scope: the staging environment. Production stays exactly as in §2 until the switchover: nothing is promoted to `production` until then, apart from cherry-picked hotfixes (round 157). The new stack is built and tested here first, in a new AWS account in Sydney, behind Cloudflare Access.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, staging while building"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  MNT(["<b>Maintainer</b><br/>[Person]"]):::person

  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    CFS("<b>staging. hostname</b><br/>[Proxy rules]<br/><br/>Access, cache rule,<br/>secret header, Logpush<br/><i>★ changed in this stage</i>"):::nodechanged
    CFB("<b>staging-backend. hostname</b><br/>[Proxy rules]<br/><i>★ changed in this stage</i>"):::nodechanged
    TUN("<b>Cloudflare Tunnel</b><br/>[Tunnel]"):::node
  end

  subgraph AWSN[AWS: new account, ap-southeast-2]
    CFD("<b>CloudFront distribution: staging</b><br/>[CDN + CloudFront Function]<br/><i>★ changed in this stage</i>"):::changed
    subgraph S3N[Amazon S3]
      S3S[("<b>Site bucket</b><br/>[S3]<br/><br/>Public site build<br/><i>★ changed in this stage</i>")]:::changed
      S3L[("<b>Log bucket</b><br/>[S3]<br/><br/>Logpush, kept forever<br/><i>★ changed in this stage</i>")]:::changed
      S3D[("<b>Data bucket</b><br/>[S3]<br/><br/>Published versions,<br/>compat copies, map images<br/><i>★ changed in this stage</i>")]:::changed
    end
  end

  subgraph PI[Maintainer's Raspberry Pi: docker]
    API("<b>API</b><br/>[Container: Django]"):::container
    W("<b>Worker</b><br/>[Container: RQ]<br/><br/>Now also publishes to S3<br/><i>★ changed in this stage</i>"):::changed
    DB[("<b>Database</b><br/>[Container: Postgres]<br/><br/>Copy of production")]:::container
  end

  subgraph GH[GitHub Actions]
    TF("<b>Terraform workflow</b><br/>[CI]<br/><br/>Plan on PR, apply on merge<br/><i>★ changed in this stage</i>"):::nodechanged
    SD("<b>Site deploy workflow</b><br/>[CI]<br/><i>★ changed in this stage</i>"):::nodechanged
  end

  MNT -->|"Uses the site<br/>[HTTPS]"| CFS
  MNT -->|"Writes stalls<br/>[HTTPS]"| CFB
  CFS -->|"Forwards cache misses with the secret header<br/>[HTTPS]"| CFD
  CFD -->|"Reads objects<br/>[S3 API, OAC]"| S3S
  CFD -->|"Reads objects<br/>[S3 API, OAC]"| S3D
  CFS -.->|"Pushes request logs<br/>[Logpush]"| S3L
  CFB -->|"Forwards<br/>[HTTPS]"| TUN -->|"Forwards<br/>[tunnel]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  W -.->|"publish_election: files, PNGs<br/>[S3 API, IAM key]"| S3D
  W -.->|"Screenshots load the staging map<br/>[HTTPS, Access service token]"| CFS
  TF -.->|"Applies<br/>[OIDC role]"| CFD
  TF -.->|"Applies records<br/>[API token]"| CFS
  SD -.->|"Uploads build<br/>[OIDC role]"| S3S

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef nodechanged fill:#fff4cc,stroke:#444444,stroke-width:2px,color:#444444
  style CFN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style S3N fill:none,stroke:#444444,stroke-width:1px,color:#444444
  style PI fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style GH fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

What exists by the end of this stage (doc 20 §2): the AWS account baseline, Terraform and CI, the staging stack, the publisher (parts A12-A17, A24), the site reading files (part B), and the production stack applied but not yet live (D8, applied in the switchover window).

---

## 4. Container diagram for Democracy Sausage, NSW 2027 (from the switchover, 16-17 January 2027)

Scope: inside Democracy Sausage during NSW. Cloudflare is in front of every request, shown as "via Cloudflare" on the lines and as infrastructure in §5. Reads come from published static files and never touch Django. Writes go straight from the site to Django through `backend.democracysausage.org`. Admin still goes straight to the VM. Memcached is gone (A25).

```mermaid
---
title: "Container diagram for Democracy Sausage, NSW 2027"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP(["<b>Third parties</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    WEB("<b>Public site</b><br/>[Container: React, Vite SPA]<br/><br/>Reads published files;<br/>posts writes cross-origin<br/><i>★ changed in this stage</i>"):::changed
    EDGE("<b>Edge</b><br/>[Container: CloudFront + CloudFront Function]<br/><br/>Rejects requests without the secret header;<br/>maps old API URLs and app routes to files<br/><i>★ changed in this stage</i>"):::changed
    FILES[("<b>Published files</b><br/>[Container: S3]<br/><br/>Site build, versioned election data,<br/>compat copies, map images<br/><i>★ changed in this stage</i>")]:::changed
    ADMUI("<b>Admin site</b><br/>[Container: React SPA]"):::container
    NG("<b>Web server</b><br/>[Container: nginx]<br/><br/>Admin, plus a backend. block:<br/>stall, opt-out and health routes only<br/><i>★ changed in this stage</i>"):::changed
    API("<b>API</b><br/>[Container: Django, gunicorn]<br/><br/>Admin API, stall writes"):::container
    Q[("<b>Job queue</b><br/>[Container: Redis]")]:::container
    W("<b>Worker</b><br/>[Container: RQ, Python]<br/><br/>publish_election writes files to S3;<br/>second queue: screenshots, loader<br/><i>★ changed in this stage</i>"):::changed
    DB[("<b>Database</b><br/>[Container: Postgres on AWS EC2]")]:::container
    LOGS[("<b>Access logs</b><br/>[Container: S3]<br/><br/>Every Cloudflare request field, forever<br/><i>★ changed in this stage</i>")]:::changed
  end

  CF("<b>Cloudflare</b><br/>[Software System: Free plan]<br/><br/>In front of every request; shown<br/>here only for its logs"):::external
  MB("<b>Mapbox</b><br/>[Software System]"):::external
  MG("<b>Mailgun</b><br/>[Software System]"):::external
  MON("<b>Monitoring</b><br/>[Software Systems: Sentry, Cronitor, Discord]<br/><br/>Errors, uptime checks, alerts<br/>to the phone"):::external

  PUB -->|"Views the map, reports stalls<br/>[browser]"| WEB
  ADM -->|"Manages elections and stalls<br/>[browser]"| ADMUI
  WEB -->|"Reads files<br/>[HTTPS via Cloudflare cache]"| EDGE
  TP -->|"Reads /api/0.1<br/>[HTTPS via Cloudflare cache]"| EDGE
  EDGE -->|"Reads objects<br/>[S3 API, OAC]"| FILES
  WEB -->|"Submits and edits stalls<br/>[HTTPS via Cloudflare, backend.]"| NG
  ADMUI -->|"Calls the admin API<br/>[HTTPS via Cloudflare]"| NG
  NG -->|"Proxies allowed routes<br/>[HTTP]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Enqueues publish after commit<br/>[Redis protocol]"| Q
  Q -.->|"Delivers jobs<br/>[Redis protocol]"| W
  W -->|"Reads<br/>[SQL]"| DB
  W -.->|"Writes files and PNGs<br/>[S3 API, IAM key]"| FILES
  CF -.->|"Pushes request logs<br/>[Logpush]"| LOGS
  WEB -->|"Loads tiles, searches addresses<br/>[HTTPS]"| MB
  API -.->|"Sends emails<br/>[HTTPS API]"| MG
  MG -.->|"Posts delivery webhooks to the admin host<br/>[HTTPS via Cloudflare]"| NG
  WEB -.->|"Reports errors<br/>[HTTPS]"| MON
  API -.->|"Reports errors; posts new-stall<br/>messages to Discord [HTTPS]"| MON
  W -.->|"Map image alarm<br/>[HTTPS, to Discord]"| MON
  W -.->|"Screenshots load the public map<br/>[HTTPS via Cloudflare, headless Firefox]"| EDGE
  MON -.->|"Cronitor checks elections.json and a map image<br/>[HTTPS via Cloudflare]"| EDGE
  MON -.->|"Cronitor checks /api/0.1/health/<br/>[HTTPS via Cloudflare, backend.]"| NG

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

If Django or Postgres is down in this stage, the map and every read keep working, at the last published version. Submissions, edits and admin fail until it's back (doc 15 §1).

---

## 5. Deployment diagram for Democracy Sausage, production for NSW 2027

Scope: the production environment from the switchover. This maps the containers in §4 onto the infrastructure they run on, across three providers. Staging (§3) has the same shape, with the Pi in place of the DigitalOcean VM and EC2.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, production, NSW 2027"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    H1("<b>democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Cache rule: follow origin headers;<br/>transform rule: secret header"):::node
    H2("<b>backend.democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Rate-limit rule"):::node
    H3("<b>admin.democracysausage.org</b><br/>[Proxied hostname]"):::node
    LP("<b>Logpush job</b><br/>[HTTP requests dataset]"):::node
  end

  subgraph AWSN[AWS: new account, ap-southeast-2, managed by Terraform]
    EDGE("<b>Edge</b><br/>[CloudFront, price class All,<br/>CloudFront Function, custom 404]"):::container
    subgraph S3N[Amazon S3]
      SITE[("<b>Site bucket</b>")]:::container
      DATA[("<b>Data bucket</b><br/>prevent_destroy")]:::container
      LOGS[("<b>Log bucket</b><br/>Glacier IR after 90 days;<br/>prevent_destroy")]:::container
    end
  end

  subgraph DO[DigitalOcean: one VM, docker]
    NG("<b>Web server</b><br/>[nginx]"):::container
    API("<b>API</b><br/>[Django, gunicorn]"):::container
    Q[("<b>Job queue</b><br/>[Redis]")]:::container
    W("<b>Worker</b><br/>[RQ, Selenium]"):::container
  end

  subgraph AWSOLD[AWS: existing account]
    DB[("<b>Database</b><br/>[Postgres on EC2,<br/>IP allowlist]")]:::container
  end

  subgraph GH[GitHub Actions]
    TF("<b>Terraform workflow</b><br/>apply-production role"):::node
    SD("<b>Site deploy workflow</b>"):::node
    CD("<b>Production CI/CD</b><br/>[pushes images to Docker Hub]"):::node
  end

  H1 -->|"Forwards cache misses<br/>[HTTPS]"| EDGE
  EDGE -->|"Reads<br/>[S3 API, OAC]"| SITE
  EDGE -->|"Reads<br/>[S3 API, OAC]"| DATA
  LP -.->|"Writes gzipped logs<br/>[S3 API]"| LOGS
  H2 -->|"Forwards<br/>[HTTPS]"| NG
  H3 -->|"Forwards<br/>[HTTPS]"| NG
  NG -->|"Proxies<br/>[HTTP]"| API
  API -->|"Reads and writes<br/>[SQL over the internet]"| DB
  API -.->|"Enqueues<br/>[Redis protocol]"| Q
  Q -.->|"Delivers jobs"| W
  W -->|"Reads<br/>[SQL]"| DB
  W -.->|"Writes files<br/>[S3 API, IAM user key]"| DATA
  W -.->|"Screenshots load the public map<br/>[HTTPS, headless Firefox]"| H1
  TF -.->|"Applies infrastructure<br/>[AWS API, OIDC role]"| EDGE
  SD -.->|"Uploads the build<br/>[S3 API, OIDC role]"| SITE
  CD -.->|"Builds images the VM pulls<br/>[Docker Hub]"| NG

  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  style CFN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style S3N fill:none,stroke:#444444,stroke-width:1px,color:#444444
  style DO fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSOLD fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style GH fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Grey boxes are infrastructure nodes (hostnames, jobs, workflows); blue boxes are the containers from §4, placed on the node they run on. The database is reached over the internet from the VM, limited by an IP allowlist.

---

## 6. Dynamic diagrams for Democracy Sausage, NSW 2027

C4 allows dynamic diagrams as sequence diagrams. These show the three flows the NSW design depends on most.

### 6.1 Publishing an election after an admin edit

```mermaid
---
title: "Dynamic diagram for Democracy Sausage: publishing an election (NSW 2027)"
---
%%{init: {'theme':'base','themeVariables':{'actorBkg':'#ffffff','actorBorder':'#1168bd','actorTextColor':'#1168bd','actorLineColor':'#444444','signalColor':'#444444','signalTextColor':'#444444','labelBoxBkgColor':'#ffffff','labelBoxBorderColor':'#444444','noteBkgColor':'#fff4cc','noteBorderColor':'#444444','noteTextColor':'#444444','sequenceNumberColor':'#ffffff','fontFamily':'Arial','fontSize':'17px'},'themeCSS':'text:not([class]) { font-size: 28px; font-weight: bold; fill: #222; text-anchor: middle; }'}}%%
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
  W->>S3: Writes compat copies
  W->>S3: Writes elections.json last (points at the new version)
  W-)Q: Enqueues the screenshot job, which writes the map image
  P->>CF: Requests elections.json
  CF->>S3: Revalidates after 5 seconds (via CloudFront)
  CF-->>P: New version pointer, then the site loads the immutable version files
```

### 6.2 A member of the public submits a stall

```mermaid
---
title: "Dynamic diagram for Democracy Sausage: submitting a stall (NSW 2027)"
---
%%{init: {'theme':'base','themeVariables':{'actorBkg':'#ffffff','actorBorder':'#1168bd','actorTextColor':'#1168bd','actorLineColor':'#444444','signalColor':'#444444','signalTextColor':'#444444','labelBoxBkgColor':'#ffffff','labelBoxBorderColor':'#444444','noteBkgColor':'#fff4cc','noteBorderColor':'#444444','noteTextColor':'#444444','sequenceNumberColor':'#ffffff','fontFamily':'Arial','fontSize':'17px'},'themeCSS':'text:not([class]) { font-size: 28px; font-weight: bold; fill: #222; text-anchor: middle; }'}}%%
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
  NG->>API: Proxies
  API-->>P: CORS headers (corsheaders), cached for the preflight max age
  P->>CF: POST /api/0.1/stalls/ [HTTPS, JSON]
  CF->>NG: Forwards
  NG->>API: Proxies (only stall, opt-out and health routes on backend.)
  API->>DB: Saves the pending stall
  API-)MG: Sends the confirmation email (links to the booth URL)
  API-->>P: Success response
  Note over P,DB: The stall appears on the map only after an admin approves it, which triggers 6.1.
```

### 6.3 The VM is down during NSW

This is the reason for the NSW design: if the DigitalOcean VM (or Postgres) fails, reads carry on from S3 and only writes and admin stop.

```mermaid
---
title: "Dynamic diagram for Democracy Sausage: the VM is down (NSW 2027)"
---
%%{init: {'theme':'base','themeVariables':{'actorBkg':'#ffffff','actorBorder':'#1168bd','actorTextColor':'#1168bd','actorLineColor':'#444444','signalColor':'#444444','signalTextColor':'#444444','labelBoxBkgColor':'#ffffff','labelBoxBorderColor':'#444444','noteBkgColor':'#fff4cc','noteBorderColor':'#444444','noteTextColor':'#444444','sequenceNumberColor':'#ffffff','fontFamily':'Arial','fontSize':'17px'},'themeCSS':'text:not([class]) { font-size: 28px; font-weight: bold; fill: #222; text-anchor: middle; }'}}%%
sequenceDiagram
  autonumber
  actor P as Public site
  actor T as Third party
  participant CF as Cloudflare
  participant E as Edge + published files<br/>[CloudFront, S3]
  participant VM as Web server and API<br/>[nginx, Django on the VM]
  participant CR as Cronitor
  participant SE as Sentry
  participant DC as Discord

  Note over VM: The VM or Postgres is down
  P->>CF: Requests elections.json and version files
  CF->>E: Forwards cache misses
  E-->>P: The last published version, so the map works
  T->>CF: GET /api/0.1/... (old API)
  CF->>E: Forwards
  E-->>T: Compat copies, at the last published version
  P->>CF: POST /api/0.1/stalls/ (backend.)
  CF-xVM: Can't connect
  CF-->>P: Cloudflare error page (5xx)
  P-)SE: Reports the failed submission
  CR->>CF: Checks elections.json and a map image
  CF-->>CR: Both still served from S3, so they pass
  CR->>CF: Checks /api/0.1/health/ (backend.)
  CF-xVM: Can't connect
  CF-->>CR: 5xx, so the health check fails
  CR-)DC: Alerts the maintainers
  Note over P,DC: Admin and submissions stay down until the VM is back. Nothing new is published, so the map stays at the last version.
```

Both S3-served Cronitor checks keep passing during a VM outage, and the map image alarm runs on the VM itself. So a third Cronitor check hits a health route on `backend.` that touches the database, and alerts Discord within about 5 minutes (doc 20 §10 question 9, D13 and A23).

---

## 7. Container diagram for Democracy Sausage, part C landed (the VM still running)

Scope: inside Democracy Sausage once part C, the serverless write path, lands (doc 23 stage 1). One stalls function sits behind the site's own CloudFront distribution at `/api/stalls/*`. It queues every new stall for Django to pull, so submissions survive a VM outage: Django ingests them when it's back. Reading, editing and opting out of a stall already submitted still go to Django on the VM through `backend.`, so they stop if the VM or database is down (maintainer, 2026-12-24); they move to a Lambda in the next stage. Between elections the database lives on the maintainer's Raspberry Pi (doc 24 step 0b); RDS for election periods comes later, in doc 24's step 3a (DB6), so an election before then still uses the EC2 database. Email has already moved from Mailgun to SES at the start of doc 24's step 1 (Q8-Q9), and alarms reach Discord through EventBridge with no Lambda (doc 24 SM5); SES events reach Django's webhook the same way (EM3). The health check has moved from `backend.` to the admin host (doc 24 Q11).

```mermaid
---
title: "Container diagram for Democracy Sausage, part C landed"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    WEB("<b>Public site</b><br/>[Container: React SPA]"):::container
    EDGE("<b>Edge</b><br/>[Container: CloudFront + Function]<br/><br/>Adds an /api/stalls/* behaviour<br/>(no Function on it)<br/><i>★ changed in this stage</i>"):::changed
    FILES[("<b>Published files</b><br/>[Container: S3]")]:::container
    FN("<b>Stalls function</b><br/>[Container: Python Lambda, function URL]<br/><br/>Submit (sends the confirmation email)<br/><i>★ changed in this stage</i>"):::changed
    SQS[("<b>Ingest queue</b><br/>[Container: SQS + dead-letter queue]<br/><i>★ changed in this stage</i>")]:::changed
    ADMUI("<b>Admin site</b><br/>[Container: React SPA]"):::container
    API("<b>API</b><br/>[Container: Django on the VM]<br/><br/>Admin API, public stall edits<br/>and opt-outs;<br/>ingests from SQS<br/><i>★ changed in this stage</i>"):::changed
    W("<b>Worker</b><br/>[Container: RQ on the VM]<br/><br/>Publish, screenshots, loader"):::container
    DB[("<b>Database</b><br/>[Container: Postgres on the Pi between elections;<br/>EC2, then RDS from step 3a, in elections]<br/><i>★ changed in this stage</i>")]:::changed
    EVB("<b>EventBridge rules</b><br/>[Container: EventBridge + API destination]<br/><br/>CloudWatch alarms to Discord;<br/>SES events to Django's webhook<br/><i>★ changed in this stage</i>"):::changed
  end

  MG("<b>Amazon SES</b><br/>[Software System]<br/><br/>Email, from step 1"):::external
  MON("<b>Monitoring</b><br/>[Software Systems: Sentry, Cronitor, Discord]<br/><br/>Errors, uptime checks, alerts<br/>to the phone"):::external

  PUB -->|"Views the map, reports stalls<br/>[browser]"| WEB
  ADM -->|"Manages elections and stalls<br/>[browser]"| ADMUI
  WEB -->|"Reads files<br/>[HTTPS via Cloudflare cache]"| EDGE
  EDGE -->|"Reads objects<br/>[S3 API]"| FILES
  WEB -->|"Submits stalls<br/>[same-origin HTTPS via Cloudflare, Turnstile]"| EDGE
  WEB -->|"Reads, edits, opts out of a submitted stall<br/>[HTTPS via Cloudflare, backend.]"| API
  EDGE -->|"Forwards /api/stalls/*<br/>[function URL, secret header]"| FN
  FN -.->|"Queues new stalls<br/>[SQS API]"| SQS
  FN -.->|"Sends confirmation emails<br/>[SES API]"| MG
  API -.->|"Sends approval and<br/>edit-received emails [SES API]"| MG
  API -->|"Pulls stalls to ingest<br/>[SQS API]"| SQS
  ADMUI -->|"Calls the admin API<br/>[HTTPS via Cloudflare]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  W -.->|"Publishes election files<br/>[S3 API]"| FILES
  WEB -.->|"Reports errors<br/>[HTTPS]"| MON
  FN -.->|"Reports errors<br/>[HTTPS]"| MON
  SQS -.->|"Dead letters and backlog<br/>[CloudWatch alarms]"| EVB
  EVB -.->|"Posts alarms<br/>[HTTPS, to Discord]"| MON
  MG -.->|"Email events<br/>[EventBridge]"| EVB
  EVB -.->|"Posts SES events<br/>[HTTPS, admin host webhook]"| API
  MON -.->|"Cronitor checks elections.json and a map image<br/>[HTTPS via Cloudflare]"| EDGE
  MON -.->|"Cronitor checks the health route<br/>[HTTPS, admin host]"| API

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

No API Gateway, DynamoDB or separate notifier (doc 23). Django's public submit endpoint is removed once the site writes to the function (doc 23 C26). `backend.` keeps serving stall edits and opt-outs until the next stage (C27-C28).

---

## 8. Container diagram for Democracy Sausage, target with the VM retired (before the next federal election)

Scope: doc 24 as decided (all of its §9 answered by 2026-12-23), following Mapa's pattern. The VM is retired before the next federal election, as part of the gate (Q2). Only code that connects to the database is in the VPC (the admin API, the edit Lambda, the management Lambda, ingest, the publisher and the loader); it's dual-stack with no NAT gateway, so it reaches only IPv6 hosts: SES and EventBridge directly, and Postgres over IPv6. Discord is IPv4-only, so VPC code posts to it through EventBridge (Q8). The step order is in doc 24 §6.

```mermaid
---
title: "Container diagram for Democracy Sausage, target with the VM retired"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage: all in AWS]
    WEB("<b>Public site</b><br/>[Container: SPA on S3 + CloudFront]"):::container
    FILES[("<b>Published files</b><br/>[Container: S3]")]:::container
    WR("<b>Stalls function</b><br/>[Container: Lambda behind CloudFront, no VPC]<br/><br/>Submit"):::container
    SQS[("<b>Ingest queue</b><br/>[Container: SQS + dead-letter queue]")]:::container
    ADMUI("<b>Admin site</b><br/>[Container: SPA on S3 + CloudFront]<br/><i>★ changed in this stage</i>"):::changed
    IMG("<b>Map images</b><br/>[Container: Pillow, no Selenium]<br/><i>★ changed in this stage</i>"):::changed
    EVB("<b>EventBridge rules</b><br/>[Container: EventBridge + API destination]<br/><br/>Alarms, Django's pings,<br/>SES events to Django"):::container
    subgraph VPC[Dual-stack VPC, no NAT]
      ED("<b>Edit Lambda</b><br/>[Container: Lambda, Django image,<br/>behind CloudFront]<br/><br/>Read, edit, opt out<br/><i>★ changed in this stage</i>"):::changed
      API("<b>Admin API</b><br/>[Container: Django 5.2 in Lambda,<br/>function URL behind CloudFront]<br/><i>★ changed in this stage</i>"):::changed
      ING("<b>Ingest</b><br/>[Container: Lambda]<br/><i>★ changed in this stage</i>"):::changed
      LOAD("<b>Loader</b><br/>[Container: Lambda]<br/><i>★ changed in this stage</i>"):::changed
      PUBL("<b>Publisher</b><br/>[Container: Lambda on SQS +<br/>EventBridge sweep]<br/><i>★ changed in this stage</i>"):::changed
      MGMT("<b>Management</b><br/>[Container: Lambda, Django image]<br/><br/>Commands, schedules<br/><i>★ changed in this stage</i>"):::changed
      DB[("<b>Database</b><br/>[Container: RDS Postgres]<br/><br/>In elections. Between them,<br/>the Pi over IPv6")]:::container
    end
  end

  SES("<b>Amazon SES</b><br/>[Software System]"):::external
  MON("<b>Monitoring</b><br/>[Software Systems: Sentry, Cronitor, Discord]"):::external

  PUB -->|"Views the map, reports stalls<br/>[browser]"| WEB
  WEB -->|"Reads published files<br/>[HTTPS via Cloudflare]"| FILES
  WEB -->|"Submits stalls<br/>[same-origin HTTPS via Cloudflare]"| WR
  WEB -->|"Reads, edits, opts out of a submitted stall<br/>[same-origin HTTPS via Cloudflare]"| ED
  ED -->|"Reads and updates stalls<br/>[SQL, least-privilege role]"| DB
  WR -.->|"Queues new stalls<br/>[SQS API]"| SQS
  WR -.->|"Confirmation emails<br/>[SES API]"| SES
  SQS -.->|"Triggers"| ING
  ING -->|"Writes stalls<br/>[SQL]"| DB
  ADM -->|"Manages elections and stalls<br/>[browser]"| ADMUI
  ADMUI -->|"Calls the admin API<br/>[HTTPS via Cloudflare]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Queues a publish on commit<br/>[SQS API]"| PUBL
  PUBL -->|"Reads elections<br/>[SQL]"| DB
  PUBL -.->|"Writes election files<br/>[S3 API]"| FILES
  MGMT -->|"Runs commands<br/>[SQL]"| DB
  PUBL -.->|"Requests map images"| IMG
  IMG -.->|"Writes PNGs<br/>[S3 API]"| FILES
  API -.->|"Starts a load"| LOAD
  LOAD -->|"Writes polling places<br/>[SQL]"| DB
  API -.->|"Emails [SES API over IPv6]"| SES
  ED -.->|"Edit-received emails<br/>[SES API over IPv6]"| SES
  ING -.->|"Per-batch ping<br/>[PutEvents over IPv6]"| EVB
  EVB -.->|"Posts to Discord<br/>[HTTPS]"| MON
  SES -.->|"Email events<br/>[EventBridge]"| EVB
  API -.->|"Reports errors<br/>[HTTPS over IPv6]"| MON
  WR -.->|"Reports errors<br/>[HTTPS]"| MON
  EVB -.->|"Posts SES events<br/>[HTTPS, admin webhook]"| API

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  style VPC fill:none,stroke:#1168bd,stroke-width:1px,stroke-dasharray:5 5,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

What goes away by this stage: the DigitalOcean VM, nginx, Redis, RQ and rq-dashboard, Selenium and Firefox, cron, and `backend.` (kept only as a Cloudflare redirect for old opt-out links, doc 23 C28). Decided in doc 24 §9: RDS `db.t4g.small` in elections (Q1), the loader as a Lambda (Q3), the admin Lambda's details (Q4), Django 5.2 (Q5), SES and EventBridge for sending from the VPC (Q8-Q9). The health check moves again when admin becomes a Lambda (Q11).

---

## 9. Deployment diagram for Democracy Sausage, production, target with the VM retired

Scope: the production environment once doc 24's step 3c is done. This maps the containers in §8 onto the infrastructure they run on. Only the main paths are drawn; §8 has every call between containers. Staging has the same shape in its own stack, with its database on the Pi all year.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, production, target with the VM retired"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    H1("<b>democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Cache, rate limit,<br/>secret header"):::node
    H3("<b>admin.democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Secret header"):::node
    H2("<b>backend.democracysausage.org</b><br/>[Redirect only]<br/><br/>Old opt-out links to a<br/>'link expired' page"):::node
  end

  subgraph AWSN[AWS: ap-southeast-2, managed by Terraform]
    CF1("<b>Public edge</b><br/>[CloudFront]"):::container
    CF2("<b>Admin edge</b><br/>[CloudFront]"):::container
    subgraph S3N[Amazon S3]
      SITE[("<b>Site bucket</b><br/>Public site")]:::container
      DATA[("<b>Data bucket</b><br/>Published files,<br/>map images")]:::container
      ASITE[("<b>Admin site bucket</b>")]:::container
    end
    subgraph OUT[Outside the VPC: can reach the whole internet]
      FN("<b>Stalls function</b><br/>[Python Lambda]<br/><br/>Takes new stalls"):::container
      IMG("<b>Map images</b><br/>[Lambda, Pillow]"):::container
    end
    Q[("<b>Queues</b><br/>[SQS]<br/><br/>Ingest (with dead-letter<br/>queue) and publish")]:::container
    EVB("<b>EventBridge</b><br/>[Rules, schedules,<br/>API destinations]"):::container
    SES("<b>Amazon SES</b><br/>[Email]"):::external
    subgraph VPC[Private network, VPC: no NAT gateway, outbound over IPv6 only]
      DJ("<b>Django</b><br/>[Six Lambda functions sharing one Django 5.2 image]<br/><br/>Admin API<br/>Edit (read, edit, opt out)<br/>Ingest<br/>Publisher<br/>Management<br/>Loader"):::container
      RDS[("<b>Database, in elections</b><br/>[RDS Postgres, db.t4g.small]<br/><br/>Created before each election,<br/>destroyed after")]:::container
    end
  end

  subgraph HOME[Maintainer's home: Raspberry Pi]
    PI[("<b>Database, between elections</b><br/>[Postgres in Docker]<br/><br/>Open only to an allowlist<br/>(the VPC's IPv6 range),<br/>with TLS")]:::container
  end

  DIS("<b>Discord</b><br/>[Alerts, IPv4 only]"):::external

  H1 -->|"Forwards cache misses<br/>[HTTPS]"| CF1
  H3 -->|"Forwards<br/>[HTTPS]"| CF2
  CF1 -->|"Reads<br/>[S3 API, OAC]"| SITE
  CF1 -->|"Reads<br/>[S3 API, OAC]"| DATA
  CF1 -->|"New stalls<br/>[function URL]"| FN
  CF1 -->|"Reads, edits, opt-outs<br/>[function URL]"| DJ
  CF2 -->|"Admin API<br/>[function URL]"| DJ
  CF2 -->|"Reads<br/>[S3 API, OAC]"| ASITE
  FN -.->|"Queues new stalls<br/>[SQS API]"| Q
  FN -.->|"Confirmation emails<br/>[SES API]"| SES
  Q <-.->|"Triggers ingest and publisher;<br/>admin queues a publish"| DJ
  DJ -->|"In elections<br/>[SQL inside the VPC]"| RDS
  DJ -->|"Between elections<br/>[SQL over IPv6, TLS]"| PI
  DJ -.->|"Writes files<br/>[S3 gateway endpoint]"| DATA
  DJ -.->|"Requests map images<br/>[Lambda API over IPv6]"| IMG
  IMG -.->|"Writes images<br/>[S3 API]"| DATA
  DJ -.->|"Emails<br/>[SES API over IPv6]"| SES
  DJ <-.->|"Pings out over IPv6;<br/>schedules in"| EVB
  EVB -.->|"Alarms and pings<br/>[HTTPS]"| DIS

  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style CFN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style S3N fill:none,stroke:#444444,stroke-width:1px,color:#444444
  style OUT fill:none,stroke:#444444,stroke-width:1px,color:#444444
  style VPC fill:#f3f7fc,stroke:#1168bd,stroke-width:2px,stroke-dasharray:5 5,color:#1168bd
  style HOME fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

**The rule for what goes in the private network:** only code that talks to the database. Everything else stays outside it, where it can reach the whole internet.

**Only one database is live at a time:** RDS during elections, the Pi between them (doc 24 DB5-DB9).

**Left out to keep it readable** (the supporting services are in §10, the email events in §11): Cloudflare Logpush to the log bucket, SES's events coming back through EventBridge to the admin API (EM3), CloudWatch logs and alarms, Sentry and Cronitor, the secrets in SSM Parameter Store, the images in ECR, and GitHub Actions, which deploys all of it through OIDC roles.

---

## 10. Deployment diagram for Democracy Sausage, production, supporting services

Scope: §9's production environment again, showing what deploys it, watches it and holds its secrets. The application itself is collapsed to two boxes; §9 has the detail.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, production, supporting services"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  subgraph GH[GitHub Actions: deploys, using short-lived AWS roles]
    TF("<b>Terraform</b><br/>Infrastructure"):::node
    IM("<b>Code deploy</b><br/>Builds images, runs<br/>migrations"):::node
    SD("<b>Site deploy</b><br/>Public and admin sites"):::node
  end

  subgraph AWSN[AWS]
    ECR[("<b>ECR</b><br/>Container images")]:::node
    LAM("<b>Lambda functions</b><br/>[Django, stalls function,<br/>map images]"):::container
    SITES("<b>Public and admin sites</b><br/>[S3 + CloudFront]"):::container
    SSM[("<b>SSM Parameter Store</b><br/>Secrets")]:::node
    CW("<b>CloudWatch</b><br/>Function logs, alarms"):::node
    EVB("<b>EventBridge</b><br/>Sends to Discord"):::node
    LOGS[("<b>Log bucket</b><br/>[S3]<br/><br/>Every web request")]:::node
    BUD("<b>Budget and cost alerts</b>"):::node
  end

  CF("<b>Cloudflare</b><br/>[In front of every request]"):::node
  CRON("<b>Cronitor</b><br/>[Uptime checks]"):::external
  SEN("<b>Sentry</b><br/>[Errors]"):::external
  DIS("<b>Discord</b><br/>[Phone alerts]"):::external
  ME(["<b>Maintainer</b>"]):::person

  TF -.->|"Creates and changes"| AWSN
  IM -.->|"Pushes images"| ECR
  ECR -.->|"Runs from"| LAM
  SD -.->|"Uploads the build"| SITES
  SSM -->|"Reads secrets"| LAM
  LAM -.->|"Writes logs"| CW
  CW -.->|"Alarms"| EVB
  LAM -.->|"Django's pings"| EVB
  EVB -.->|"Posts"| DIS
  LAM -.->|"Errors"| SEN
  SITES -.->|"Browser errors"| SEN
  CRON -->|"Checks elections.json and a map image,<br/>and admin's health route"| CF
  CF -->|"Forwards"| SITES
  CF -->|"Forwards"| LAM
  CF -.->|"Logpush"| LOGS
  CRON -.->|"Down and back up"| DIS
  DIS -.->|"Notifies"| ME
  SEN -.->|"Alert rules"| ME
  BUD -.->|"Emails"| ME

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style GH fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

**What wakes the maintainer:** Discord, for alarms, Cronitor and Django's pings. Sentry's alert rules and the AWS budget emails arrive separately.

---

## 11. Container diagram for Democracy Sausage, email out and what comes back

Scope: every email Democracy Sausage sends once SES is in and the VM is retired, and the two things that come back: SES's delivery events, and people clicking the links. There's no inbound mailbox in the system. Click tracking is off (doc 24 EM3).

```mermaid
---
title: "Container diagram for Democracy Sausage: email out, and what comes back"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  SUB(["<b>Submitter</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage]
    FN("<b>Stalls function</b><br/>[Lambda]<br/><br/>Sends: we got your stall"):::container
    DJ("<b>Django</b><br/>[Lambda]<br/><br/>Sends: stall approved,<br/>we got your edit,<br/>reminders to admins"):::container
    WEB("<b>Public site</b><br/>Edit and opt-out pages"):::container
    DB[("<b>Database</b><br/>Stalls, and every email<br/>event, kept forever")]:::container
    EV1("<b>EventBridge</b><br/>Email events to Django:<br/>sent, delivered, opened,<br/>bounced, complained"):::container
    EV2("<b>EventBridge</b><br/>Alarms to Discord"):::container
    CW("<b>CloudWatch alarms</b><br/>Bounce rate, complaint rate"):::container
  end

  SES("<b>Amazon SES</b><br/>[Keeps a searchable copy<br/>of events for 30 days]"):::external
  DIS("<b>Discord</b>"):::external

  FN -.->|"1. Sends"| SES
  DJ -.->|"1. Sends"| SES
  SES -.->|"2. Delivers"| SUB
  SES -.->|"2. Delivers"| ADM
  SES -.->|"3. Events"| EV1
  EV1 -.->|"4. Posts each event<br/>[HTTPS, admin host]"| DJ
  DJ -->|"5. Saves"| DB
  SES -.->|"Overall rates"| CW
  CW -.->|"Too high"| EV2
  EV2 -.->|"Posts"| DIS
  SUB -->|"Clicks a link<br/>in the email"| WEB
  WEB -->|"Sends the edit or opt-out<br/>[HTTPS]"| DJ

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

The confirmation email carries an edit link only. EventBridge is drawn twice because its two jobs are unrelated. If Django or the database is down for over 24 hours, step 4's events are lost, which is accepted (doc 24 EM3).

---

## What changes between stages

| | Today | Building (production) | NSW | Part C landed | Target (VM retired before federal) |
|---|---|---|---|---|---|
| Public reads | Django, memcached | as today | **S3 via CloudFront** | S3 | S3 |
| Public writes | Django | as today | **Django via `backend.`** | **Submits: Lambda → SQS → Django ingest. Edits and opt-outs: Django via `backend.`** | same, with ingest, edits and opt-outs in Lambdas |
| Admin | VM | VM | VM | VM | **Django 5.2 in Lambda + S3** |
| Publishing | RQ → memcached | as today | **RQ → S3** | RQ → S3 | **SQS + EventBridge** |
| Map images | Selenium → memcached | as today | **Selenium → S3** | Selenium → S3 | **Pillow** |
| Database | EC2 | EC2 | EC2 | **Pi between elections** (RDS in elections from doc 24 step 3a) | RDS in elections, Pi between |
| Email | Mailgun | Mailgun | Mailgun | **SES** (from doc 24 step 1) | SES |
| Alarms to Discord | Map image alarm on the VM | as today | as today | **CloudWatch → EventBridge → Discord** | same, plus Django's pings |
| Access logs | nginx on the VM | nginx | **Cloudflare Logpush → S3** | Logpush | Logpush |
| Infrastructure | By hand | **Terraform (new pieces)** | Terraform | Terraform | **Terraform; Cloudflare's remaining settings imported** |
| Survives a VM outage | Nothing | Nothing | **Every read** | **Reads and submits** (not edits or opt-outs) | No VM |

## How these were drawn

- Each diagram was checked against the C4 [notation guidance](https://c4model.com/diagrams/notation) and the [diagram review checklist](https://c4model.com/diagrams/checklist), and infrastructure follows Simon Brown's advice to [favour deployment diagrams over infrastructure diagrams](https://dev.to/simonbrown/cloud-architecture-diagrams-3pbm).
- The style follows the C4 model's notation guidance: every diagram has a title stating its type and scope, a key, one-way labelled relationships, and elements showing name, type, technology and description. Each diagram stays at one level of abstraction, and infrastructure is shown in deployment diagrams (containers placed on deployment nodes) rather than as a wall of cloud icons.
- They use Mermaid `flowchart`, styled after the c4model.com examples, rather than Mermaid's own `C4Context`/`C4Container` syntax, which is still experimental and lays out poorly on GitHub. The dynamic diagrams use Mermaid `sequenceDiagram`, one of the forms C4 allows.
- Before changing a diagram, render it locally (for example with `@mermaid-js/mermaid-cli`) to check that it parses and reads well; GitHub shows a parse error in place of a broken diagram.
