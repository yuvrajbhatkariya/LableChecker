# Label Compliance Scanner — Flutter (Android & iOS)

Complete **Phases 1, 2, and 3** Flutter mobile app for Indian packaged food compliance (**FSSAI Labelling & Display 2020**, **Packaging 2018**, **Advertising & Claims 2018**, **Legal Metrology Rules 2011**) with a strictly separate **Personal Health & Allergy Fit** advisory.

> **Hard rule:** Zero client-side compliance logic. Every verdict (`overall_status`), finding status, and personal advisory fit (`personal_advisory.overall_fit`) comes straight from the FastAPI backend (or mock fixtures).

## Included Features (All 3 Phases)

- **Home Dashboard:** Primary **New Scan** button, **Load Past Inspection by ID**, offline-cached recent scans, **Health Profile** shortcut, **Settings** shortcut, and sample verdict previews (`#1042` = `NEEDS_REVIEW` + `AVOID`, `#1039` = `COMPLIANT` + `NO_PROFILE`).
- **4-Slot Multi-View Capture:** Guided `front`, `back`, `nutrition`, `side` tabs, camera framing overlay, flash toggle, gallery fallback, per-slot retake, inline tips, targeted retake alert banner, and ~1400px / 85% JPEG compression.
- **Analyzing Screen:** 4-step progress tracker, cancel button (preserves photos), safe retry on timeout/5xx, friendly 400/422 errors (never leaks tracebacks), and single-slot retake prompts on quality failures.
- **Results Dashboard:** Separate **Statutory Compliance Verdict** card (with worst-case precedence help dialog), 4-metric KPI strip, separate **Personal Health & Allergy Fit** card (with Edit Profile & Re-check Fit), expandable Action Required cards (`NON_COMPLIANT` first, then `NEEDS_REVIEW`, labeling `pdp_area_cm2` / `numeral_height_mm` as *"Requires physical measurement on pack"*), collapsed `COMPLIANT` / `NOT_APPLICABLE` list, and **Open / Share PDF**.
- **Finding Detail:** Observed value, expected rule, rationale, clause & page, truncated SHA-256 + copy button, **Open Official Source** (`smart_open_url` → `official_url` with automatic fallback), **Open Backup Copy** (`mirror_url`), and copy source link.
- **Health & Allergy Profile:** Dietary preference, allergens, health conditions, custom avoid-ingredients, free-text notes, persistent secure `X-User-Id` UUID, syncs with `GET/PUT/DELETE /api/v1/profile` (+ offline fallback).
- **Offline Cache & Settings:** Persistent JSON inspection cache (`shared_preferences`), local PDF cache (`path_provider` + `open_filex` + `share_plus`, including valid sample PDF generation in mock mode), System/Light/Dark theme toggle, Mock/Live mode switch, editable server URL, and simulated quality-gate retake toggle.

---

## Run in Android Studio

1. Open **Android Studio → Open →** select `flutter_app/`.
2. Start an **Android Emulator** in **Device Manager** (or plug in a physical Android phone with USB Debugging on).
3. In the **top center device dropdown**, choose your **Android Emulator / phone** *(not macOS desktop)*.
4. Click **▶ Run**.

**Demo Mock Mode is ON by default**, so every screen—including PDF open/share and simulated targeted retakes (in **Settings**)—works immediately without running the backend.

### Connect to Your Local FastAPI Backend

Start the backend from the repo root:
```bash
uvicorn app.main:app --reload --port 8000
```

Then inside the app open **Settings** and:
- Turn **Demo Mock API Mode** OFF.
- Keep **Backend Base URL** as `http://10.0.2.2:8000` (Android Emulator) or change to `http://<YOUR_MAC_LAN_IP>:8000` (physical phone on same Wi-Fi).

---

## Verify

```bash
cd flutter_app
flutter analyze
flutter test
```
