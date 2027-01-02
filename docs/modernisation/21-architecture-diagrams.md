# 21. Architecture diagrams (C4): now, midterm and final

Status: redrawn 2026-12-31, and updated 2027-01-02 after the maintainer's notes on the printed pack (round 163), around three states (now, midterm, final), with the outside services in §1 and §7 and the five Lambda functions in the final state. The diagrams follow docs 15, 20, 23 and 24, and those docs win where they disagree. Doc 23 has the step between midterm and final, when the public function is live but admin and publishing are still on the VM. In the [C4 model](https://c4model.com) style.

## How to read these diagrams

C4 describes a system at a few levels of zoom. Each diagram stays at one level and shows one scope:

| Level | Answers | Diagrams here |
|---|---|---|
| 1. System context | Who uses Democracy Sausage, and which other systems does it depend on? | §1 now and midterm, §7 final |
| 2. Container | What are the separately running or deployed things (apps, data stores, functions), and how do they talk? | §2 now, §4 midterm, §8 final, §11 email |
| Deployment | Where does each container run (which provider, account, VM or service) in a given environment? | §3 staging while building, §5 midterm, §9 final, §10 its supporting services |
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
  - **red** (`#bf101d`): third-party services (Cloudflare, Mapbox, Mailgun or SES, Google, Sentry, Cronitor, Discord);
  - **orange** (`#ed8609`): other organisations' systems (the electoral commissions, external API users, sites that embed the map);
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
- On the container diagrams, Sentry, Cronitor and Discord are grouped into one **Monitoring** box to keep the lines readable. The system context diagrams (§1, §7) show them separately.
- Cloudflare sits in front of every request. On the container diagrams it appears on the lines as "via Cloudflare", not as a box, because C4 treats proxies and CDNs as deployment detail. The deployment diagrams (§3, §5, §9) show it in full.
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
| SQS, Lambda, EventBridge | AWS managed services: queue, functions, scheduler/event bus |
| FIFO queue | An SQS queue that hands out messages in order, one batch at a time |
| ULID | A sortable unique ID, planned for stalls after NSW |
| SES | Amazon Simple Email Service |
| Glacier IR | S3 Glacier Instant Retrieval: cheaper storage for old logs |

### The three states

| State | When | What it is | Outside view | Inside | Where it runs |
|---|---|---|---|---|---|
| **Now** | Until the NSW switchover | Everything goes through Django on the VM | §1 | §2 | in §2 |
| **Midterm** | From the switchover (30-31 January 2027), through NSW and until the VM is retired | The public site reads published files. Django on the VM handles writes, the old booth search and admin | §1 | §4 | §5 |
| **Final** | Before the next federal election | No VM. Five Lambda functions share one Django image | §7 | §8 | §9 |

**Extras:** §3 staging while the NSW work is built; §6 step-by-step flows for the midterm state; §10 what deploys and watches the final state; §11 email in the final state.

**Between midterm and final** things change one at a time, so there's no separate diagram: the database moves to the Pi, email moves to SES, then the public, admin and job functions replace the VM piece by piece. The order is in doc 24 §6, which is due to be reworked for the five functions.

---

## 1. System context diagram for Democracy Sausage, now and midterm: what's outside, and what we rely on

Scope: the whole of Democracy Sausage as two boxes, with everything outside it that calls in or that it calls out to. The same outside services are used now and in the midterm state. §7 is the same picture for the final state.

