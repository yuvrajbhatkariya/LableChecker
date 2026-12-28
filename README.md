# LabelCompliance — Food Label Compliance Verifier

A full-stack regulatory compliance verification engine and personalized consumer advisory platform for Indian packaged foods.

Photograph a packaged product (3–6 views) in the **Flutter mobile app** (or built-in web demo UI) to receive:
1. A **deterministic statutory compliance verdict** audited against Indian food and packaging law (**FSSAI** & **Legal Metrology**), complete with clause-level citations, page numbers, SHA-256 provenance, and dual official/backup PDF links.
2. A strictly **separate Personal Health & Allergy Fit advisory** tailored to each user's dietary preference, allergens, health conditions, and custom avoid-ingredients.
3. A **downloadable, citation-linked PDF audit report** and authority complaint drafting workflow (FSSAI FoSCoS, NCH 1915, Legal Metrology).

---

## Core Architecture Principle

> **AI assists offline ingestion, vision fact extraction, and optional advisory nuance — statutory compliance verdicts at runtime are 100% deterministic Python.**
>
> **Zero compliance logic runs on the mobile client.** The Flutter app only captures/optimizes photos, renders backend verdicts, manages offline caching, and surfaces exact statutory citations.

| Layer / Stage | Execution | Uses AI? | Responsibility & Safety Guarantee |
| :--- | :--- | :--- | :--- |
| **1. Statutory PDF Parsing** | Offline | Optional (OCR fallback) | Extracts hierarchical sections, clause numbers, page bounds, and stitched tables from Gazette/Compendium PDFs. |
| **2. Candidate Rule Drafting** | Offline | Yes (Gemini) | Drafts structured obligations locked at `status='draft'`, `is_active=False` until reviewed. |
| **3. Human Promotion Gate** | Offline | No | Validates fields and evaluator schemas before promoting rules to `status='verified'`, `is_active=True`. |
| **4. Multi-View Vision Pipeline** | Online | Yes (Gemini Vision) | Runs image quality checks (resolution, blur, glare), extracts structured facts per photo, deduplicates & normalizes into `LabelFacts`. |
| **5. Statutory Rule Engine** | Online | **No (Pure Python)** | Evaluates active verified obligations deterministically (`COMPLIANT`, `NON_COMPLIANT`, `NEEDS_REVIEW`, `NOT_APPLICABLE`) with exact citations. |
| **6. Personal Health Advisory** | Online | Hybrid (Tier-1 Rules + Optional Tier-2 LLM) | Deterministic allergen, diet, and custom-avoid rules run first; optional Tier-2 Gemini adds nuanced guidance with safe fallback. |
| **7. Mobile App (`flutter_app`)** | Client | No | Renders Statutory Verdict and Personal Fit as **separate cards**, caches reports/PDFs offline, opens citations in-app. |

---

## System Architecture & Workflow Diagram

![Food Label Compliance Verifier — System Architecture & Workflow](docs/images/architecture-workflow.jpg)

### End-to-End Request & Data Flow (Mermaid)

```mermaid
flowchart LR
    subgraph Offline["I. Offline PDF Ingestion & Rule DB"]
        PDF["Statutory PDFs<br/>FSSAI Labelling 2020<br/>Advertising & Claims 2018<br/>Packaging 2018<br/>Legal Metrology 2011"]
        Parse["OCR & PDF Parser<br/>scripts/ingest_pdf.py"]
        Load["Validate & Embed<br/>scripts/load_clauses.py"]
        Draft["Draft & Human Review<br/>draft_obligations.py / review_drafts.py"]
        PDF --> Parse --> Load --> Draft
    end

    subgraph DB["PostgreSQL 16 + pgvector"]
        Rel[("documents, clauses,<br/>obligations, users,<br/>inspections, findings,<br/>user_health_profiles")]
        Vec[("768-dim Clause & Rule<br/>Vector Embeddings")]
    end

    Load --> Rel
    Load --> Vec
    Draft --> Rel

    subgraph Client["Mobile & Web Clients"]
        Flutter["Flutter App (Android / iOS)<br/>Camera + Live HUD • Multi-select Gallery/Files<br/>3–6 Photos • Offline Cache • Email/Google Auth"]
    end

    subgraph Runtime["II. Runtime Vision & III. Dual Evaluation Engine (FastAPI)"]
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

    Flutter -->|"POST /api/v1/inspections"| QGate
    Rel <--> Rules
    Vec --> Rules
    Rel <--> Adv
    Report -->|"Verdict + Fit + PDF"| Flutter
```

---

## Regulatory Coverage (Ingested Corpus)

Live verification via `GET /api/v1/coverage` currently covers **4 core Indian regulatory documents** (**737 verified clauses**, **32 active deterministic obligations**):

