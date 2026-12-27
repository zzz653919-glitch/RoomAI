# INTERIA AI

## Layout
```
backend/app/    main.py (API, auth, uploads, jobs, admin) · layout.py (placement engine)
                designs.py (rule-based concepts) · providers.py (AI adapters) · pdf.py · catalog.py
backend/migrations/001_init.sql     runs on SQLite; also verified on PostgreSQL
frontend/src/   main.tsx (pages) · editor.tsx · engine.ts (3D renderer, cameras) · i18n/{uz,en,ru}.json
tests/          test_backend.py (API + engine) · e2e.py (browser)
docs/TEST_REPORT.md
```

## Install and run (Python 3.11+, Node 20+)
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
cp .env.example .env            # edit, then:
set -a; . ./.env; set +a
cd backend && uvicorn app.main:app --port 8000
```
Open http://localhost:8000. Rebuild with `npm run build` after editing the frontend.

Tests: `python -m pytest tests -q`; browser tests: `playwright install chromium && python tests/e2e.py`.

## AI providers
- **Ollama** (analysis, explanations): `ollama pull qwen2.5vl:7b`, `ollama pull qwen2.5:7b`, then set
  `AI_VISION_PROVIDER=ollama`, `AI_TEXT_PROVIDER=ollama`. On a 16 GB machine keep `JOB_WORKERS=1`.
- **ComfyUI** (images): put an SDXL checkpoint in `ComfyUI/models/checkpoints`, set `AI_IMAGE_PROVIDER=comfyui`.
  The workflow is `backend/comfy_img2img.json` (plain image-to-image). It does **not** use ControlNet, so walls
  and windows are not guaranteed to be preserved. Point `COMFYUI_WORKFLOW` at your own API-format workflow to
  add ControlNet; keep the `__IMAGE__`, `__PROMPT__`, `__CHECKPOINT__`, `__SEED__`, `__DENOISE__` placeholders.
- **OpenAI-compatible** (analysis, text): set the `OPENAI_*` variables.
- Another provider: subclass the interface in `providers.py` and add it to `REGISTRY`.

## Adding furniture
Add a line to `backend/app/catalog.py` (key, category, size, colour, material, rooms) and its name to all three
i18n files. Shapes are procedural boxes chosen by category in `engine.ts` (`parts`). GLB/glTF is not supported.

## Production
1. Linux server, steps above, run uvicorn under systemd with `--proxy-headers` and **one worker**
   (rate limits and the job queue live in memory).
2. HTTPS reverse proxy (nginx/Caddy) with a request body limit (nginx: `client_max_body_size 13m;`).
3. Set `SECRET_KEY`, `COOKIE_SECURE=1`, `ADMIN_EMAIL`; register the admin before opening to others.
4. Back up `DATA_DIR`. Uploads are served only to their owner.

PostgreSQL/Supabase: apply the migration with `psql "$DATABASE_URL" -f backend/migrations/001_init.sql`.
The app itself still talks to SQLite; switching needs a driver and changes in `db.py`.