```mermaid
---
title: "System context diagram for Democracy Sausage, now and midterm"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  subgraph IN[Who and what calls in to us]
    PUB(["<b>Voters and stall holders</b><br/>[Person]"]):::person
    ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
    API_USERS("<b>External API users</b><br/>[Search polling places<br/>by name]"):::externalorg
    EMB("<b>Sites that embed our map</b>"):::externalorg
    LNK("<b>Link previews</b><br/>[Facebook, Slack, Teams<br/>and others]"):::external
    CRO("<b>Cronitor</b><br/>[Uptime checks]"):::external
    GH("<b>GitHub Actions</b><br/>[Builds and deploys]"):::external
  end

  subgraph DS[Democracy Sausage]
    WEB("<b>Public and admin sites</b><br/>[Running in the browser]"):::container
    BACK("<b>Everything behind them</b><br/>[DigitalOcean VM, and AWS]"):::container
  end

  subgraph OUT[What we call out to]
    MB("<b>Mapbox</b><br/>[Map tiles, address search]"):::external
    GA("<b>Google Analytics</b>"):::external
    SEN("<b>Sentry</b><br/>[Errors]"):::external
    LOGIN("<b>Google</b><br/>[Admin sign-in]"):::external
    GEO("<b>Google Maps</b><br/>[Finds missing polling<br/>place locations]"):::external
    MAIL("<b>Mailgun</b><br/>[Email]"):::external
    DIS("<b>Discord</b><br/>[Alerts and pings]"):::external
  end

  EC("<b>Electoral commissions</b><br/>[Polling place lists]"):::externalorg

  PUB -->|"Use the map, report stalls"| WEB
  ADM -->|"Run elections"| WEB
  EMB -->|"Show our map"| WEB
  API_USERS -->|"Search polling places by name"| BACK
  LNK -->|"Fetch map images"| BACK
  CRO -->|"Checks we're up"| BACK
  GH -.->|"Deploys"| BACK
  WEB -->|"Read and write"| BACK
  WEB -->|"Tiles, addresses"| MB
  WEB -.->|"Visits"| GA
  WEB -.->|"Browser errors"| SEN
  BACK -.->|"Server errors"| SEN
  BACK -->|"Checks who's signing in"| LOGIN
  BACK -->|"Looks up addresses<br/>during a load"| GEO
  BACK -.->|"Sends emails"| MAIL
  MAIL -.->|"Delivery events"| BACK
  BACK -.->|"Posts messages"| DIS
  EC -->|"Files we download<br/>and load by hand"| ADM

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  style IN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style OUT fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

**If one of these goes down:** with Mapbox down, the base map and address search stop, while polling place data still loads. With Google down, admins can't start a new session. With Mailgun down, emails stop. Sentry, Cronitor, Discord and Google Analytics going down doesn't affect voters. **Cloudflare is in front of every request**, so if it's down, so are we. Hosting: Cloudflare, a DigitalOcean VM, and AWS (the database now; the public files too from the midterm state).

Google Fonts, which both sites also load, is left out.

---

## 2. Container diagram for Democracy Sausage, now (December 2026)

Scope: inside Democracy Sausage as it runs now. Everything public goes through Django on one DigitalOcean VM. Cloudflare is in front of every request (shown as "via Cloudflare" on the lines; it's drawn as infrastructure in the deployment diagrams) but caches almost nothing, because it doesn't cache JSON or HTML by default. So nginx and memcached absorb the load.

```mermaid
---
title: "Container diagram for Democracy Sausage, now (December 2026)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP("<b>Third parties</b><br/>[External API users,<br/>link previews]"):::externalorg

  subgraph DS[Democracy Sausage]
    WEB("<b>Public site</b><br/>[Container: React SPA]<br/><br/>Map, search, stall forms"):::container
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
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Staging today is the same stack on a Raspberry Pi, reached through Cloudflare Tunnel at `staging.` hostnames.

---

## 3. Extra: deployment diagram for Democracy Sausage, staging while building (7 December 2026 to the switchover)

