# Food Label Verifier (`LabelCompliance`)

A deterministic regulatory compliance verification engine and personalized consumer advisory platform for Indian packaged foods and commodities.

It audits multi-view package photographs against Indian statutory law—including **FSSAI Regulations** (Labelling & Display, Packaging, Advertising & Claims, and specialty food rules) and the **Legal Metrology (Packaged Commodities) Rules, 2011**—producing verifiable clause-level findings, clickable government/mirror citations, personalized health & allergen advisories, and downloadable PDF audit reports.

---

## Core Design Principle

**AI runs offline during ingestion and drafting; legal verdicts at runtime are 100% deterministic Python.**

| Stage | Execution Mode | Uses AI? | Purpose & Safety Lock |
| :--- | :--- | :--- | :--- |
| **1. PDF Parsing & Table Extraction** | Offline | Optional (Vision OCR on scans) | Extracts structured legal hierarchy and stitched tables. Scanned pages are locked to `ocr_pending_review` until human verification. |
| **2. Candidate Rule Drafting** | Offline | Yes (Gemini) | Converts raw clauses into structured rule candidates locked at `status='draft'` and `is_active=False`. |
| **3. Human Promotion Gate** | Offline | No | Validates fields and evaluator schemas before promoting crisp rules to `status='verified'`, `is_active=True`. |
| **4. Label Fact Extraction** | Online | Yes (Gemini Vision) | Reads multi-view package images into structured label facts (ingredients, MRP, net quantity, FSSAI license, nutrition table, claims). |
| **5. Compliance Evaluation** | Online | **No (Pure Python)** | Deterministic evaluators (`presence`, `regex`, `enum_in`, `compare`, `table_lookup`, `forbidden_phrases`) guarantee reproducible verdicts and exact statutory citations. |
| **6. Personal Health Advisory** | Online | Hybrid (Tier-1 Rules + Optional Tier-2 LLM) | Deterministic allergen, dietary, and custom-avoid alerts always execute first; optional Tier-2 Gemini adds nuanced guidance with automatic fallback. |

---

## Key Features

- **Citation-Aware Legal PDF Ingestion:** Parses Chapters, Regulations, Sub-regulations, Clauses, Provisos, Schedules (`I`, `IIA`, `V`), Compendium amendment markers (`3[SCHEDULE – I`, `3[(3)`), and cross-page stitched tables into PostgreSQL + `pgvector`.
- **Compendium + Delta Regulatory Versioning:** Avoids duplicating 40–85 historical Gazette amendments by ingesting official consolidated FSSAI Compendiums as baselines, tracking newer updates via `supersedes_id`, and gating future-dated rules with `valid_from` / `valid_to` date windows.
- **Two-Stage Rule Selection (`selector.py`):** Always evaluates baseline mandatory rules alongside `pgvector` semantic rule retrieval for domain-specific categories (`claims`, `dairy`, `vegan`, `fortification`, `infant_nutrition`), while blocking unverified OCR clauses and superseded rules.
- **Dual-Link Verification & Smart Failover:** Every finding links to the exact page in the official government PDF, a SHA-256-matched Google Drive mirror, and an auto-failover redirect endpoint (`/api/v1/documents/{id}/open`).
- **Editable Consumer Health Profile:** Supports dietary preferences, common allergens, health conditions, custom avoid lists, and free-text health notes per `X-User-Id`, with zero-Vision-cost advisory recomputation on saved scans.
- **Downloadable PDF Audit Reports:** Pure-Python PDF report generator (`/api/v1/inspections/{id}/report.pdf`) with embedded clickable citation and backup links.
- **Built-In Demo UI:** Self-contained web interface served directly at `/` for testing profile updates, package inspections, cached scan reloads, citation links, and PDF downloads.

---

## System Architecture