| Document ID | Statutory Regulation | Verified Clauses | Covered Obligations |
| :---: | :--- | :---: | :---: |
| **6** | FSSAI Packaging Regulations, 2018 | 64 | 1 |
| **7** | FSSAI Labelling and Display Regulations, 2020 | 276 | 14 |
| **8** | Legal Metrology (Packaged Commodities) Rules, 2011 | 274 | 9 |
| **63** | FSSAI Advertising and Claims Regulations, 2018 (Compendium Version IV) | 123 | 8 |

Every finding links to:
- **Official Govt PDF** (with `#page=N` jump where supported)
- **Google Drive Mirror Backup** (SHA-256 verified copy)
- **Smart Auto-Failover Endpoint** (`/api/v1/documents/{doc_id}/open?page=N`)

---

## Key Features

### Backend (`FastAPI` + `PostgreSQL 16` + `pgvector`)
- **Citation-Aware Legal PDF Ingestion** (`app/ingestion/`): Handles Chapters, Regulations, Schedules, amendment markers, figure extraction, and cross-page stitched tables.
- **Multi-View Vision Pipeline** (`app/vision/`): Quality gate + parallel Gemini Vision extraction + priority merging and unit normalization (`LabelFacts`).
- **Deterministic Compliance Engine** (`app/rules/`): Strict safety locks (ignores unverified OCR clauses, superseded rules, and out-of-window `valid_from`/`valid_to` dates) with two-stage baseline + `pgvector` semantic rule selection.
- **Editable Health Profile & Zero-Vision Recompute** (`app/advisory/`, `app/api/v1/profile.py`): Update allergens, diet, health conditions, or custom avoid-lists and recompute personal fit on saved scans without re-running Vision OCR.
- **Authentication** (`app/api/v1/auth.py`, `app/core/security.py`):
  - Email + password Sign Up / Sign In (salted `scrypt` hashing + HS256 bearer tokens, Python stdlib only)
  - **Free Google OAuth 2.0 Sign-In** (`POST /api/v1/auth/google`) verifying Google ID tokens via `google-auth`
  - Public auth config endpoint (`GET /api/v1/auth/config`) so the mobile client auto-loads the Web Client ID without manual flags
  - Backward-compatible guest access via `X-User-Id`
- **PDF Report Export**: Pure-Python PDF report builder (`/api/v1/inspections/{id}/report.pdf`) with clickable citations and mirror links.
- **Built-In Web Demo UI**: Lightweight HTML interface served at `http://localhost:8000/` alongside interactive Swagger docs at `/docs`.

### Mobile App (`flutter_app/` — Android & iOS)
- **Regulatory Trust Design System**: Navy `#142D4E` primary, Teal `#0D9488` accent, Off-White `#F5F7FA` surface, dark camera UI `#0A0A0A` with Cyan `#22D3EE` reticle, Inter typography, light/dark mode, and icon + text verdict pills (never color alone).
- **3–6 Photo Multi-Select Capture**: Dark viewfinder with animated scan sweep, live YUV420 **Sharp / Glare / Light** HUD pills, optional steady auto-capture ring, pack-size helper (`width × height` cm for `pdp_area_cm2`), multi-select **Gallery +**, and **Files +** (Downloads / Internal Storage).
- **Separate Verdict Cards**: Clearly separates **Statutory Compliance Verdict** (`overall_status`) from **Personal Health & Allergy Fit** (`personal_advisory.overall_fit`), labeling physical checks (`pdp_area_cm2`, `numeral_height_mm`) as *"Requires physical measurement on pack"*.
- **In-App Citation Viewer**: Opens official regulatory PDFs and Drive mirrors inside an in-app browser sheet (`LaunchMode.inAppBrowserView`) with SHA-256 display and copy-link actions.
- **5-Tab Navigation**: **Home**, **History** (Scans & Authority Complaints), prominent **Scan**, **Guide** (Indian food law reference), and **Profile** (Account, Health Profile, Settings).
- **Offline Cache & PDF Sharing**: Caches JSON inspections and downloaded PDF reports locally for offline reopening and native share sheet export.
- **Demo Mock Mode**: Toggle inside **Settings** to explore all screens without a running backend.

---

## Repository Structure