Scope: the staging environment. Production stays exactly as in §2 until the switchover: nothing is promoted to `production` until then, apart from cherry-picked hotfixes (round 157). The new stack is built and tested here first, in Democracy Sausage's AWS account, in Sydney, behind Cloudflare Access.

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

  subgraph AWSN[AWS: Democracy Sausage's account, ap-southeast-2]
    CFD("<b>CloudFront distribution: staging</b><br/>[CDN + CloudFront Function]<br/><i>★ changed in this stage</i>"):::changed
    subgraph S3N[Amazon S3]
      S3S[("<b>Site bucket</b><br/>[S3]<br/><br/>Public site build<br/><i>★ changed in this stage</i>")]:::changed
      S3L[("<b>Log bucket</b><br/>[S3]<br/><br/>Logpush, kept forever<br/><i>★ changed in this stage</i>")]:::changed
      S3D[("<b>Data bucket</b><br/>[S3]<br/><br/>Published versions,<br/>map images<br/><i>★ changed in this stage</i>")]:::changed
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

## 4. Container diagram for Democracy Sausage, midterm (from the NSW switchover, 30-31 January 2027)

Scope: inside Democracy Sausage during NSW. Cloudflare is in front of every request, shown as "via Cloudflare" on the lines and as infrastructure in §5. The site's reads come from published static files and never touch Django. Two addresses on the public site still go to Django, passed on by CloudFront: the old booth search (`search/`), so external API users don't break (doc 24 §9 Q14), and the opt-out links in emails (round 163). Both are in PR #4797, not merged yet. Writes go straight from the site to Django through `backend.democracysausage.org`. Admin still goes straight to the VM. Memcached is gone (A25).

```mermaid
---
title: "Container diagram for Democracy Sausage, midterm (NSW 2027)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  PUB(["<b>Member of the public</b><br/>[Person]"]):::person
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
  TP("<b>Third parties</b><br/>[External API users,<br/>link previews]"):::externalorg

  subgraph DS[Democracy Sausage]
    WEB("<b>Public site</b><br/>[Container: React SPA]<br/><br/>Reads published files;<br/>posts writes cross-origin<br/><i>★ changed in this stage</i>"):::changed
    EDGE("<b>Edge</b><br/>[Container: CloudFront + CloudFront Function]<br/><br/>Rejects requests without the secret header;<br/>maps old map image addresses<br/>and page addresses to files<br/><i>★ changed in this stage</i>"):::changed
    FILES[("<b>Published files</b><br/>[Container: S3]<br/><br/>Site build, versioned election<br/>data, map images<br/><i>★ changed in this stage</i>")]:::changed
    ADMUI("<b>Admin site</b><br/>[Container: React SPA]"):::container
    NG("<b>Web server</b><br/>[Container: nginx]<br/><br/>Admin, plus a backend. block:<br/>stall, opt-out, health and<br/>old search routes only<br/><i>★ changed in this stage</i>"):::changed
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
  ADM -->|"Runs elections"| ADMUI
  WEB -->|"Reads files<br/>[via Cloudflare]"| EDGE
  TP -->|"Search by name,<br/>map images<br/>[via Cloudflare]"| EDGE
  EDGE -->|"Reads objects<br/>[S3 API, OAC]"| FILES
  EDGE -->|"Opt-out links and<br/>old booth search only<br/>[HTTPS, backend.]"| NG
  WEB -->|"Submits and edits stalls<br/>[HTTPS via Cloudflare, backend.]"| NG
  ADMUI -->|"Calls the admin API<br/>[HTTPS via Cloudflare]"| NG
  NG -->|"Proxies allowed routes<br/>[HTTP]"| API
  API -->|"Reads and writes<br/>[SQL]"| DB
  API -.->|"Enqueues publish after commit<br/>[Redis protocol]"| Q
  Q -.->|"Delivers jobs<br/>[Redis protocol]"| W
  W -->|"SQL"| DB
  W -.->|"Writes files<br/>and images"| FILES
  CF -.->|"Pushes request logs<br/>[Logpush]"| LOGS
  WEB -->|"Loads tiles, searches addresses<br/>[HTTPS]"| MB
  API -.->|"Sends emails<br/>[HTTPS API]"| MG
  MG -.->|"Delivery events<br/>[admin host]"| NG
  WEB -.->|"Reports errors<br/>[HTTPS]"| MON
  API -.->|"Errors; new-stall<br/>messages to Discord"| MON
  W -.->|"Map image<br/>alarm"| MON
  W -.->|"Screenshots of<br/>the map"| EDGE
  MON -.->|"Checks elections.json<br/>and a map image"| EDGE
  MON -.->|"Checks health<br/>[backend.]"| NG

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

If Django or Postgres is down in this stage, the map and every published read keep working, at the last published version. Submissions, edits, opt-outs, admin and the old booth search fail until it's back (doc 15 §1). The stall forms then offer to send the details by email instead (PR #4808, not merged yet).

---

## 5. Deployment diagram for Democracy Sausage, production, midterm

Scope: the production environment from the switchover. This maps the containers in §4 onto the infrastructure they run on, across three providers. Staging (§3) has the same shape, with the Pi in place of the DigitalOcean VM and EC2.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, production, midterm (NSW 2027)"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart TB
  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    H1("<b>democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Cache rule: follow origin headers;<br/>transform rule: secret header"):::node
    H2("<b>backend.democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Rate-limit rule"):::node
    H3("<b>admin.democracysausage.org</b><br/>[Proxied hostname]"):::node
    LP("<b>Logpush job</b><br/>[HTTP requests dataset]"):::node
  end

  subgraph AWSN[AWS: Democracy Sausage's account, ap-southeast-2, managed by Terraform]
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

  subgraph AWSOLD[AWS: a separate account]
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
  EDGE -->|"Opt-out links,<br/>old booth search<br/>[HTTPS]"| H2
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

## 6. Dynamic diagrams for Democracy Sausage, midterm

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
  NG->>API: Proxies (only stall, opt-out, health and old search routes on backend.)
  API->>DB: Saves the pending stall
  API-)MG: Sends the confirmation email (links to the booth URL)
  API-->>P: Success response
  Note over P,DB: The stall appears on the map only after an admin approves it, which triggers 6.1.
```

### 6.3 The VM is down during NSW

This is the reason for the NSW design: if the DigitalOcean VM (or Postgres) fails, reads carry on from S3 and only writes, admin and the old booth search stop.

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
  T->>CF: GET a map image, for a link preview
  CF->>E: Forwards
  E-->>T: Map images, at the last published version
  P->>CF: POST /api/0.1/stalls/ (backend.)
  CF-xVM: Can't connect
  CF-->>P: 5xx, so the form offers to email the details instead
  P-)SE: Reports the failed submission
  CR->>CF: Checks elections.json and a map image
  CF-->>CR: Both still served from S3, so they pass
  CR->>CF: Checks /api/0.1/health/ (backend.)
  CF-xVM: Can't connect
  CF-->>CR: 5xx, so the health check fails
  CR-)DC: Alerts the maintainers
  Note over P,DC: Admin, submissions and the old booth search stay down until the VM is back. Nothing new is published, so the map stays at the last version.