```mermaid
flowchart TD
    subgraph Offline["Offline Regulatory Ingestion & Promotion Pipeline"]
        PDF["FSSAI / Legal Metrology PDFs<br/>(Compendiums + Recent Deltas)"]
        Ingest["scripts/ingest_pdf.py<br/>page_router + hierarchy + table stitcher"]
        Validate["scripts/validate_clauses.py<br/>Structure, OCR & table quality gates"]
        Load["scripts/load_clauses.py<br/>PostgreSQL + 768-dim pgvector embeddings"]
        Draft["scripts/draft_obligations.py<br/>Gemini drafts (status='draft', is_active=False)"]
        Review["scripts/review_drafts.py<br/>Human review -> status='verified', is_active=True"]

        PDF --> Ingest --> Validate --> Load --> Draft --> Review
    end

    subgraph Storage["PostgreSQL 16 + pgvector"]
        DB[("Documents & Clauses<br/>Obligations & Version Links<br/>Inspections, Findings & Profiles")]
    end

    Load --> DB
    Review --> DB

    subgraph Online["Online Inspection & Advisory Pipeline (FastAPI)"]
        Upload["Multi-View Package Photos<br/>+ X-User-Id Profile"]
        Extract["Vision Extractor<br/>Structured label facts"]
        Select["Rule Selector<br/>Baseline + pgvector semantic match<br/>Filters: verified, active, date window, non-superseded"]
        Engine["Deterministic Rule Engine<br/>presence | regex | enum_in | compare | table_lookup | forbidden_phrases"]
        Advisory["Hybrid Personal Advisory<br/>Tier-1 deterministic rules + Optional Tier-2 Gemini"]
        Output["JSON Findings + Dual Citation Links<br/>+ Pure-Python PDF Report"]

        Upload --> Extract --> Select --> Engine --> Advisory --> Output
    end

    DB --> Select
    DB --> Advisory
    Engine --> DB
```

### How the Modules Fit Together

1. **Ingestion Layer (`app/ingestion/`):**
   - `page_router.py`: Routes each PDF page by text density and language (native text vs. OCR fallback), extracts ruled tables (`pymupdf:lines`) and figure bounding boxes, and records `document_sha256`.
   - `blocks.py` & `geometry.py`: Cleans overprint artifacts and handles spatial bounding-box reading order.
   - `hierarchy.py`: Builds the legal citation tree (`parse`, `flatten`), strips running headers/footers and Compendium amendment prefixes, stitches multi-page tables across page breaks (`link_multipage_tables`), and binds tables to their owning regulation or Schedule (`attach_tables_to_records`).
   - `visuals.py`: Extracts embedded regulatory logos/symbols (e.g., Veg/Non-Veg dots, Radura, FSSAI logos) into `clause_assets/`.
2. **Data Layer (`PostgreSQL` + `pgvector` + `Alembic`):**
   - **Documents & Clauses:** Stores statutory provenance (`official_url`, `mirror_url`, `local_pdf_path`, `document_sha256`), clause text, structured table JSONB (`payload`), `verification_status`, and `768`-dim `gemini-embedding-001` vectors.
   - **Obligations:** Declarative, versioned rules (`rule_code`, `category`, `evaluator_type`, `params`, `applicability`, `supersedes_id`, `valid_from`, `valid_to`).
   - **Inspections, Findings & Profiles:** Persists extracted label facts, deterministic verdicts (`COMPLIANT`, `NON_COMPLIANT`, `NEEDS_REVIEW`, `NOT_APPLICABLE`), citation links, and user health profiles.
3. **Rule Engine & Advisory Layer (`app/rules/`):**
   - Enforces strict safety gates: refuses to execute rules backed by `ocr_pending_review` or `native_unreviewed` clauses, skips superseded obligations, and respects `as_of` effective date windows.
   - Evaluates extracted label facts using pure Python evaluators for consistent, auditable results.
4. **API & Presentation Layer (`app/main.py`, `app/api/v1/`):**
   - Exposes REST endpoints for inspections, profiles, document failover links, coverage metrics, and PDF report export, plus the local Demo UI at `/`.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend API** | FastAPI, Uvicorn, Pydantic |
| **Database & Vector Search** | PostgreSQL 16, `pgvector`, SQLAlchemy (async), Alembic |
| **PDF Parsing & Table Extraction** | PyMuPDF (`pymupdf`), custom legal hierarchy & multi-page table stitcher |
| **Vision Extraction & Embeddings** | Google Gemini Vision, `gemini-embedding-001` (`768`-dim) |
| **Report Generation** | Pure-Python PDF report builder |
| **Testing** | `pytest` (104+ unit, API, PDF report, and golden-parse regression tests) |
| **Containerization** | Docker Compose |

---

## Repository Structure