```text
checker/
├── app/
│   ├── main.py                  # FastAPI entrypoint, /health, and Demo UI (/)
│   ├── config.py                # Centralized .env configuration
│   ├── core/
│   │   └── security.py          # scrypt hashing, HS256 JWT tokens, Google ID-token verification
│   ├── api/
│   │   ├── deps.py              # Bearer token + X-User-Id resolution
│   │   └── v1/
│   │       ├── auth.py          # /register, /login, /google, /config, /me
│   │       ├── inspections.py   # /coverage, /inspections, /inspections/{id}, /report.pdf
│   │       ├── profile.py       # /profile/options, GET/PUT/DELETE /profile
│   │       └── documents.py     # /documents, /documents/{id}/open (auto-failover)
│   ├── db/                      # SQLAlchemy async models & session setup
│   ├── ingestion/               # PDF parsing, hierarchy tree, table stitcher, visuals
│   ├── vision/                  # Quality gate & multi-view Gemini Vision extractor
│   ├── rules/                   # Deterministic evaluators, selector, pgvector search, citations
│   ├── advisory/                # Tier-1 deterministic personalizer + Tier-2 hybrid LLM
│   └── reports/                 # Pure-Python PDF report generator
├── docs/
│   └── images/
│       └── architecture-workflow.jpg
├── flutter_app/                 # Native Flutter client (Android + iOS)
│   ├── lib/
│   │   ├── app/                 # GoRouter routes & 5-tab shell
│   │   ├── core/                # Config, tokens, theme, status styles, errors, image optimizer
│   │   ├── data/                # Models, API client, repositories, local cache, mock fixtures
│   │   ├── features/            # home, capture, analyzing, results, finding_detail, history,
│   │   │                        # guide, authority, profile, account, auth, settings
│   │   ├── state/               # Riverpod providers & AppNotifier
│   │   └── widgets/             # Reusable cards, buttons, brand logo, status pills
│   └── test/                    # Parser, status style, error mapper, and widget tests
├── migrations/                  # Alembic database migrations (head: a1c2e3f4b5d6)
├── scripts/                     # Offline PDF ingestion, drafting, review & coverage CLI tools
├── tests/                       # Backend pytest suite (auth, rules, API, PDF, golden tests)
├── Dockerfile                   # Production backend container image
├── docker-compose.yml           # Local PostgreSQL 16 + pgvector (host port 5433)
├── docker-compose.prod.yml      # Production compose stack
└── DEPLOYMENT.md                # Cloud hosting & Android release APK/AAB guide
```

---

## Tech Stack

| Component | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.12, FastAPI, Uvicorn, Pydantic |
| **Database & Vectors** | PostgreSQL 16, `pgvector`, SQLAlchemy (async), Alembic |
| **Vision & Embeddings** | Google Gemini Vision, `gemini-embedding-001` (768-dim) |
| **Auth** | Salted `scrypt` + HS256 bearer tokens (stdlib), Google OAuth 2.0 (`google-auth`) |
| **Mobile App** | Flutter (Android & iOS), Riverpod, GoRouter, Dio, `camera`, `image_picker`, `file_picker`, `google_sign_in`, `flutter_secure_storage`, `open_filex`, `share_plus`, `url_launcher` |
| **PDF & Testing** | PyMuPDF (`pymupdf`), pure-Python PDF report builder, `pytest`, `flutter_test` |
| **Infra & Packaging** | Docker, Docker Compose |

---

## Quick Start (Local Development)

### 1. Prerequisites
- **Python 3.12+** (with `.venv`)
- **Docker Desktop** (for PostgreSQL 16 + `pgvector`)
- **Flutter SDK** + **Android Studio** (with an emulator or USB Android device)
- **Gemini API key** (for Vision fact extraction & embeddings)

### 2. Configure `.env`
Create `/checker/.env` (never commit this file):

```env
DATABASE_URL=postgresql+asyncpg://checker:checker@localhost:5433/checker
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite

# Authentication (use a random 48+ byte secret in production)
AUTH_SECRET_KEY=replace_with_a_long_random_secret
AUTH_TOKEN_TTL_HOURS=168

# Optional — Free Google OAuth 2.0 Web Client ID (no billing required)
GOOGLE_OAUTH_CLIENT_ID=YOUR_WEB_CLIENT_ID.apps.googleusercontent.com
```

### 3. Start PostgreSQL & FastAPI Backend
Open **Docker Desktop**, then run from the repository root:

```bash
docker compose up -d
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify the backend:
- Health check: `http://127.0.0.1:8000/health` → `{"status":"ok"}`
- Auth config: `http://127.0.0.1:8000/api/v1/auth/config`
- Coverage stats: `http://127.0.0.1:8000/api/v1/coverage`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Built-in Web Demo UI: `http://127.0.0.1:8000/`

### 4. Run the Flutter Mobile App
1. Open `flutter_app/` in **Android Studio** (or run from terminal).
2. Select an **Android Emulator** or connected physical Android device *(not macOS desktop)*.
3. Click **Run (▶)** — or run:
   ```bash
   cd flutter_app
   flutter pub get
   flutter run
   ```
4. Configure **Settings → Backend URL** inside the app:
   - **Android Emulator:** `http://10.0.2.2:8000` *(default)*
   - **USB Phone:** run `adb reverse tcp:8000 tcp:8000`, then tap the **USB Phone** preset (`http://127.0.0.1:8000`)
   - **Wi-Fi Phone:** `http://<YOUR_MAC_LAN_IP>:8000`
   - **Offline UI Testing:** toggle **Demo Mock Mode** ON in **Settings**