```

Both S3-served Cronitor checks keep passing during a VM outage, and the map image alarm runs on the VM itself. So a third Cronitor check hits a health route on `backend.` that touches the database, and alerts Discord within about 5 minutes (doc 20 §10 question 9, D13 and A23).

---

## 7. System context diagram for Democracy Sausage, final: what's outside, and what we rely on

Scope: §1's picture for the final state. **What changes:** Amazon SES replaces Mailgun, Cloudflare Turnstile is added to stop bots, Mapbox also supplies the background for our own map images, and DigitalOcean is gone.

```mermaid
---
title: "System context diagram for Democracy Sausage, final"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  subgraph IN[Who and what calls in to us]
    PUB(["<b>Voters and stall holders</b><br/>[Person]"]):::person
    ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person
    API_USERS("<b>External API users</b><br/>[Search polling places<br/>by name]"):::externalorg
    EMB("<b>Sites that embed our map</b>"):::externalorg
    LNK("<b>Link previews</b><br/>[Facebook, Slack, Teams<br/>and others]"):::external
    CRO("<b>Cronitor</b><br/>[Uptime checks]"):::external
    GH("<b>GitHub Actions</b><br/>[Builds and deploys]"):::external
  end

  subgraph DS[Democracy Sausage]
    WEB("<b>Public and admin sites</b><br/>[Running in the browser]"):::container
    BACK("<b>Everything behind them</b><br/>[AWS, and the maintainer's Pi]"):::container
  end

  subgraph OUT[What we call out to]
    MB("<b>Mapbox</b><br/>[Map tiles, address search, map image backgrounds]"):::external
    GA("<b>Google Analytics</b>"):::external
    TUR("<b>Cloudflare Turnstile</b><br/>[Blocks bots submitting stalls]"):::external
    SEN("<b>Sentry</b><br/>[Errors]"):::external
    LOGIN("<b>Google</b><br/>[Admin sign-in]"):::external
    GEO("<b>Google Maps</b><br/>[Finds missing polling<br/>place locations]"):::external
    MAIL("<b>Amazon SES</b><br/>[Email]"):::external
    DIS("<b>Discord</b><br/>[Alerts and pings]"):::external
  end

  EC("<b>Electoral commissions</b><br/>[Polling place lists]"):::externalorg

  PUB -->|"Use the map, report stalls"| WEB
  ADM -->|"Run elections"| WEB
  EMB -->|"Show our map"| WEB
  API_USERS -->|"Search polling places by name"| BACK
  LNK -->|"Fetch map images"| BACK
  CRO -->|"Checks we're up"| BACK
  GH -.->|"Deploys"| BACK
  WEB -->|"Read and write"| BACK
  WEB -->|"Tiles, addresses"| MB
  WEB -.->|"Visits"| GA
  WEB -->|"Bot challenge"| TUR
  BACK -->|"Checks the result"| TUR
  BACK -->|"Map image backgrounds"| MB
  WEB -.->|"Browser errors"| SEN
  BACK -.->|"Server errors"| SEN
  BACK -->|"Checks who's signing in"| LOGIN
  BACK -->|"Looks up addresses<br/>during a load"| GEO
  BACK -.->|"Sends emails"| MAIL
  MAIL -.->|"Delivery events"| BACK
  BACK -.->|"Posts messages"| DIS
  EC -->|"Files we download<br/>and load by hand"| ADM

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  style IN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style OUT fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

