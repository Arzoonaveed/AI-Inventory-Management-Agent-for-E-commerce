"""Request/response models for the InventraAI API."""
from __future__ import annotations

from typing import List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class ChatTurn(BaseModel):
    role: str = Field(default="user", pattern="^(user|agent|assistant)$")
    text: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000, description="User question for the agent")
    history: list[ChatTurn] = Field(
        default_factory=list,
        max_length=40,
        description="Earlier turns of this conversation, oldest first (for follow-ups)",
    )
    model: Optional[str] = Field(default=None, max_length=200, description="Exact configured model identifier; defaults to the active model")
    conversation_id: Optional[str] = Field(default=None, max_length=120, description="Persist this turn under an existing conversation")
    request_id: Optional[str] = Field(default=None, max_length=120, description="Idempotency id for one question")


class ChatResponse(BaseModel):
    answer: str
    tools: list[str] = Field(default_factory=list, description="Tools the agent called, in order")
    charts: list[dict] = Field(default_factory=list, description="Chart specs produced by chart tools")
    steps: int = 0
    latency_ms: float = 0.0
    model: str = ""
    provider: str = ""
    usage: dict = Field(default_factory=dict)
    conversation_id: Optional[str] = None
    request_id: Optional[str] = None
    persisted: bool = False
    persistence_error: str = ""


class ChatCompareRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=40)
    models: list[str] = Field(min_length=1, max_length=8, description="Exact configured model identifiers")
    execution: str = Field(default="sequential", pattern="^(sequential|parallel)$")
    conversation_id: Optional[str] = Field(default=None, max_length=120)
    request_id: Optional[str] = Field(default=None, max_length=120)


class ChatCompareResult(BaseModel):
    model: str
    provider: str = ""
    status: str = "success"
    answer: str = ""
    tools: list[str] = Field(default_factory=list)
    charts: list[dict] = Field(default_factory=list)
    steps: int = 0
    latency_ms: float = 0.0
    usage: dict = Field(default_factory=dict)
    error: str = ""
    persisted: bool = False


class ChatCompareResponse(BaseModel):
    question: str
    execution: str
    conversation_id: Optional[str] = None
    request_id: Optional[str] = None
    results: list[ChatCompareResult] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: str
    model: str
    database_ready: bool
    live_mode: bool = True


class BenchmarkPrompt(BaseModel):
    id: str
    question: str
    category: str
    expected_tools: list[str] = Field(default_factory=list)
    expected_any: List[List[str]] = Field(default_factory=list, description="Optional alternative tool groups; each group needs ≥1 call")
    notes: str = ""


class BenchmarkConfig(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    models: list[str] = Field(default_factory=list)
    model_metadata: list[dict] = Field(default_factory=list, description="Central registry entries (provider, parameter size, eligibility)")
    default_model: str = ""
    provider: str = ""
    base_url: str = ""
    prompts: list[BenchmarkPrompt] = Field(default_factory=list)
    repeats_default: int = 1
    modes: list[str] = Field(default_factory=lambda: ["baseline", "optimized"], description="Paired run modes (FYP PDF §5)")
    metadata: dict = Field(default_factory=dict, description="Hardware + settings snapshot for evidence")
    default_suite: str = "v2"
    suites: dict = Field(default_factory=dict, description="Available suites; key -> name/description/prompt_count")


class BenchmarkRunRequest(BaseModel):
    # Optional[...] instead of `| None` for Python 3.9 + pydantic compat
    models: Optional[List[str]] = Field(default=None, description="Exact model identifiers; defaults to the central registry list")
    prompt_ids: Optional[List[str]] = Field(default=None, description="Prompt ids to run; defaults to all 20")
    custom_questions: Optional[List[str]] = Field(
        default=None,
        max_length=5,
        description="Ad hoc questions to run instead of the frozen suite",
    )
    repeats: int = Field(default=1, ge=1, le=5)
    mode: str = Field(default="baseline", pattern="^(baseline|optimized|routed)$", description="Strategy for a single-strategy run")
    modes: Optional[List[str]] = Field(
        default=None,
        max_length=3,
        description="Run a full experiment across these strategies (e.g. baseline, optimized, routed)",
    )
    suite: str = Field(default="v2", pattern="^(v1|v2)$", description="v1 = legacy router; v2 = complex inventory decisions")


class ClefCheckRequest(BaseModel):
    state: Union[str, dict, list] = Field(description="Text/JSON to judge (e.g. a reorder case)")
    questions: dict = Field(description="{name: {type: choice|noul|score, instructions, criteria}}")
