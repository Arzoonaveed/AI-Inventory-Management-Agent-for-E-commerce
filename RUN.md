# Run the Project — from scratch

Complete, copy-paste instructions for the **full build** (Phase 6: dashboard + API + benchmarking + agent chat).
Works on Windows (PowerShell) and macOS/Linux (bash).

---

## 0. What you need

| Requirement | Notes |
|---|---|
| Python 3.9+ | Tested on 3.9–3.12 |
| pip | Comes with Python |
| git | To clone the repo |
| LLM API key | Any OpenAI-compatible provider (Ollama Cloud recommended). Local Ollama needs no key. |

---

## 1. Clone and open the project

```bash
git clone https://github.com/Arzoonaveed/AI-Inventory-Management-Agent-for-E-commerce.git
cd AI-Inventory-Management-Agent-for-E-commerce
git checkout phase-6-benchmark
```

> Use `phase-6-benchmark` for the full app + benchmarking. Earlier branches contain earlier phases.

---

## 2. Create and activate a virtual environment

**Windows (PowerShell):**

```powershell
py -3.9 -m venv .venv
.venv\Scripts\Activate.ps1
```

> The repository is tested with Python 3.9 on Windows. If `python` resolves to another version, use `py -3.9`.

If activation is blocked by the execution policy, run this once for the current
terminal, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

---

## 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 4. Configure the LLM (`.env`)

```powershell
# Windows
copy .env.example .env
```

```bash
# macOS / Linux
cp .env.example .env
```

For offline testing, use these settings (they are already applied in this project’s `.env`):

```ini
LLM_MODE=local
LLM_BASE_URL=http://localhost:11434/v1
LLM_LOCAL_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:4b
LLM_BENCHMARK_MODELS=qwen3:0.6b,qwen3:1.7b,qwen3:4b,llama3.2:1b,llama3.2:3b
```

Local Ollama does not use your cloud API key. For cloud later, set `LLM_MODE=cloud`, `LLM_BASE_URL=https://ollama.com/v1`, and your cloud model/key. The old `OLLAMA_*` variable names still work as aliases.
`http://localhost:11434/v1` | `ollama` (any non-empty text) |

The old `OLLAMA_*` variable names still work (they are aliases).

---

## 5. Download a small local model for testing

Ollama is already installed on this PC. Start the Ollama app, then open PowerShell in the project folder and download the default model:

```powershell
ollama pull llama3.2:3b
```

The app is configured for local mode and defaults to `llama3.2:3b`. For a smaller download, you can use `qwen3:1.7b`; for the smallest option, `qwen3:0.6b`. These five models are listed in `LLM_BENCHMARK_MODELS` for comparison:

```powershell
ollama pull qwen3:0.6b
ollama pull qwen3:1.7b
ollama pull llama3.2:3b
ollama pull llama3.2:1b
ollama pull llama3.2:3b
```

