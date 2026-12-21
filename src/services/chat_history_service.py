"""Persistent chat history for single-model and multi-model conversations.

The tables are additive (``CREATE TABLE IF NOT EXISTS``) and live beside the
existing inventory tables. API keys are never stored here - only the model
identifier and provider name needed to explain a response.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from src.config import BENCHMARK_MODEL_PRICES
from src.database.connection import get_connection
from src.database.schema import ensure_schema


def _db():
    ensure_schema()
    return get_connection()


def _clean_title(title: str) -> str:
    text = " ".join((title or "").split())
    return (text[:72] or "New conversation")


def ensure_conversation(conversation_id: str, title: str = "", mode: str = "single") -> dict:
    conversation_id = (conversation_id or "").strip()
    if not conversation_id:
        raise ValueError("conversation_id is required.")
    conn = _db()
    try:
        row = conn.execute(
            "SELECT * FROM chat_conversations WHERE conversation_id = ?;",
            (conversation_id,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO chat_conversations (conversation_id, title, mode) VALUES (?, ?, ?);",
                (conversation_id, _clean_title(title), mode or "single"),
            )
        else:
            conn.execute(
                """UPDATE chat_conversations
                   SET updated_at = datetime('now'),
                       mode = ?,
                       title = CASE WHEN title = 'New conversation' AND ? <> '' THEN ? ELSE title END
                   WHERE conversation_id = ?;""",
                (mode or row["mode"], _clean_title(title) if title else "", _clean_title(title) if title else "", conversation_id),
            )
        conn.commit()
        saved = conn.execute(
            "SELECT * FROM chat_conversations WHERE conversation_id = ?;",
            (conversation_id,),
        ).fetchone()
        return dict(saved)
    finally:
        conn.close()


def request_exists(conversation_id: str, request_id: str, role: Optional[str] = None) -> bool:
    if not conversation_id or not request_id:
        return False
    conn = _db()
    try:
        if role:
            row = conn.execute(
                "SELECT 1 FROM chat_messages WHERE conversation_id = ? AND request_id = ? AND role = ? LIMIT 1;",
                (conversation_id, request_id, role),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT 1 FROM chat_messages WHERE conversation_id = ? AND request_id = ? LIMIT 1;",
                (conversation_id, request_id),
            ).fetchone()
        return row is not None
    finally:
        conn.close()


def request_model_exists(conversation_id: str, request_id: str, model: str) -> bool:
    if not conversation_id or not request_id:
        return False
    conn = _db()
    try:
        row = conn.execute(
            """SELECT 1 FROM chat_messages
               WHERE conversation_id = ? AND request_id = ? AND role = 'assistant' AND model = ?
               LIMIT 1;""",
            (conversation_id, request_id, model or ""),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def record_user_message(conversation_id: str, request_id: str, question: str) -> int:
    ensure_conversation(conversation_id, title=question)
    conn = _db()
    try:
        existing = conn.execute(
            "SELECT message_id FROM chat_messages WHERE conversation_id = ? AND request_id = ? AND role = 'user' LIMIT 1;",
            (conversation_id, request_id),
        ).fetchone()
        if existing:
            return int(existing["message_id"])
        cur = conn.execute(
            """INSERT INTO chat_messages
               (conversation_id, request_id, role, content, status)
               VALUES (?, ?, 'user', ?, 'success');""",
            (conversation_id, request_id, question),
        )
        conn.execute(
            "UPDATE chat_conversations SET updated_at = datetime('now') WHERE conversation_id = ?;",
            (conversation_id,),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def record_assistant_message(
    conversation_id: str,
    request_id: str,
    model: str,
    provider: str,
    answer: str,
    *,
    status: str = "success",
    latency_ms: Optional[float] = None,
    steps: Optional[int] = None,
    tools: Optional[list] = None,
    charts: Optional[list] = None,
    usage: Optional[dict] = None,
    error: str = "",
) -> int:
    usage = usage or {}
    tokens_in = usage.get("input_tokens")
    tokens_out = usage.get("output_tokens")
    tokens_total = usage.get("total_tokens")
    token_source = "actual" if tokens_total is not None else "missing"
    price = BENCHMARK_MODEL_PRICES.get(model)
    cost = round(tokens_total / 1_000_000 * price, 8) if (tokens_total is not None and price) else None
    conn = _db()
    try:
        existing = conn.execute(
            """SELECT message_id FROM chat_messages
               WHERE conversation_id = ? AND request_id = ? AND role = 'assistant' AND model = ?
               LIMIT 1;""",
            (conversation_id, request_id, model or ""),
        ).fetchone()
        if existing:
            return int(existing["message_id"])
        cur = conn.execute(
            """INSERT INTO chat_messages
               (conversation_id, request_id, role, content, model, provider, status,
                latency_ms, steps, tools_json, charts_json, tokens_in, tokens_out,
                tokens_total, token_source, cost_usd, error)
               VALUES (?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);""",
            (
                conversation_id,
                request_id,
                answer or "",
                model or "",
                provider or "",
                status,
                latency_ms,
                steps,
                json.dumps(tools or [], default=str),
                json.dumps(charts or [], default=str),
                tokens_in,
                tokens_out,
                tokens_total,
                token_source,
                cost,
                error or "",
            ),
        )
        conn.execute(
            "UPDATE chat_conversations SET updated_at = datetime('now') WHERE conversation_id = ?;",
            (conversation_id,),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def _row_dict(row) -> dict:
    item = dict(row)
    for key, target in (("tools_json", "tools"), ("charts_json", "charts")):
        try:
            item[target] = json.loads(item.pop(key) or "[]")
        except (ValueError, TypeError):
            item[target] = []
    return item


def list_conversations(limit: int = 50) -> list[dict]:
    conn = _db()
    try:
        rows = conn.execute(
            """SELECT c.*, COUNT(m.message_id) AS message_count,
                      GROUP_CONCAT(DISTINCT CASE WHEN m.role = 'assistant' THEN m.model END) AS model_list
               FROM chat_conversations c
               LEFT JOIN chat_messages m ON m.conversation_id = c.conversation_id
               GROUP BY c.conversation_id
               ORDER BY c.updated_at DESC
               LIMIT ?;""",
            (max(1, int(limit)),),
        ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["models"] = [m for m in (item.pop("model_list") or "").split(",") if m]
            out.append(item)
        return out
    finally:
        conn.close()


def get_conversation(conversation_id: str) -> Optional[dict]:
    conn = _db()
    try:
        conversation = conn.execute(
            "SELECT * FROM chat_conversations WHERE conversation_id = ?;",
            (conversation_id,),
        ).fetchone()
        if conversation is None:
            return None
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE conversation_id = ? ORDER BY message_id;",
            (conversation_id,),
        ).fetchall()
        return {**dict(conversation), "messages": [_row_dict(r) for r in rows]}
    finally:
        conn.close()


def delete_conversation(conversation_id: str) -> bool:
    conn = _db()
    try:
        cur = conn.execute(
            "DELETE FROM chat_conversations WHERE conversation_id = ?;",
            (conversation_id,),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def export_rows(conversation_id: Optional[str] = None) -> list[dict]:
    """Assistant response rows with their originating question."""
    conn = _db()
    try:
        where = "WHERE m.conversation_id = ?" if conversation_id else ""
        params: tuple = (conversation_id,) if conversation_id else ()
        rows = conn.execute(
            f"""SELECT m.*, c.title AS conversation_title, c.mode AS conversation_mode,
                       u.content AS question, u.created_at AS question_at
                FROM chat_messages m
                JOIN chat_conversations c ON c.conversation_id = m.conversation_id
                LEFT JOIN chat_messages u
                  ON u.request_id = m.request_id AND u.role = 'user'
                {where + ' AND ' if where else 'WHERE '} m.role = 'assistant'
                ORDER BY m.message_id;""",
            params,
        ).fetchall()
        return [_row_dict(r) for r in rows]
    finally:
        conn.close()


__all__ = [
    "ensure_conversation",
    "request_exists",
    "request_model_exists",
    "record_user_message",
    "record_assistant_message",
    "list_conversations",
    "get_conversation",
    "delete_conversation",
    "export_rows",
]
