# Deployment Guide — LabelCompliance (Server + Web Admin + Mobile App)

> **Free-tier first:** You can deploy the entire FastAPI backend, PostgreSQL (`pgvector`) database, and **Web Admin Console (`/admin`)** for **\$0** right now (Neon + Render free tiers), and upgrade to paid plans later without changing code.

---

## Option A: Free Cloud Deploy (Recommended — Neon + Render)

### Step 1: Push Your Code to GitHub
Double-check `.env` is ignored by `.gitignore` (it already is):
```bash
git status
git add .
git commit -m "Ready for deployment: FastAPI backend, Admin Panel, Flutter app"
git push origin main
```

### Step 2: Create a Free PostgreSQL + `pgvector` Database on Neon
1. Sign up at https://neon.tech (free tier, no credit card).
2. Create a project (Postgres 16) → open **SQL Editor** and run:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
3. Copy your **Direct Connection String** (looks like `postgresql://USER:PASS@HOST/neondb?sslmode=require`).
4. **Convert it for `asyncpg`** before pasting into Render:
   - Change `postgresql://` → **`postgresql+asyncpg://`**
   - Change `?sslmode=require` → **`?ssl=require`** (remove `&channel_binding=require` if present)

### Step 3: Copy Your Existing Regulatory Data (737 Clauses & 32 Rules)
Your local Docker Postgres (`checker-db-1`) already has the ingested Indian laws. Export and import them into Neon so the cloud server works immediately:

```bash
# 1. Export local database (excluding owner/privileges)
docker exec checker-db-1 pg_dump -U checker -d checker --no-owner --no-acl -F p > /tmp/checker_dump.sql

# 2. Import into Neon using the standard postgresql:// URL (NOT asyncpg)
psql "postgresql://USER:PASS@HOST/neondb?sslmode=require" -f /tmp/checker_dump.sql

# 3. Clean up temp file
rm /tmp/checker_dump.sql
```
*(Or run `alembic upgrade head` first against Neon and re-run `scripts/load_clauses.py` + `scripts/seed_obligations.py`.)*

### Step 4: Deploy the FastAPI Server + Web Admin Console on Render
1. Go to https://render.com → **New + → Web Service** → connect your GitHub repo.
2. **Runtime:** `Docker` (automatically uses the root [`Dockerfile`](Dockerfile)).
3. **Instance Type:** `Free` *(note: sleeps after 15 min idle and takes ~30–50s to wake on the first request)*.
4. Add these **Environment Variables**:
   | Key | Value |
   | :--- | :--- |
   | `DATABASE_URL` | `postgresql+asyncpg://USER:PASS@HOST/neondb?ssl=require` |
   | `GEMINI_API_KEY` | Your Gemini API key |
   | `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
   | `AUTH_SECRET_KEY` | Generate with `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
   | `AUTH_TOKEN_TTL_HOURS` | `168` |
   | `GOOGLE_OAUTH_CLIENT_ID` | Your **Web** OAuth Client ID (`...apps.googleusercontent.com`) |
5. Click **Create Web Service**. On startup, the container automatically runs `alembic upgrade head` and launches `uvicorn`.
6. Verify your live endpoints:
   ```bash
   curl https://YOUR-APP.onrender.com/health
   # {"status":"ok"}
   curl https://YOUR-APP.onrender.com/api/v1/coverage
   ```
   - **Web Admin Console:** `https://YOUR-APP.onrender.com/admin`
   - **API Docs (Swagger):** `https://YOUR-APP.onrender.com/docs`
   - **Demo UI:** `https://YOUR-APP.onrender.com/`

### Step 5: Create Your Production Admin Account
In Render's **Shell** tab (or locally with `DATABASE_URL` pointed at Neon):
```bash
python scripts/create_admin.py \
  --email admin@labelcompliance.in \
  --name "Admin" \
  --password "USE_A_STRONG_PASSWORD_12_PLUS_CHARS"
```

---

## Option B: Self-Hosted VPS with Docker Compose
```bash
cp .env .env.prod
# Edit .env.prod: set strong POSTGRES_PASSWORD, AUTH_SECRET_KEY, GEMINI_API_KEY, GOOGLE_OAUTH_CLIENT_ID
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
```
Place **Caddy** or **Nginx + Let's Encrypt** in front of port `8000` for HTTPS.

---

## Connect & Build the Production Android App (APK / Play Store AAB)

### 1. Generate a Release Keystore (one time — back it up safely!)
```bash
keytool -genkey -v -keystore ~/upload-keystore.jks \
  -keyalg RSA -keysize 2048 -validity 10000 -alias upload
```
Add its **release SHA-1** to your Android OAuth Client in Google Cloud Console so **Continue with Google** works in release builds too:
```bash
keytool -list -v -keystore ~/upload-keystore.jks -alias upload | grep SHA1
```

### 2. Build Release APK (Direct Share / Testing)
```bash
cd flutter_app
flutter build apk --release \
  --dart-define=MOCK_API=false \
  --dart-define=API_BASE_URL=https://YOUR-APP.onrender.com
```
Output: `build/app/outputs/flutter-apk/app-release.apk`

### 3. Build Google Play App Bundle (AAB)
```bash
cd flutter_app
flutter build appbundle --release \
  --dart-define=MOCK_API=false \
  --dart-define=API_BASE_URL=https://YOUR-APP.onrender.com
```
Output: `build/app/outputs/bundle/release/app-release.aab`

---

## Pre-Launch Security Checklist
- [ ] Replace `admin@106` with a strong 12+ character admin password in production.
- [ ] Set a unique 48+ byte `AUTH_SECRET_KEY` (never use the dev fallback).
- [ ] Set `android:usesCleartextTraffic="false"` in `flutter_app/android/app/src/main/AndroidManifest.xml` once using HTTPS.
- [ ] Add rate limiting / email verification on `/api/v1/auth/register` before public launch.
- [ ] Test end-to-end against your HTTPS URL: **Welcome → Sign Up → Health Profile → Multi-Photo Scan → PDF Report → Admin Console (`/admin`)**.
