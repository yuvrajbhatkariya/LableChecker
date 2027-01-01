# LabelCompliance — Food Label Compliance Verifier

A full-stack regulatory compliance verification engine, consumer advisory mobile app, and admin analytics platform for Indian packaged foods.

Photograph any packaged food product (**3–6 views**) with the **Flutter Android/iOS app** to get:
1. A **deterministic statutory compliance verdict** audited against Indian food & packaging law (**FSSAI** & **Legal Metrology**), complete with clause-level citations, page numbers, SHA-256 provenance, and dual official/backup PDF links.
2. A strictly **separate Personal Health & Allergy Fit advisory** tailored to your dietary preference, allergens, health conditions, and custom avoid-ingredients.
3. A **downloadable, citation-linked PDF audit report** and guided authority complaint drafting (FSSAI FoSCoS, NCH 1915, Legal Metrology).

---

## Live App & Server Links

| Resource | Link |
| :--- | :--- |
| **Download Android App (APK — Google Drive)** | [**Download `app-release.apk` (21.3 MB, `arm64`)**](https://drive.google.com/file/d/168SnL9wWl1vdz1H4IP5r1Y2kDxBePrCV/view?usp=sharing) |
| **Live Backend API (Render HTTPS)** | https://lablechecker.onrender.com |
| **Web Admin Console** | https://lablechecker.onrender.com/admin *(admin login required)* |
| **Interactive API Docs (Swagger)** | https://lablechecker.onrender.com/docs |
| **Quick Web Demo UI** | https://lablechecker.onrender.com/ |
| **Database** | Neon Cloud PostgreSQL 18.7 + `pgvector 0.8.7` |

### Install the Android APK on Your Phone
1. Open the [**Google Drive APK link**](https://drive.google.com/file/d/168SnL9wWl1vdz1H4IP5r1Y2kDxBePrCV/view?usp=sharing) and download `app-release.apk`.
2. Tap the file to install. If Android prompts **"Install unknown apps"**, tap **Settings → Allow from this source** *(if Play Protect shows an unknown developer notice, tap **More details → Install anyway**)*.
3. Open **Label Compliance Scanner** and choose **Sign Up**, **Sign In**, **Continue with Google**, or **Continue as Guest**.
   > *Note:* The app connects directly to **`https://lablechecker.onrender.com`** (no laptop or Docker needed). Because the server runs on Render's free tier, the very first request after 15 minutes of inactivity may take ~30–50 seconds to wake up.

---

## Core Design Principle

> **AI assists offline ingestion, vision fact extraction, and optional advisory nuance — statutory compliance verdicts at runtime are 100% deterministic Python.**
>
> **Zero compliance logic runs on the mobile client.** The Flutter app only captures/optimizes photos, renders backend verdicts, manages offline caching, and surfaces statutory citations.

| Stage | Execution | Uses AI? | Purpose & Safety Lock |
| :--- | :--- | :--- | :--- |
| **1. PDF Parsing & Table Extraction** | Offline | Optional (Vision OCR) | Extracts structured legal hierarchy, clause numbers, page bounds, and stitched tables. Scanned pages stay locked until human review. |
| **2. Candidate Rule Drafting** | Offline | Yes (Gemini) | Converts raw clauses into structured rules locked at `status='draft'`, `is_active=False`. |
| **3. Human Promotion Gate** | Offline | No | Validates fields and evaluator schemas before promoting rules to `status='verified'`, `is_active=True`. |
| **4. Multi-View Vision Pipeline** | Online | Yes (Gemini Vision) | Runs image quality checks (resolution, blur, glare), extracts structured facts across views, deduplicates & normalizes into `LabelFacts`. |
| **5. Compliance Evaluation** | Online | **No (Pure Python)** | Deterministic evaluators (`presence`, `regex`, `enum_in`, `compare`, `table_lookup`, `forbidden_phrases`) produce reproducible verdicts and exact citations. |
| **6. Personal Health Advisory** | Online | Hybrid (Tier-1 Rules + Optional Tier-2 LLM) | Deterministic allergen, dietary, and custom-avoid rules run first; optional Tier-2 Gemini adds nuance with automatic fallback. |
| **7. Mobile App (`flutter_app`)** | Client | No | Displays Statutory Verdict and Personal Fit as **separate cards**, caches reports/PDFs offline, opens citations in-app. |

---

## System Architecture & Workflow

![Food Label Compliance Verifier — System Architecture & Workflow](docs/images/architecture-workflow.jpg)

```mermaid
flowchart LR
    subgraph Offline["I. Offline PDF Ingestion & Rule DB"]
        PDF["Statutory PDFs<br/>FSSAI Labelling 2020<br/>Advertising & Claims 2018<br/>Packaging 2018<br/>Legal Metrology 2011"]
        Parse["OCR & PDF Parser<br/>scripts/ingest_pdf.py"]
        Load["Validate & Embed<br/>scripts/load_clauses.py"]
        Draft["Draft & Human Review<br/>draft_obligations.py / review_drafts.py"]
        PDF --> Parse --> Load --> Draft
    end

    subgraph DB["Neon Cloud PostgreSQL 18.7 + pgvector"]
        Rel[("documents, clauses, obligations,<br/>users, user_health_profiles,<br/>inspections, findings, audit_logs")]
        Vec[("768-dim Clause & Rule<br/>Vector Embeddings (705 vectors)")]
    end

    Load --> Rel
    Load --> Vec
    Draft --> Rel

    subgraph Clients["Clients"]
        Mobile["Flutter App (Android / iOS)<br/>Auth & Health Onboarding • 3–6 Photos<br/>Live HUD • Offline Cache • In-App Admin"]
        WebAdmin["Web Admin Console (/admin)<br/>Analytics • User Profiles • Inspections • Audit"]
    end

    subgraph Runtime["II. Vision Pipeline & III. Dual Engine (FastAPI on Render)"]
        QGate["Quality Gate<br/>Resolution, Blur & Glare"]
        Vision["Gemini Vision Extractor<br/>Parallel Multi-View JSON"]
        Merge["Deduplication & Merge<br/>14-digit FSSAI, net_quantity"]
        Rules["Deterministic Rule Engine<br/>100% Python, zero hallucination"]
        Adv["Hybrid Advisory<br/>Tier-1 Rules + Optional Tier-2 LLM"]
        Report["Unified Report<br/>JSON + Dual Citations + PDF"]

        QGate --> Vision --> Merge
        Merge --> Rules --> Report
        Merge --> Adv --> Report
    end

    Mobile -->|"HTTPS + Bearer / X-User-Id"| QGate
    WebAdmin -->|"HTTPS + Admin Bearer"| Rel
    Rel <--> Rules
    Vec --> Rules
    Rel <--> Adv
    Report -->|"Verdict + Fit + PDF"| Mobile
```

---

## Regulatory Coverage (Live Corpus)

Verified live via `GET /api/v1/coverage` on Neon Cloud (**737 verified clauses**, **705 `pgvector` embeddings**, **32 active covered obligations**, **106 total obligations**):

| Document ID | Statutory Regulation | Verified Clauses | Covered Obligations |
| :---: | :--- | :---: | :---: |
| **6** | FSSAI Packaging Regulations, 2018 | 64 | 1 |
| **7** | FSSAI Labelling and Display Regulations, 2020 | 276 | 14 |
| **8** | Legal Metrology (Packaged Commodities) Rules, 2011 | 274 | 9 |
| **63** | FSSAI Advertising and Claims Regulations, 2018 (Compendium Version IV) | 123 | 8 |

Every finding includes:
- **Official Govt PDF link** (with `#page=N` jump where supported)
- **Google Drive Mirror Backup** (SHA-256 verified copy)
- **Smart Auto-Failover URL** (`/api/v1/documents/{doc_id}/open?page=N`)

---

## Key Features

### Backend Server (`FastAPI` on Render + `Neon PostgreSQL 18.7 / pgvector`)
- **Citation-Aware Legal PDF Ingestion** (`app/ingestion/`): Parses Chapters, Regulations, Schedules, amendment markers, symbols, and cross-page stitched tables.
- **Multi-View Vision Pipeline** (`app/vision/`): Image quality checks + parallel Gemini Vision extraction + normalized `LabelFacts` merging.
- **Deterministic Compliance Engine** (`app/rules/`): Blocks unverified OCR clauses, superseded rules, and out-of-window `valid_from`/`valid_to` dates; pairs baseline rules with `pgvector` semantic retrieval.
- **Editable Health Profile & Zero-Vision Recompute** (`app/advisory/`, `app/api/v1/profile.py`): Re-run personal health & allergy advisories on saved scans without re-calling Vision OCR.
- **Authentication** (`app/api/v1/auth.py`, `app/core/security.py`):
  - Email + password Sign Up / Sign In (salted `scrypt` hashing + HS256 bearer tokens, stdlib only)
  - **Free Google OAuth 2.0 Sign-In** (`POST /api/v1/auth/google`) verifying ID tokens with `google-auth`
  - Public `GET /api/v1/auth/config` endpoint so mobile clients auto-load the Web Client ID without manual flags
  - Guest support via persistent `X-User-Id`
- **Admin Suite** (`app/api/v1/admin.py`, `app/admin/dashboard.html`):
  - Strictly protected by `require_admin` (`role == "admin"`; `401` unauthenticated / `403` non-admin; public registration blocks self-assigning `admin`)
  - **Web Admin Console (`/admin`)**: Zero-CDN UI with inline SVG/CSS charts, 6 KPIs, 14-day scans trend, verdict breakdown, top flagged rule codes, diet/allergen/condition insights, searchable Users & Health Profiles drawer (with role & enable/disable controls), Inspections explorer (PDF links & delete), Regulatory Corpus progress bars, Audit Logs, and CSV export
- **Downloadable PDF Reports** (`app/reports/`): Pure-Python PDF builder with embedded clickable statutory citation and mirror links.

### Mobile App (`flutter_app/` — Android & iOS)
- **Regulatory Trust Design System**: Navy `#142D4E` primary, Teal `#0D9488` accent, Off-White `#F5F7FA` surface, dark camera UI `#0A0A0A` + Cyan `#22D3EE` reticle, Inter typography, light/dark mode, and icon + text verdict pills (never color alone).
- **First-Launch Auth & Health Onboarding**:
  - Opens to `/welcome` (**Sign In** | **Sign Up** | **Continue with Google** | **Continue as Guest**) on first launch or after logging out
  - **Sign Up** collects Name, Email, and Password; if the account already exists (`409`) and password matches, it **auto-logs in** seamlessly
  - Guides new users straight to **Step 2 of 2: Health & Allergy Profile** (`/profile?onboarding=true`, with **Skip** option)
  - Visible **Log Out / Exit Guest** actions directly on the **Profile** screen
- **3–6 Photo Multi-Select Capture**: Dark viewfinder with animated scan sweep, live YUV420 **Sharp / Glare / Light** HUD pills, optional steady auto-capture ring, pack-size helper (`width × height` cm for `pdp_area_cm2`), multi-select **Gallery +**, and **Files +**.
- **Dual Independent Verdict Cards**: Displays **Statutory Compliance Verdict** (`overall_status`) separately from **Personal Health & Allergy Fit** (`personal_advisory.overall_fit`), labeling physical checks (`pdp_area_cm2`, `numeral_height_mm`) as *"Requires physical measurement on pack"*.
- **In-App Admin Panel (`/admin`)**: Shown automatically on the **Profile** tab for `admin` accounts — 5 tabs (**Overview**, **Users**, **Scans**, **Logs**, **Server**).
- **Admin-Only Server Switching**: Regular users and guests are locked to **`https://lablechecker.onrender.com`**; only admins can override, test, or switch to localhost/custom servers inside **Admin Panel → Server**.
- **Offline Cache & In-App Citations**: Local JSON inspection + PDF report cache, native share sheet export, and in-app browser citation viewer (`LaunchMode.inAppBrowserView`).

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn, Pydantic |
| **Database & Vectors** | Neon Cloud PostgreSQL 18.7, `pgvector 0.8.7`, SQLAlchemy (async), Alembic |
| **Vision & Embeddings** | Google Gemini Vision, `gemini-embedding-001` (768-dim) |
| **Authentication** | Salted `scrypt` + HS256 JWT tokens (stdlib), Google OAuth 2.0 (`google-auth`) |
| **Admin Console** | Built-in zero-CDN HTML/CSS/SVG console (`/admin`) + native Flutter Admin Panel |
| **Mobile App** | Flutter (Android & iOS), Riverpod, GoRouter, Dio, `camera`, `image_picker`, `file_picker`, `google_sign_in`, `flutter_secure_storage`, `open_filex`, `share_plus`, `url_launcher` |
| **PDF & Testing** | PyMuPDF (`pymupdf`), pure-Python PDF builder, `pytest`, `flutter_test` |
| **Hosting & Infra** | Render (Docker Web Service, HTTPS), Neon Cloud, Docker Compose (local dev) |

---

## Repository Structure

```text
checker/
├── app/
│   ├── main.py                  # FastAPI entrypoint, /health, Demo UI (/), Admin Console (/admin)
│   ├── config.py                # Centralized .env settings
│   ├── admin/
│   │   └── dashboard.html       # Zero-CDN Web Admin Console UI
│   ├── core/
│   │   └── security.py          # scrypt hashing, HS256 tokens, Google ID-token verification
│   ├── api/
│   │   ├── deps.py              # Bearer/X-User-Id & require_admin dependencies
│   │   └── v1/
│   │       ├── auth.py          # /register, /login, /google, /config, /me
│   │       ├── admin.py         # /overview, /users, /inspections, /documents, /audit-logs
│   │       ├── inspections.py   # /coverage, /inspections, /inspections/{id}, /report.pdf
│   │       ├── profile.py       # /profile/options, GET/PUT/DELETE /profile
│   │       └── documents.py     # /documents, /documents/{id}/open (auto-failover)
│   ├── db/                      # Async SQLAlchemy models & session factory
│   ├── ingestion/               # PDF parsing, hierarchy tree, table stitcher, visuals
│   ├── vision/                  # Quality gate & multi-view Gemini Vision extractor
│   ├── rules/                   # Deterministic evaluators, selector, pgvector search, citations
│   ├── advisory/                # Tier-1 rules + Tier-2 hybrid LLM advisory
│   └── reports/                 # Pure-Python PDF report generator
├── docs/
│   └── images/
│       └── architecture-workflow.jpg
├── flutter_app/                 # Native Flutter client (Android + iOS)
│   ├── lib/
│   │   ├── app/                 # GoRouter routes & 5-tab navigation shell
│   │   ├── core/                # Config (default Render URL), tokens, theme, errors, image optimizer
│   │   ├── data/                # Models, API client, repositories, local cache, mock fixtures
│   │   ├── features/            # home, capture, analyzing, results, finding_detail, history,
│   │   │                        # guide, authority, profile, account, auth, settings, admin
│   │   ├── state/               # Riverpod providers & AppNotifier
│   │   └── widgets/             # Reusable cards, buttons, brand logo, status pills
│   └── test/                    # Parser, status style, error mapper, and widget tests
├── migrations/                  # Alembic migrations (head: a1c2e3f4b5d6)
├── scripts/                     # Offline ingestion, drafting, review, coverage & create_admin.py
├── tests/                       # Backend pytest suite (auth, admin, rules, API, PDF, golden tests)
├── Dockerfile                   # Production backend container (copies app, scripts, migrations)
├── docker-compose.yml           # Local PostgreSQL 16 + pgvector (optional)
├── docker-compose.prod.yml      # Production self-hosted compose stack
└── DEPLOYMENT.md                # Full Neon + Render deployment & release APK/AAB guide
```

---

## REST API Reference

| Method | Endpoint | Auth | Description |
| :---: | :--- | :---: | :--- |
| `GET` | `/health` | Public | Service health check |
| `GET` | `/api/v1/coverage` | Public | Live clause & rule coverage metrics |
| `GET` | `/api/v1/auth/config` | Public | Public Google OAuth Web Client ID & enabled flag |
| `POST` | `/api/v1/auth/register` | Public | Create account (`consumer`/`inspector`), returns bearer token |
| `POST` | `/api/v1/auth/login` | Public | Sign in with email + password |
| `POST` | `/api/v1/auth/google` | Public | Verify Google ID token & issue app bearer token |
| `GET` | `/api/v1/auth/me` | Bearer | Current signed-in user details |
| `POST` | `/api/v1/inspections` | Optional | Upload 1–6 `files` + comma-separated `views` (optional `product_name`, `product_category`, `pdp_area_cm2`) |
| `GET` | `/api/v1/inspections/{id}` | Optional | Load saved inspection (`recompute_advisory`, `use_llm_advisory`) |
| `GET` | `/api/v1/inspections/{id}/report.pdf` | Optional | Download citation-linked PDF audit report |
| `GET` | `/api/v1/profile/options` | Public | Allowed diet preferences, allergens, and health conditions |
| `GET` / `PUT` / `DELETE` | `/api/v1/profile` | Bearer or `X-User-Id` | Read, upsert, or erase consumer health profile |
| `GET` | `/api/v1/documents` | Public | List ingested statutory PDFs and verification URLs |
| `GET` | `/api/v1/documents/{doc_id}/open?page=N` | Public | Smart `302` redirect to official PDF with Drive mirror failover |
| `GET` | `/api/v1/admin/overview` | **Admin** | KPIs, 14-day trend, verdict breakdown, top flagged rules, profile insights |
| `GET` | `/api/v1/admin/users` | **Admin** | Search/filter registered users & guest health profiles |
| `GET` / `PATCH` | `/api/v1/admin/users/{user_id}` | **Admin** | Full user/health detail; update role or active status (audit-logged) |
| `GET` / `DELETE` | `/api/v1/admin/inspections` / `/{id}` | **Admin** | Inspection explorer & audit-logged deletion |
| `GET` | `/api/v1/admin/documents` | **Admin** | Corpus coverage stats per regulation |
| `GET` | `/api/v1/admin/audit-logs` | **Admin** | Immutable audit event log |

---

## Local Development

### 1. Backend (Connected to Neon or Local Docker Postgres)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

Configure `/checker/.env` *(never commit `.env`)*:
```env
DATABASE_URL=postgresql+asyncpg://USER:PASSWORD@HOST/DB?ssl=require
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
AUTH_SECRET_KEY=replace_with_a_long_random_secret
AUTH_TOKEN_TTL_HOURS=168
GOOGLE_OAUTH_CLIENT_ID=YOUR_WEB_CLIENT_ID.apps.googleusercontent.com
```

Run migrations & start the server:
```bash
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Create or promote an admin account:
```bash
python scripts/create_admin.py \
  --email admin@labelcompliance.in \
  --name "Admin" \
  --password "YourStrongPassword123!"
```

### 2. Free Google Sign-In Setup (No Billing Required)
1. In **Google Cloud Console → OAuth consent screen**: choose **External**, add test Gmail(s) under **Test users** while in Testing mode.
2. Under **Credentials → Create Credentials → OAuth client ID**, create **two clients in the same project**:
   - **Android client:** Package `in.labelcompliance.label_compliance_scanner` + SHA-1 fingerprint (`keytool -list -v -keystore ~/.android/debug.keystore -alias androiddebugkey -storepass android -keypass android`)
   - **Web application client:** paste **this Web Client ID** (not the Android ID) into `GOOGLE_OAUTH_CLIENT_ID` in `.env` / Render.
3. Restart FastAPI — the mobile app auto-fetches it from `GET /api/v1/auth/config`.

### 3. Flutter Mobile App
```bash
cd flutter_app
flutter pub get
flutter run
```
The app defaults to **`https://lablechecker.onrender.com`** automatically. Admins can temporarily switch to Emulator (`http://10.0.2.2:8000`), USB Phone (`http://127.0.0.1:8000`), or Wi-Fi LAN inside **Profile → Admin Panel → Server**.

### 4. Build Shareable Release APK (`arm64`)
```bash
cd flutter_app
flutter build apk --release \
  --target-platform android-arm64 \
  --dart-define=MOCK_API=false \
  --dart-define=API_BASE_URL=https://lablechecker.onrender.com
```
*(Output: `flutter_app/build/app/outputs/flutter-apk/app-release.apk`. `android/gradle.properties` is tuned to `-Xmx3G -XX:MaxMetaspaceSize=1G` for smooth builds on laptops.)*

---

## Testing & Verification

```bash
# Backend unit, auth, admin, rules, API & PDF tests
.venv/bin/python -m pytest -q

# Focused security tests
.venv/bin/python -m pytest tests/test_admin_api.py tests/test_auth_security.py -q

# Flutter analysis & tests
cd flutter_app
flutter analyze
flutter test
```

---

## Offline Regulatory Ingestion Scripts

| Script | Purpose |
| :--- | :--- |
| `scripts/ingest_pdf.py` | Parse statutory PDFs into structured legal hierarchy & stitched tables |
| `scripts/validate_clauses.py` | Run structure, OCR, and table quality gates |
| `scripts/load_clauses.py` | Load clauses and 768-dim `pgvector` embeddings into PostgreSQL |
| `scripts/draft_obligations.py` | Draft candidate obligations (locked at `draft`, `is_active=False`) |
| `scripts/review_drafts.py` | Human review gate to promote obligations to `verified`, `is_active=True` |
| `scripts/coverage_report.py` | Print clause coverage report per document |
| `scripts/create_admin.py` | Create or promote an admin user account |

For full production deployment notes (Render, Neon, VPS Docker Compose, release keystore signing, and security checklist), see [`DEPLOYMENT.md`](DEPLOYMENT.md).

---

## Disclaimer

This tool provides automated screening against ingested Indian regulatory texts and personalized consumer alerts. Official Gazette notifications prevail in case of discrepancy. **This is not legal or medical advice** — always verify the physical package and consult a qualified professional for medical or severe allergy decisions.
