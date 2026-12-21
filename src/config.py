"""Central configuration loaded from environment variables / .env.

Production notes (FYP Roadmap §5):
- Every benchmark run records the exact runtime settings below
  (provider, base URL, model tags, temperature) so results are
  reproducible and comparable between Baseline and Optimized runs.
- No secret (API key) is ever logged or saved into benchmark files.
"""
from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root (parent of src/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

PROJECT_ROOT = _PROJECT_ROOT


def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _get_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _get_float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


def _get_json_dict(key: str) -> dict:
    raw = os.getenv(key, "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items()}
    except (TypeError, ValueError):
        pass
    return {}


# --- LLM provider (OpenAI-compatible) ---
# Supports any OpenAI-compatible endpoint: Ollama Cloud, Groq, OpenAI, etc.
# Switch providers by changing these values in .env (no code changes).
LLM_PROVIDER = _get("LLM_PROVIDER", _get("OLLAMA_PROVIDER", "ollama"))
LLM_BASE_URL = _get("LLM_BASE_URL", _get("OLLAMA_BASE_URL", "https://ollama.com/v1"))
LLM_API_KEY = _get("LLM_API_KEY", _get("OLLAMA_API_KEY", ""))
LLM_MODEL = _get("LLM_MODEL", _get("OLLAMA_MODEL", "llama3.2:3b"))
# Per-request timeout (seconds). Local models may need minutes for a cold
# start or a long tool-calling turn, so they get a separate, longer budget.
LLM_TIMEOUT = _get_int("LLM_TIMEOUT", 60)
LLM_LOCAL_TIMEOUT = _get_int("LLM_LOCAL_TIMEOUT", 300)
LLM_BENCHMARK_MODELS = [
    m.strip() for m in _get(
        "LLM_BENCHMARK_MODELS",
        _get("OLLAMA_BENCHMARK_MODELS", "qwen3:0.6b,qwen3:1.7b,qwen3:4b,llama3.2:1b,llama3.2:3b"),
    ).split(",") if m.strip()
]
LLM_CLOUD_MODELS = {
    # This project's configured Ollama Cloud candidate uses the bare tag
    # "beam"; additional bare cloud tags can be listed in .env.
    m.strip().lower() for m in _get("LLM_CLOUD_MODELS", "beam").split(",") if m.strip()
}

# Backward-compatible aliases (existing code / .env may use OLLAMA_* names)
OLLAMA_PROVIDER = LLM_PROVIDER
OLLAMA_BASE_URL = LLM_BASE_URL
OLLAMA_API_KEY = LLM_API_KEY
OLLAMA_MODEL = LLM_MODEL
OLLAMA_BENCHMARK_MODELS = LLM_BENCHMARK_MODELS

# --- Database ---
DATABASE_PATH = _get("DATABASE_PATH", "data/inventory.db")
if not os.path.isabs(DATABASE_PATH):
    DATABASE_PATH = str(PROJECT_ROOT / DATABASE_PATH)

# --- Inventory rules ---
DEFAULT_MIN_STOCK = _get_int("DEFAULT_MIN_STOCK", 20)
LOW_STOCK_ALERT_THRESHOLD = _get_int("LOW_STOCK_ALERT_THRESHOLD", 20)
REORDER_SAFETY_FACTOR = _get_float("REORDER_SAFETY_FACTOR", 1.5)
REORDER_LEAD_TIME_DAYS = _get_int("REORDER_LEAD_TIME_DAYS", 7)
MIN_REORDER_QTY = _get_int("MIN_REORDER_QTY", 10)
MAX_REORDER_QTY = _get_int("MAX_REORDER_QTY", 500)

# --- Forecasting ---
FORECAST_HORIZON_DAYS = _get_int("FORECAST_HORIZON_DAYS", 7)
FORECAST_VALIDATION_DAYS = _get_int("FORECAST_VALIDATION_DAYS", 14)
FORECAST_METHOD = _get("FORECAST_METHOD", "moving_average")

# --- Agent ---
AGENT_MAX_ITERATIONS = _get_int("AGENT_MAX_ITERATIONS", 8)
AGENT_TEMPERATURE = _get_float("AGENT_TEMPERATURE", 0.2)

# --- Benchmarking ---
# FYP PDF §5: five candidate models, frozen cases, paired Baseline vs
# Optimized runs, and full evidence logging (date, model tag, hardware,
# settings, case ID, output, measured values, errors).
BENCHMARK_REPEATS = _get_int("BENCHMARK_REPEATS", 3)
# Fair comparison: temperature 0 for reproducible runs; one warm-up call per
# model is excluded from the recorded results (model loading is not the task).
BENCHMARK_TEMPERATURE = _get_float("BENCHMARK_TEMPERATURE", 0.0)
BENCHMARK_WARMUP = _get_int("BENCHMARK_WARMUP", 1)
# Optional blended token price per model, USD per 1M tokens, as JSON:
#   BENCHMARK_MODEL_PRICES={"gpt-oss:20b": 0.15, "gemma4:31b": 0.2}
# When unset, cost columns stay empty and Pareto uses tokens/latency only.
BENCHMARK_MODEL_PRICES = _get_json_dict("BENCHMARK_MODEL_PRICES")
BENCHMARK_OUTPUT_DIR = _get("BENCHMARK_OUTPUT_DIR", "benchmark_results")
if not os.path.isabs(BENCHMARK_OUTPUT_DIR):
    BENCHMARK_OUTPUT_DIR = str(PROJECT_ROOT / BENCHMARK_OUTPUT_DIR)
# Clef is decision-only (System One), NOT a chat LLM. It is kept separate
# from the 5 chat candidates above; see src/benchmark/clef.py.
CLEF_MODEL = _get("CLEF_MODEL", _get("OLLAMA_CLEF_MODEL", "clef:27b"))


def build_run_metadata() -> dict:
    """Hardware + runtime snapshot recorded in every benchmark file.

    This is the 'machine + settings' evidence the PDF asks for.
    The API key is deliberately excluded.
    """
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
        "provider": LLM_PROVIDER,
        "base_url": LLM_BASE_URL,
        "default_model": LLM_MODEL,
        "temperature": AGENT_TEMPERATURE,
        "database_path": DATABASE_PATH,
        "forecast_horizon_days": FORECAST_HORIZON_DAYS,
        "model_prices_usd_per_1m": BENCHMARK_MODEL_PRICES,
        "benchmark_temperature": BENCHMARK_TEMPERATURE,
    }


# --- API ---
API_HOST = _get("API_HOST", "127.0.0.1")
API_PORT = _get_int("API_PORT", 8000)
