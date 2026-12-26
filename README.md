# Atelier — local AI interior designer

Upload a room photo, pick a style, describe what you want, get a redesign. Everything runs
on your computer: no API keys, no paid services. Internet is needed only to install
software and download models.

```
Browser → Next.js :3000 → FastAPI :8000 → Ollama :11434  (Qwen3.5: planning + vision)
                                  │      → ComfyUI :8188  (SDXL + ControlNet + upscaler)
                                  └ SQLite + image files in ./data
```

## Status — read first
The app logic and screens were tested against **stand-ins** for Ollama and ComfyUI, and a
stand-in for FastAPI routing. It has **not yet been run** with real FastAPI, `next build`,
real models or a Mac. Do the "First run check" below.

## Install (macOS, Apple Silicon)
1. `brew install python@3.12 node git ollama`
2. In its own terminal: `OLLAMA_MAX_LOADED_MODELS=1 ollama serve`
3. `PYTHON=python3.12 ./setup-comfyui.sh`, then `cd ComfyUI && .venv/bin/python main.py`
4. `PYTHON=python3.12 ./start.sh` and open http://localhost:3000
5. Create your account **first** (the first account is the admin).
6. **Admin → Models**: download the models. Each download shows size and licence and asks
   you to confirm. About 13 GB for the required set plus fast mode and upscaler; keep 25 GB free.

Already have ComfyUI? Set its folder in **Admin → App settings**. Update Ollama and ComfyUI
to current versions before first use.

## First run check
```
cd backend
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q tests
cd ../frontend && npm run build
```
Then in the browser: Analyse room → Full redesign → Replace furniture → Enhance.

## Models and licences
| Model | Use | Approx. size | Licence |
|---|---|---|---|
| Qwen3.5 4B (2B optional) | planning, photo analysis | 3.4 GB | Apache-2.0 |
| SDXL base 1.0 | images | 6.9 GB | CreativeML OpenRAIL++-M |
| ControlNet Union SDXL ProMax (xinsir) | keep structure | 2.5 GB | Apache-2.0 |
| SDXL-Lightning 8-step LoRA | fast mode | 0.4 GB | CreativeML OpenRAIL++-M |
| Real-ESRGAN x4plus | enhance | 0.07 GB | BSD-3-Clause |

All allow commercial use. OpenRAIL++-M also lists prohibited uses; read it before selling a
service. Licences can change, so re-check the model pages before a commercial launch.
Software: ComfyUI is GPL-3.0 (run as a separate program; get advice before bundling it
into a product), Ollama and Next.js are MIT.

## Using the tools
- **Full redesign, Lighting, Decorate** change the whole photo. ControlNet follows the
  edges, but small architectural details can still drift.
- **Replace furniture, walls, floor, ceiling, windows, Edit area**: mark the area with the
  brush, Smart select (draw a box), or a detected item. Pixels away from the selection are
  kept from your original photo.
- **Exact paint** recolours a selection to a precise colour without AI.
- Furniture arrangement advice comes from Analyse room and each design's details.

## 16 GB memory tips
SDXL with ControlNet is close to the limit of a 16 GB Mac. Keep "Unload models between
steps" on, use Fast mode, tick Low memory (768 px) if macOS starts swapping, generate one
variation at a time and close heavy apps. Jobs run one at a time.

## Speech input (optional)
```
backend/.venv/bin/pip install -r backend/requirements-optional.txt
backend/.venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu')"
```
The second command downloads the Whisper "base" weights (about 150 MB, MIT). Restart the
app; a Dictate button appears. Text-to-speech is not included.

## Security and privacy
Services listen on 127.0.0.1 only. Passwords are hashed, photos are re-encoded to remove
EXIF/GPS data, and each user sees only their own images. Before exposing it to a network:
add HTTPS, mark the cookie `secure`, set `FRONTEND_ORIGINS`, and never expose ports 11434
or 8188 (they have no authentication).

## Running elsewhere without paying
Any Linux/Windows PC with an NVIDIA GPU can run the same setup (install the CUDA build of
PyTorch for ComfyUI); you can keep the app on the Mac and point `COMFYUI_URL` at that PC
over a private network. Model downloads and installed-status checks use `COMFYUI_DIR`, so
on a split setup that folder must be shared or mounted.
Free hosted GPU notebooks have quotas, can disconnect, and their terms may forbid running
web interfaces; check before relying on one. Free GPU hosting, domains and commercial-scale
hosting are not guaranteed.

## Current limits
- SQLite only; SQL is kept portable, but a PostgreSQL driver is not written.
- FLUX is not wired in; SDXL is the single image pipeline.
- Generation shows the current stage, not a percentage.
- A server restart marks unfinished jobs as failed.
- Model downloads are checked for length, not checksum.

## Settings (environment variables)
`DATA_DIR`, `OLLAMA_URL`, `COMFYUI_URL`, `COMFYUI_DIR`, `FRONTEND_ORIGINS`, `BACKEND_URL` (frontend).