| Outside service | Who calls whom | Works over IPv6? |
|---|---|---|
| Google sign-in, Google Maps, Sentry, Turnstile | We call them | Yes, so Django can call them from the private network |
| Discord | We call it | No, so messages go through EventBridge |
| Mapbox | Browsers call it; the map images function calls it | No, so map images run outside the private network |
| Amazon SES | We call it, and it sends delivery events back | Yes |
| Cronitor, external API users, link previews, embeds | They call us | Doesn't matter: they reach us through Cloudflare |

"Yes" means the service publishes IPv6 addresses (DNS checked 23 and 31 December 2026). Real connections are tested in doc 24's step 0.

---

## 8. Container diagram for Democracy Sausage, final (before the next federal election)

Scope: inside Democracy Sausage once the VM is retired. **Five Lambda functions run one Django image**, each with its own entry point and permissions (doc 24 §9 Q12): public, admin, jobs, long jobs and map images. Long jobs are separate because a load can take many minutes, while an ordinary job should give up after one (round 163). New stalls go straight on the queue without touching the database, so people can still submit when it's down.

```mermaid
---
title: "Container diagram for Democracy Sausage, final"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  PUB(["<b>Voters and stall holders</b><br/>[Person]"]):::person
  TP("<b>Third parties</b><br/>[External API users,<br/>link previews]"):::externalorg
  ADM(["<b>Maintainer and admins</b><br/>[Person]"]):::person

  subgraph DS[Democracy Sausage: all in AWS, except the Pi]
    WEB("<b>Public site</b><br/>[Container: React SPA on S3 + CloudFront]"):::container
    ADMUI("<b>Admin site</b><br/>[Container: React SPA on S3 + CloudFront]<br/><i>★ changed in this stage</i>"):::changed
    FILES[("<b>Published files</b><br/>[Container: S3]<br/><br/>Map data, map images")]:::container
    PF("<b>Public function</b><br/>[Container: Django in Lambda]<br/><br/>New stalls, edits, opt-outs,<br/>old booth search<br/><i>★ changed in this stage</i>"):::changed
    AF("<b>Admin function</b><br/>[Container: Django in Lambda]<br/><br/>Everything the admin site does<br/><i>★ changed in this stage</i>"):::changed
    Q[("<b>New stall queue</b><br/>[Container: SQS]<br/><br/>With a dead-letter queue<br/><i>★ changed in this stage</i>")]:::changed
    PQ[("<b>Publish queue</b><br/>[Container: SQS FIFO]<br/><br/>One publish at a time<br/><i>★ changed in this stage</i>")]:::changed
    JF("<b>Jobs function</b><br/>[Container: Django in Lambda,<br/>1 minute at most]<br/><br/>Saves queued stalls, publishes,<br/>reminder emails<br/><i>★ changed in this stage</i>"):::changed
    LJ("<b>Long jobs function</b><br/>[Container: Django in Lambda,<br/>30 minutes at most, no retries]<br/><br/>Loads polling places,<br/>migrations<br/><i>★ changed in this stage</i>"):::changed
    IMG("<b>Map images function</b><br/>[Container: Lambda, same image]<br/><br/>Draws each election's share image<br/>on a Mapbox background, and saves<br/>it to S3. Replaces Selenium<br/><i>★ changed in this stage</i>"):::changed
    DB[("<b>Database</b><br/>[Container: Postgres]<br/><br/>RDS in elections,<br/>the Pi between them<br/><i>★ changed in this stage</i>")]:::changed
    EVB("<b>EventBridge</b><br/>[Container: schedules and rules]<br/><i>★ changed in this stage</i>"):::changed
  end

  DIS("<b>Discord</b><br/>[Alerts]"):::external

  PUB -->|"Views the map,<br/>reports stalls"| WEB
  ADM -->|"Runs elections"| ADMUI
  TP -->|"Map data,<br/>images"| FILES
  TP -->|"Old booth<br/>search"| PF
  WEB -->|"Reads"| FILES
  WEB -->|"Submits, edits,<br/>opts out"| PF
  ADMUI -->|"Admin API"| AF
  PF -.->|"Queues new stalls"| Q
  PF -->|"Edits, opt-outs<br/>[SQL]"| DB
  PF -->|"Reads, for<br/>booth search"| FILES
  AF -->|"Reads and writes<br/>[SQL]"| DB
  AF -.->|"Asks for<br/>a publish"| PQ
  AF -.->|"Starts a load"| LJ
  Q -.->|"Starts"| JF
  PQ -.->|"Starts"| JF
  EVB -.->|"Starts on schedule"| JF
  LJ -->|"Reads and writes<br/>[SQL]"| DB
  LJ -.->|"Asks for<br/>a publish"| PQ
  LJ -.->|"Reports a load<br/>that was cut off"| JF
  JF -->|"Reads and writes<br/>[SQL]"| DB
  JF -.->|"Publishes"| FILES
  JF -..->|"Asks for images"| IMG
  IMG -.->|"Writes images"| FILES
  JF -.->|"Pings"| EVB
  EVB -.->|"Posts"| DIS

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef changed fill:#fff4cc,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  classDef externalorg fill:#fff,stroke:#ed8609,stroke-width:3px,color:#ed8609
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

Every web request goes through Cloudflare. The public function never opens the database for a new stall or a search (doc 23). The admin function starts a load directly, and a load that fails isn't run again by itself. Migrations are started by the release workflow (§10). Emails, which the public, admin and jobs functions all send, are in §11.

**No copies are kept warm**, before an election or between them, so the first request after a quiet spell is slow. Provisioned concurrency is added only if performance turns out really poor (doc 24 §9 Q13).

**When the database comes back after an outage,** stalls waiting on the queue appear within a few minutes (doc 23 C15).

**What goes away by this stage:** the DigitalOcean VM, nginx, Redis, RQ and rq-dashboard, Selenium and Firefox, cron, Mailgun, and `backend.`. The old style of edit and opt-out links goes too, at least 30 days after the last election's emails (round 163).

---

## 9. Deployment diagram for Democracy Sausage, production, final

Scope: the production environment once doc 24's step 3c is done. This maps the containers in §8 onto the infrastructure they run on. Staging has the same shape in its own stack, with its database on the Pi all year.

```mermaid
---
title: "Deployment diagram for Democracy Sausage, production, final"
---
%%{init: {'themeVariables': {'edgeLabelBackground':'#ffffff','fontFamily':'Arial','fontSize':'18px'},'themeCSS':'.flowchartTitleText { font-size: 28px; font-weight: bold; fill: #222; }'}}%%
flowchart LR
  subgraph CFN[Cloudflare: democracysausage.org zone, Free plan]
    H1("<b>democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Cache, rate limit,<br/>secret header"):::node
    H3("<b>admin.democracysausage.org</b><br/>[Proxied hostname]<br/><br/>Secret header"):::node
  end

  subgraph AWSN[AWS: Democracy Sausage's account, ap-southeast-2, managed by Terraform]
    CF1("<b>Public edge</b><br/>[CloudFront]"):::container
    CF2("<b>Admin edge</b><br/>[CloudFront]"):::container
    subgraph S3N[Amazon S3]
      DATA[("<b>Data bucket</b><br/>Published files,<br/>map images")]:::container
      SITE[("<b>Site bucket</b><br/>Public site")]:::container
      ASITE[("<b>Admin site bucket</b>")]:::container
    end
    subgraph OUT[Outside the VPC, to reach Mapbox]
      IMG("<b>Map images function</b><br/>[Lambda, same image]"):::container
    end
    Q[("<b>New stall queue</b><br/>[SQS, with a<br/>dead-letter queue]")]:::container
    PQ[("<b>Publish queue</b><br/>[SQS FIFO]")]:::container
    EVB("<b>EventBridge</b><br/>[Rules, schedules,<br/>API destinations]"):::container
    subgraph VPC[Private network, VPC: no NAT gateway, outbound over IPv6 only]
      PF("<b>Public function</b><br/>[Django in Lambda]"):::container
      AF("<b>Admin function</b><br/>[Django in Lambda]"):::container
      JF("<b>Jobs function</b><br/>[Django in Lambda]"):::container
      LJ("<b>Long jobs function</b><br/>[Django in Lambda]"):::container
      DBS("<b>Database address</b><br/>[A setting: which database is live]"):::node
      RDS[("<b>Database, in elections</b><br/>[RDS Postgres, db.t4g.small]<br/><br/>Created before each election,<br/>destroyed after")]:::container
    end
  end

  subgraph HOME[Maintainer's home: Raspberry Pi]
    PI[("<b>Database, between elections</b><br/>[Postgres in Docker]<br/><br/>Open only to an allowlist<br/>(the VPC's IPv6 range),<br/>with TLS")]:::container
  end

  CF1 -->|"Reads"| DATA
  CF1 -->|"Reads"| SITE
  H1 -->|"Forwards cache misses<br/>[HTTPS]"| CF1
  H3 -->|"Forwards<br/>[HTTPS]"| CF2
  CF1 -->|"Stalls, edits, opt-outs, search<br/>[function URL]"| PF
  CF2 -->|"Reads"| ASITE
  CF2 -->|"Admin API<br/>[function URL]"| AF
  PF -.->|"Queues new stalls"| Q
  AF -.->|"Asks for<br/>a publish"| PQ
  AF -.->|"Starts loads<br/>[Lambda API over IPv6]"| LJ
  LJ -.->|"Asks for<br/>a publish"| PQ
  Q -.->|"Starts"| JF
  PQ -.->|"Starts"| JF
  EVB -.->|"Schedules"| JF
  PF --> DBS
  AF --> DBS
  JF --> DBS
  LJ --> DBS
  DBS -->|"In elections<br/>[SQL inside the VPC]"| RDS
  DBS -->|"Between elections<br/>[SQL over IPv6, TLS]"| PI
  JF -.->|"Writes files<br/>[S3 gateway endpoint]"| DATA
  JF -.->|"Asks for images<br/>[Lambda API over IPv6]"| IMG
  IMG -.->|"Writes images"| DATA
  JF -.->|"Pings<br/>[over IPv6]"| EVB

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

**The rule for what goes in the private network:** code that talks to the database. The map images function doesn't, and Mapbox has no IPv6 addresses, so it stays outside.

**Only one database is live at a time:** RDS during elections, the Pi between them (doc 24 DB5-DB9).

**Left out to keep it readable** (the supporting services are in §10, email in §11): Amazon SES, Discord, Cloudflare Logpush to the log bucket, SES's events coming back through EventBridge to the admin API (EM3), CloudWatch logs and alarms, Sentry and Cronitor, the secrets in SSM Parameter Store, the images in ECR, and GitHub Actions, which deploys all of it through OIDC roles.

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
    IM("<b>Code deploy</b><br/>Builds the image, then<br/>runs migrations"):::node
    SD("<b>Site deploy</b><br/>Public and admin sites"):::node
  end

  subgraph AWSN[AWS]
    ECR[("<b>ECR</b><br/>Container images")]:::node
    LAM("<b>Lambda functions</b><br/>[Public, admin, jobs, long jobs,<br/>map images: one image]"):::container
    SITES("<b>Public and admin sites</b><br/>[S3 + CloudFront]"):::container
    SSM[("<b>SSM Parameter Store</b><br/>Secrets")]:::node
    CW("<b>CloudWatch</b><br/>Function logs, queue numbers,<br/>two stall queue alarms"):::node
    EVB("<b>EventBridge</b><br/>Sends to Discord"):::node
    LOGS[("<b>Log bucket</b><br/>[S3]<br/><br/>Every web request")]:::node
    BUD("<b>Budget and cost alerts</b><br/>Managed by Terraform"):::node
  end

  CF("<b>Cloudflare</b><br/>[In front of every request]"):::node
  CRON("<b>Cronitor</b><br/>[Uptime checks]"):::external
  SEN("<b>Sentry</b><br/>[Errors]"):::external
  DIS("<b>Discord</b><br/>[Phone alerts]"):::external
  OPS("<b>Ops dashboard</b><br/>[On the maintainer's laptop]<br/><br/>Everything in one place"):::container
  ME(["<b>Maintainer</b>"]):::person

  TF -.->|"Creates and changes"| AWSN
  IM -.->|"Pushes images"| ECR
  ECR -.->|"Runs from"| LAM
  IM -->|"Starts migrations and waits;<br/>a failure stops the release"| LAM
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
  OPS -->|"Reads stalls waiting, failed<br/>stalls and active alarms<br/>[read-only AWS login]"| CW
  ME -->|"Watches"| OPS

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style GH fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  style AWSN fill:none,stroke:#444444,stroke-width:2px,stroke-dasharray:2 4,color:#444444
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

**The two alarms** are for stalls: one that couldn't be saved, and one that has waited too long (doc 24 SM5). The ops dashboard shows the same things, with how many stalls are waiting.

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
    FN("<b>Public function</b><br/>[Django in Lambda]<br/><br/>Sends: we got your stall,<br/>we got your edit"):::container
    DJ("<b>Admin and jobs functions</b><br/>[Django in Lambda]<br/><br/>Send: stall approved,<br/>reminders to admins"):::container
    WEB("<b>Public site</b><br/>Edit and opt-out pages"):::container
    DB[("<b>Database</b><br/>Stalls, and every email<br/>event, kept forever")]:::container
    EV1("<b>EventBridge</b><br/>Email events to Django:<br/>sent, delivered, opened,<br/>bounced, complained"):::container
  end

  SES("<b>Amazon SES</b><br/>[Keeps a searchable copy<br/>of events for 30 days]"):::external

  FN -.->|"1. Sends"| SES
  DJ -.->|"1. Sends"| SES
  SES -.->|"2. Delivers"| SUB
  SES -.->|"2. Delivers"| ADM
  SES -.->|"3. Events"| EV1
  EV1 -.->|"4. Posts each event<br/>[HTTPS, admin host]"| DJ
  DJ -->|"5. Saves"| DB
  SUB -->|"Clicks a link<br/>in the email"| WEB
  WEB -->|"Sends the edit or opt-out<br/>[HTTPS]"| FN
  FN -->|"Saves"| DB

  classDef person fill:#fff,stroke:#297e06,stroke-width:3px,color:#297e06
  classDef container fill:#fff,stroke:#1168bd,stroke-width:3px,color:#1168bd
  classDef node fill:#fff,stroke:#444444,stroke-width:2px,color:#444444
  classDef external fill:#fff,stroke:#bf101d,stroke-width:3px,color:#bf101d
  style DS fill:none,stroke:#1168bd,stroke-width:2px,color:#1168bd
  linkStyle default stroke:#444444,stroke-width:1.5px,color:#444444
```

The confirmation email carries an edit link only. Alarms on bounces and complaints come later (doc 24 SM7). If Django or the database is down for over 24 hours, step 4's events are lost, which is accepted (doc 24 EM3).

---

## What changes between the three states

| | Now | Midterm | Final |
|---|---|---|---|
| Map and other public reads | Django, memcached | **Files on S3** | Files on S3 |
| New stalls | Django on the VM | Django on the VM | **Public function, then a queue, then the jobs function** |
| Edits and opt-outs | Django on the VM | Django on the VM | **Public function** |
| Old booth search (external API users) | Django on the VM | Django on the VM | **Public function, from the published files** |
| Other old lookups (`lookup/`, `nearby/`, `stall_lookup/`) | Django on the VM | **Retired** | Retired |
| Admin | VM | VM | **Admin function + S3** |
| Publishing and reminder emails | VM | VM (publishes to S3) | **Jobs function** |
| Loads and migrations | VM | VM | **Long jobs function** |
| Map images | Selenium | Selenium | **Map images function** |
| Database | AWS EC2 | EC2, then **the Pi after NSW** | **RDS in elections, the Pi between them** |
| Email | Mailgun | Mailgun, then **SES after NSW** | SES |
| Request logs | nginx on the VM | **Cloudflare Logpush to S3** | Logpush |
| Infrastructure | By hand | **Terraform for the new pieces** | Terraform |
| If the VM is down | Everything stops | **The map still works.** Submissions, edits, the old search and admin stop | No VM |
| If the database is down | Most things stop | The map still works. Submissions, edits, the old search and admin stop | The map, **new stalls and the old search** still work. Edits, opt-outs and admin stop |

## How these were drawn

- Each diagram was checked against the C4 [notation guidance](https://c4model.com/diagrams/notation) and the [diagram review checklist](https://c4model.com/diagrams/checklist), and infrastructure follows Simon Brown's advice to [favour deployment diagrams over infrastructure diagrams](https://dev.to/simonbrown/cloud-architecture-diagrams-3pbm).
- The style follows the C4 model's notation guidance: every diagram has a title stating its type and scope, a key, one-way labelled relationships, and elements showing name, type, technology and description. Each diagram stays at one level of abstraction, and infrastructure is shown in deployment diagrams (containers placed on deployment nodes) rather than as a wall of cloud icons.
- They use Mermaid `flowchart`, styled after the c4model.com examples, rather than Mermaid's own `C4Context`/`C4Container` syntax, which is still experimental and lays out poorly on GitHub. The dynamic diagrams use Mermaid `sequenceDiagram`, one of the forms C4 allows.
- Before changing a diagram, render it locally (for example with `@mermaid-js/mermaid-cli`) to check that it parses and reads well; GitHub shows a parse error in place of a broken diagram.
