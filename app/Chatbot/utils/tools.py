"""Chat tool definitions (OpenAI function calling) + tool loop.
farm_id is NEVER a model argument: it comes from ToolContext, verified server-side.
"""
import json
import os
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Awaitable, Callable

from prompts import REFUSAL, build_chat_system_prompt

MODEL = os.getenv("LLM_MODEL", "set-in-env")   # OpenAI in prod, Ollama model name in dev
MAX_TOOL_ROUNDS = 2
MAX_ROWS = 20
HISTORY_LIMIT = 6

PERIODS = ["today", "last_7_days", "last_30_days", "this_month", "last_month", "this_year"]
SPECIES = ["swine", "chicken", "cattle", "goat", "duck"]  # match your species table


def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties,
                       "required": required or [], "additionalProperties": False}}}


_species = {"type": "string", "enum": SPECIES, "description": "Optional species filter."}
_period = {"type": "string", "enum": PERIODS, "description": "Time window."}

TOOLS = [
    _fn("get_herd_summary",
        "Counts of animals on the farm. Use for 'how many' questions about the herd.",
        {"species": _species,
         "group_by": {"type": "string", "enum": ["species", "breed", "sex", "record_type"],
                      "description": "record_type = individual vs batch."}}),
    _fn("find_animal_or_group",
        "Look up one animal or batch by name, tag or label and return its details.",
        {"query": {"type": "string", "description": "Name, tag or batch label, e.g. 'batch 3'."},
         "kind": {"type": "string", "enum": ["animal", "group", "any"]}},
        ["query"]),
    _fn("get_lifecycle_events",
        "Births, deaths, sales/exits and other recorded lifecycle events.",
        {"event_type": {"type": "string", "enum": ["birth", "death", "exit", "all"]},
         "period": _period, "species": _species},
        ["period"]),
    _fn("get_health_observations",
        "Recorded health observations and symptoms, with the most common symptoms.",
        {"status": {"type": "string", "enum": ["open", "resolved", "all"]},
         "period": _period, "species": _species,
         "symptom": {"type": "string", "description": "Optional symptom name filter."}},
        ["period"]),
    _fn("get_vaccination_status",
        "Vaccination and deworming/treatment schedules and what is overdue or due soon.",
        {"status": {"type": "string", "enum": ["overdue", "due_soon", "completed", "all"]},
         "days_ahead": {"type": "integer", "minimum": 1, "maximum": 60,
                        "description": "Window for due_soon. Default 7."},
         "species": _species},
        ["status"]),
]


def period_to_range(period: str, today: date) -> tuple[date, date]:
    if period == "today":
        return today, today
    if period == "last_7_days":
        return today - timedelta(days=6), today
    if period == "last_30_days":
        return today - timedelta(days=29), today
    if period == "this_month":
        return today.replace(day=1), today
    if period == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if period == "this_year":
        return today.replace(month=1, day=1), today
    raise ValueError(f"unknown period: {period}")


@dataclass
class ToolContext:
    farm_id: str
    db: Any          # Supabase client created with the USER's JWT, so RLS applies
    today: date


# --- Handlers: fill the TODOs with your own queries. Always filter deleted_at IS NULL,
# --- always filter by ctx.farm_id, always cap rows at MAX_ROWS, return plain dicts.

async def get_herd_summary(ctx: ToolContext, species: str | None = None, group_by: str = "species") -> dict:
    # TODO: query animal + animal_group (+ species/breed) for ctx.farm_id
    return {"total_heads": 0, "rows": []}


async def find_animal_or_group(ctx: ToolContext, query: str, kind: str = "any") -> dict:
    # TODO: ilike search on label/tag/name; return up to 5 matches
    return {"matches": []}


async def get_lifecycle_events(ctx: ToolContext, period: str, event_type: str = "all", species: str | None = None) -> dict:
    start, end = period_to_range(period, ctx.today)
    # TODO: query lifecycle_event between start and end
    return {"start": start.isoformat(), "end": end.isoformat(), "total": 0, "rows": []}


async def get_health_observations(ctx: ToolContext, period: str, status: str = "all",
                                  species: str | None = None, symptom: str | None = None) -> dict:
    start, end = period_to_range(period, ctx.today)
    # TODO: health_observation + observation_symptom + symptom
    return {"start": start.isoformat(), "end": end.isoformat(), "total": 0, "top_symptoms": [], "rows": []}


async def get_vaccination_status(ctx: ToolContext, status: str, days_ahead: int = 7, species: str | None = None) -> dict:
    # TODO: vaccination_schedule vs vaccination_record (+ treatment_schedule)
    return {"status": status, "total": 0, "rows": []}


HANDLERS: dict[str, Callable[..., Awaitable[dict]]] = {
    "get_herd_summary": get_herd_summary,
    "find_animal_or_group": find_animal_or_group,
    "get_lifecycle_events": get_lifecycle_events,
    "get_health_observations": get_health_observations,
    "get_vaccination_status": get_vaccination_status,
}


async def run_tool(name: str, args: dict, ctx: ToolContext) -> dict:
    handler = HANDLERS.get(name)
    if handler is None:
        return {"error": "unknown_tool"}
    try:
        args = {k: v for k, v in args.items() if k != "farm_id"}  # never trust model-supplied farm_id
        result = await handler(ctx, **args)
    except TypeError:
        return {"error": "bad_arguments"}
    except Exception:
        return {"error": "tool_failed"}
    if isinstance(result.get("rows"), list):
        result["rows"] = result["rows"][:MAX_ROWS]
    return result


async def chat(client, history: list[dict], ctx: ToolContext, language: str) -> str:
    """client = openai.AsyncOpenAI(base_url=... for Ollama in dev). history = [{'role','content'}, ...] from the client."""
    convo = [{"role": "system", "content": build_chat_system_prompt(language, ctx.today)}]
    convo += [m for m in history[-HISTORY_LIMIT:] if m["role"] in ("user", "assistant")]
    for _ in range(MAX_TOOL_ROUNDS + 1):
        resp = await client.chat.completions.create(
            model=MODEL, messages=convo, tools=TOOLS, temperature=0.2, max_tokens=500)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content or REFUSAL.get(language, REFUSAL["en"])
        convo.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            result = await run_tool(call.function.name, args, ctx)
            convo.append({"role": "tool", "tool_call_id": call.id,
                          "content": json.dumps(result, default=str)})
    return REFUSAL.get(language, REFUSAL["en"])