---

## Free Google Sign-In Setup (No Billing Required)

Google Cloud OAuth 2.0 Client IDs are **100% free** (skip any "Start free trial" billing banner):

1. Open **Google Cloud Console → APIs & Services → OAuth consent screen**: choose **External**, add your Gmail(s) under **Test users** while in Testing mode.
2. Under **Credentials → Create Credentials → OAuth client ID**, create **two clients in the same project**:
   - **Android client:**
     - Package name: `in.labelcompliance.label_compliance_scanner`
     - SHA-1 (read yours with `keytool -list -v -keystore ~/.android/debug.keystore -alias androiddebugkey -storepass android -keypass android`)
   - **Web application client:**
     - Copy **this Web Client ID** (NOT the Android Client ID — passing the Android ID causes Play Services error `28444`) into `GOOGLE_OAUTH_CLIENT_ID` in `.env`.
3. Restart FastAPI. The Flutter app automatically reads the public Web Client ID from `GET /api/v1/auth/config` — no `--dart-define` flag required.

---

## REST API Reference

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/health` | Service health check |
| `GET` | `/api/v1/coverage` | Live clause & rule coverage counts from PostgreSQL |
| `GET` | `/api/v1/auth/config` | Public auth config (`google_enabled`, `google_client_id`) |
| `POST` | `/api/v1/auth/register` | Create account with email + password (`scrypt`) |
| `POST` | `/api/v1/auth/login` | Sign in with email + password, returns bearer token |
| `POST` | `/api/v1/auth/google` | Verify Google ID token & issue app bearer token |
| `GET` | `/api/v1/auth/me` | Fetch current authenticated user (`Authorization: Bearer`) |
| `POST` | `/api/v1/inspections` | Upload 1–6 multipart `files` + comma-separated `views` (optional `product_name`, `product_category`, `pdp_area_cm2`) |
| `GET` | `/api/v1/inspections/{id}` | Load saved inspection (`recompute_advisory`, `use_llm_advisory`) |
| `GET` | `/api/v1/inspections/{id}/report.pdf` | Generate and stream downloadable PDF audit report |
| `GET` | `/api/v1/profile/options` | Allowed dietary preferences, allergens, and health conditions |
| `GET` / `PUT` / `DELETE` | `/api/v1/profile` | Read, upsert, or erase user health profile (`Bearer` or `X-User-Id`) |
| `GET` | `/api/v1/documents` | List ingested statutory documents and verification links |
| `GET` | `/api/v1/documents/{doc_id}/open?page=N` | Smart redirect to official govt PDF with auto-failover to Drive mirror |

---

## Offline Regulatory Ingestion Scripts

Run from the repository root with `.venv/bin/python`:

| Script | Purpose |
| :--- | :--- |
| `scripts/ingest_pdf.py` | Parse statutory PDFs into structured legal hierarchy & tables |
| `scripts/validate_clauses.py` | Run structure, OCR, and table quality gates |
| `scripts/load_clauses.py` | Load clauses and 768-dim `pgvector` embeddings into PostgreSQL |
| `scripts/draft_obligations.py` | Draft candidate obligations (locked at `draft`, `is_active=False`) |
| `scripts/review_drafts.py` | Human review gate to promote obligations to `verified`, `is_active=True` |
| `scripts/coverage_report.py` | Print clause coverage report per document |

---

## Testing & Verification

```bash
# Backend unit, auth, rules, API & PDF tests
.venv/bin/python -m pytest -q

# Focused auth security tests (scrypt, JWT tamper/expiry, Google ID token)
.venv/bin/python -m pytest tests/test_auth_security.py -q

# Flutter static analysis, unit/widget tests & Android debug APK
cd flutter_app
flutter analyze
flutter test
flutter build apk --debug
```

---

## Production Deployment

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for:
- Managed HTTPS deployment (**Railway / Render / Fly.io**) using [`Dockerfile`](Dockerfile)
- Self-hosted VPS deployment using [`docker-compose.prod.yml`](docker-compose.prod.yml)
- Release keystore generation and signed Android **APK / Play Store AAB** builds
- Pre-launch security checklist (`AUTH_SECRET_KEY`, HTTPS-only `usesCleartextTraffic="false"`, rate limiting)

---

## Disclaimer

This tool provides automated informational screening against ingested Indian regulatory texts and personalized consumer alerts. **It is not legal or medical advice.** Always verify final statutory determinations against the current official Gazette notifications (e.g., FSSAI, Legal Metrology) and consult a qualified healthcare professional for medical or severe allergy decisions.