```text
checker/
├── app/
│   ├── main.py                  # FastAPI entrypoint, health check, and built-in Demo UI (/)
│   ├── api/v1/
│   │   ├── inspections.py       # Run inspections, load saved scans, recompute advisory, PDF export
│   │   ├── profile.py           # User health profile CRUD + selectable options
│   │   └── documents.py         # Corpus coverage metrics & official/mirror document failover
│   ├── ingestion/
│   │   ├── page_router.py       # Native vs. OCR page routing, table & figure detection
│   │   ├── hierarchy.py         # Legal citation tree parser & cross-page table stitching
│   │   ├── blocks.py            # Text block normalization & overprint cleanup
│   │   ├── geometry.py          # Bounding-box & spatial helpers
│   │   └── visuals.py           # Regulatory symbol & figure asset extraction
│   └── rules/                   # Semantic rule selector, deterministic evaluators, hybrid advisory
├── scripts/
│   ├── ingest_pdf.py            # Parse a regulatory PDF into clauses.json + pages.json
│   ├── validate_clauses.py      # Automated parse validation (tables, leaks, OCR review gates)
│   ├── load_clauses.py          # Load clauses into PostgreSQL & backfill pgvector embeddings
│   ├── draft_obligations.py     # Offline Gemini obligation drafting (locked to draft/inactive)
│   └── review_drafts.py         # CLI for human review, categorization, and rule promotion
├── migrations/                  # Alembic database migrations
├── tests/                       # Pytest regression suite (golden hierarchy, rules, API, PDF)
├── FoodLaws/                    # Raw source regulatory PDFs (FSSAI Compendiums, LM Rules)
├── build/                       # Per-regulation parsed JSON outputs (build/<slug>/) & OCR cache
├── clause_assets/               # Cropped statutory logos & symbol assets
├── test_images/                 # Sample multi-view product packaging photos
├── docker-compose.yml           # PostgreSQL 16 + pgvector service
├── alembic.ini
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
└── requirements-ocr-local.txt
```

---

## Quick Start

### 1. Environment Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

Configure your `.env` file with your PostgreSQL connection string and Gemini API key (`GEMINI_API_KEY`).

### 2. Start PostgreSQL (`pgvector`) & Apply Migrations

```bash
docker compose up -d db
alembic upgrade head
```

### 3. Run the Test Suite

```bash
python -m pytest -q
```

### 4. Launch the API & Demo UI

```bash
uvicorn app.main:app --reload --port 8000
```

- **Demo UI:** `http://127.0.0.1:8000/`
- **Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

---

## Onboarding a New Regulatory PDF

Use official **FSSAI Compendiums** as the baseline (rather than 40–85 individual Gazette amendments), and ingest individual amendment PDFs only for notifications newer than the Compendium's version date.

### 1. Parse & Validate into `build/<slug>/`

```bash
mkdir -p build/<slug>
python -m scripts.ingest_pdf FoodLaws/<regulation>.pdf \
  --clauses-json build/<slug>/clauses.json \
  --json build/<slug>/pages.json \
  --asset-dir clause_assets/<slug> \
  --validate
```

### 2. Load Clauses & Generate `pgvector` Embeddings

```bash
python -m scripts.load_clauses build/<slug>/clauses.json --title "<Regulation Title>"
```

If an embedding batch hits rate limits, resume without re-inserting clauses:

```bash
python -m scripts.load_clauses --backfill-embeddings --batch-size 40
```

### 3. Attach Official Govt PDF & Google Drive Mirror Links

```bash
docker compose exec -T db psql -U checker -d checker -c \
  "UPDATE documents SET official_url = '<OFFICIAL_URL>', mirror_url = '<DRIVE_URL>', local_pdf_path = 'FoodLaws/<regulation>.pdf' WHERE id = <DOC_ID>;"
```

### 4. Draft & Promote Verified Rules

```bash
python -m scripts.draft_obligations --doc "<Regulation Title>"
python -m scripts.review_drafts list
```

Promote only concrete, on-pack verifiable obligations; assign domain categories (e.g., `claims`, `vegan`, `fortification`) for semantic retrieval; set `valid_from` on future-dated amendments; and link replacements via `supersedes_id`.

### 5. Re-Run Regression Tests

```bash
python -m pytest -q
```

---

## API Endpoints Overview

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Built-in Demo UI |
| `GET` | `/health` | Service health check |
| `POST` | `/api/v1/inspections` | Upload multi-view package photos, extract facts, run deterministic compliance checks & personal advisory |
| `GET` | `/api/v1/inspections/{id}` | Retrieve saved inspection (`recompute_advisory=true` re-evaluates profile fit with zero Vision API calls) |
| `GET` | `/api/v1/inspections/{id}/report.pdf` | Download pure-Python PDF compliance & advisory report with clickable legal links |
| `GET` | `/api/v1/profile/options` | List supported dietary preferences, allergens, and health conditions |
| `GET` / `PUT` / `DELETE` | `/api/v1/profile` | Read, save/update, or clear consumer health profile (keyed by `X-User-Id` header) |
| `GET` | `/api/v1/coverage` | Corpus verification and rule coverage metrics |
| `GET` | `/api/v1/documents/{id}/open` | Smart `302` redirect to official government PDF with automatic mirror failover |

---

## Disclaimer

This tool assists with automated food-label auditing and consumer awareness using published Indian regulatory texts. Official Gazette notifications prevail over compendiums in case of discrepancy, and personalized health advisories are informational only—not medical or legal advice.