# Test report

Environment: Linux, Python 3.13, Node 22, headless Chromium. No AI models and no package installs available.
`pytest`: 11 passed. `tests/e2e.py`: all checks passed.

| Scenario | Result | How it was tested |
|---|---|---|
| A upload + AI analysis | **Partly** | Upload and validation tested. Analysis only against a stand-in server; no real vision model. |
| B optimize existing | Pass | Engine and API: same pieces and sizes, no collisions, blocked doors or unreachable items. |
| C hybrid | Pass (rules, not AI) | Keeps existing pieces and adds new ones. |
| D full redesign | Pass (rules, not AI); AI image untested | Image job flow tested with a stand-in ComfyUI. |
| E move sofa | Pass | Mouse drag in browser. |
| F views update | Pass | All exterior presets change after the move. |
| G all views | Pass | 8 presets render distinct images; walkthrough and close-up opened. |
| H save and reopen | Pass | Reload in browser; new login through API. |
| I admin protection | Pass | 401/403 and cross-user 404 checks. |
| J no AI configured | Pass | Demo banner, 409 on AI calls, manual editing works. |

PostgreSQL: the migration applies cleanly; the application was not run against PostgreSQL.
Not tested: real Ollama/ComfyUI/OpenAI, touch gestures on a real device, Safari/Firefox, admin and analysis
screens in the browser, load. TypeScript was not fully type-checked (React type packages unavailable).

## Differences from the specification
- Starlette + Pydantic instead of **FastAPI**; React + esbuild instead of **Next.js**;
  own canvas renderer instead of **Three.js / React Three Fiber** (the packages were not installed).
- SQLite at runtime, no Supabase auth or storage.
- No GLB/glTF models; no real shadows or lighting simulation.
- Natural light is only a small preference (tables and chairs near windows).
- Concepts, arrangements and best angles are rule/geometry based, not AI.
- No OpenAI image adapter; ComfyUI workflow has no ControlNet.
- Multiple photos are sent together to the vision model; no 3D reconstruction from photos.
- Furniture, placements, cameras and dimensions are stored in the project's scene JSON, not separate tables.
- Subscriptions: a plan field only, no billing. No password reset or email verification.
- Duplicating a project copies the room and photos, not concepts, analysis or versions.