Approximate Ollama download sizes: Qwen3 0.6B 523 MB, Qwen3 1.7B 1.4 GB, Qwen3 4B 2.5 GB, Llama 3.2 1B 1.3 GB, and Llama 3.2 3B 2.0 GB. Models support tools, which this app needs to query real inventory data. You only need to download one to start testing; the rest are optional comparisons. [Ollama Qwen3 model sizes](https://ollama.com/library/qwen3) · [Ollama Llama 3.2 model sizes and tool use](https://ollama.com/library/llama3.2)

After downloading, restart the backend and open `http://127.0.0.1:8000`. If `ollama list` shows the model, it is ready. To switch models, change `LLM_MODEL` in `.env` to the exact downloaded tag and restart the backend. When your cloud subscription is active again, switch in one command from the project folder: `powershell -ExecutionPolicy Bypass -File .\scripts\set_llm_mode.ps1 cloud`. This keeps your saved API key and uses `LLM_CLOUD_MODEL` (default `gemma4:31b`). To go back to local testing, run `powershell -ExecutionPolicy Bypass -File .\scripts\set_llm_mode.ps1 local`. Restart the backend after switching.
## 6. Create and seed the database

Generate the current large demo dataset:

```bash
python scripts/init_db.py --reset --products 1000 --days 365
```

Expected output (exact sales count may vary with format/version):

```text
{'status': 'seeded', 'products': 1000, 'inventory': 1000, 'sales': 355923}
DB path: ...\data\inventory.db
```

> The database is not stored in GitHub. Every teammate must generate it locally.
> For the smaller original demo instead, use `python scripts/init_db.py --reset --products 100 --days 90`.

---

## 6b. One-command start (backend + React frontend)

From the project root:

```powershell
.venv\Scripts\python.exe scripts\run_app.py
```

The launcher starts FastAPI on `127.0.0.1:8000`, the Vite dev server on
`127.0.0.1:5173`, and opens the browser. Press `Ctrl+C` to stop both safely.
If port 8000 is busy, pass `--backend-port 8010`.

Production mode (build React once, serve everything from FastAPI):

```powershell
.venv\Scripts\python.exe scripts\run_app.py --prod
```

Then open `http://127.0.0.1:8000`. The original `frontend/` remains available
when `FRONTEND_DIR` is not set.

### Chat and reporting

- **Chat** has a model selector, a Compare Models mode (sequential by default,
  parallel optional), persistent SQLite history, and Excel download buttons.
- **Benchmarking** supports single-strategy runs and a full experiment across
  Baseline, Optimized and Routed. Excel exports contain 12 analytical sheets
  with embedded charts.
- **Products** supports add/edit with unique-SKU validation.

---

## 7. Start the server (backend + dashboard)

```bash
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000
```

You should see:

```text
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

---

## 8. Open the app

| URL | What it is |
|---|---|
| http://127.0.0.1:8000 | Dashboard + chat UI |
| http://127.0.0.1:8000/docs | Interactive API docs |
| http://127.0.0.1:8000/api/health | Real health check |
| http://127.0.0.1:8000/health | Compatibility alias |

> `GET /health` is kept for monitors. The preferred endpoint is `/api/health`.

---

## 9. Use the chat (Arzo)

Open the chat panel and try:

- `Show inventory summary`
- `Which products are low in stock?`
- `Make a bar chart of the top sellers`
- `find me last 3 days of most selling book` → then `chart the above book`

Notes:

- Charts (bar / line / pie) render **inline in the chat**.
- The last 12 turns of the conversation are sent with each question, so follow-ups
  like "chart the above book" work.
- Small "used: …" chips show which tools the agent called.
- Answers come only from real database data — there is no fabricated fallback.

---

## 10. Stop the server

Press `Ctrl+C` in the terminal.

---

## 11. Optional: chat from the terminal

```bash
python scripts/chat_cli.py
```

Type a question, or `exit` to quit.

---

## 12. Optional: static / snapshot mode (no server)

Open `frontend/index.html` directly in a browser. It uses the bundled
`frontend/js/data.js`.

Regenerate the bundle after re-seeding the database:

```bash
python scripts/generate_products_html.py
```

In snapshot mode the chat uses the local intent engine (no LLM), so it works offline.

---

## 13. Run the tests

```bash
python -m pytest -q
```

Expected on `phase-5-dashboard`: `44 passed`.

---

## 14. Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: src` | Run the command from the project root (where `src/` lives). |
| venv activation blocked (Windows) | Use `.venv\Scripts\python.exe -m uvicorn ...`, or set the process execution policy (step 2). |
| Chat returns HTTP 502 / 401 | Check `LLM_API_KEY`, `LLM_BASE_URL`, and that the model is available on your account. |
| Database not found | Run `python scripts/init_db.py`; check `DATABASE_PATH` in `.env`. |
| Port 8000 already in use | Stop the old process, or start with `--port 8001`. |
| Changes to JS not showing | The server sends `Cache-Control: no-store`, so press `Ctrl+F5` once. |
