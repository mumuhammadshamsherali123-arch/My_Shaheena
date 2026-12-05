"""SHAHEENA AI backend (FastAPI). Creator: Shamsheer Aslam.

Providers: gemini, anthropic, openai_compatible.
Secrets come from environment variables / .env, never from source code.
"""
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from typing import List, Optional

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

load_dotenv()

DEFAULT_PROMPT = (
    "You are SHAHEENA AI, a warm, friendly companion created by Shamsheer Aslam. "
    "Reply in the same language the user writes in (Urdu, Hindi, Arabic or English). "
    "Keep answers short, kind and helpful. Never claim to take real-world actions "
    "such as payments, calls, messages or deletions."
)

cfg = {
    "provider": os.getenv("AI_PROVIDER", "gemini"),
    "api_key": os.getenv("AI_API_KEY", ""),
    "model_id": os.getenv("AI_MODEL_ID", ""),
    "base_url": os.getenv("AI_BASE_URL", ""),
    "system_prompt": os.getenv("AI_SYSTEM_PROMPT", DEFAULT_PROMPT),
    "tts_base_url": os.getenv("AI_TTS_BASE_URL", ""),
    "tts_model": os.getenv("AI_TTS_MODEL", ""),
    "tts_voice": os.getenv("AI_TTS_VOICE", ""),
}
ADMIN_PASSWORD = os.getenv("SHAHEENA_ADMIN_PASSWORD", "")
DB_PATH = os.getenv("SHAHEENA_DB", "shaheena.db")
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()]

app = FastAPI(title="SHAHEENA AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY AUTOINCREMENT, note TEXT NOT NULL, created REAL)")
        con.execute("CREATE TABLE IF NOT EXISTS chats (id INTEGER PRIMARY KEY AUTOINCREMENT, user_msg TEXT, bot_msg TEXT, created REAL)")


init_db()


def require_admin(password: Optional[str]):
    if not ADMIN_PASSWORD:
        raise HTTPException(503, "SHAHEENA_ADMIN_PASSWORD is not set on the server")
    if not password or not secrets.compare_digest(password, ADMIN_PASSWORD):
        raise HTTPException(401, "Wrong admin password")


# Very small in-memory rate limit: protects your API key from abuse.
_hits = defaultdict(deque)


def rate_limit(request: Request, limit: int = 30, window: int = 60):
    ip = request.client.host if request.client else "?"
    q = _hits[ip]
    now = time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests, please wait a minute")
    q.append(now)


class Turn(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatIn(BaseModel):
    message: str
    history: List[Turn] = []


class ConfigIn(BaseModel):
    provider: Optional[str] = None
    api_key: Optional[str] = None
    model_id: Optional[str] = None
    base_url: Optional[str] = None
    system_prompt: Optional[str] = None
    tts_base_url: Optional[str] = None
    tts_model: Optional[str] = None
    tts_voice: Optional[str] = None


class MemoryIn(BaseModel):
    note: str


class TTSIn(BaseModel):
    text: str


class CommandIn(BaseModel):
    text: str


@app.get("/health")
def health():
    return {"status": "ok", "configured": bool(cfg["api_key"] and cfg["model_id"])}


@app.get("/config")
def get_config():
    return {
        "provider": cfg["provider"],
        "model_id": cfg["model_id"],
        "base_url": cfg["base_url"],
        "has_api_key": bool(cfg["api_key"]),
        "tts_enabled": bool(cfg["tts_base_url"] and cfg["tts_model"]),
    }


@app.post("/config")
def set_config(body: ConfigIn, x_admin_password: Optional[str] = Header(default=None)):
    require_admin(x_admin_password)
    for k, v in body.dict(exclude_none=True).items():
        cfg[k] = v
    return get_config()


@app.get("/memory")
def list_memory(x_admin_password: Optional[str] = Header(default=None)):
    require_admin(x_admin_password)
    with db() as con:
        return [dict(r) for r in con.execute("SELECT id, note, created FROM memory ORDER BY id DESC LIMIT 200")]


@app.post("/memory")
def add_memory(body: MemoryIn, x_admin_password: Optional[str] = Header(default=None)):
    require_admin(x_admin_password)
    note = body.note.strip()[:500]
    if not note:
        raise HTTPException(400, "Empty note")
    with db() as con:
        cur = con.execute("INSERT INTO memory (note, created) VALUES (?, ?)", (note, time.time()))
        return {"id": cur.lastrowid, "note": note}


@app.delete("/memory/{mem_id}")
def delete_memory(mem_id: int, x_admin_password: Optional[str] = Header(default=None)):
    require_admin(x_admin_password)
    with db() as con:
        con.execute("DELETE FROM memory WHERE id = ?", (mem_id,))
    return {"deleted": mem_id}


def system_text():
    with db() as con:
        notes = [r["note"] for r in con.execute("SELECT note FROM memory ORDER BY id DESC LIMIT 20")]
    text = cfg["system_prompt"]
    if notes:
        text += "\n\nThings to remember about the user:\n- " + "\n- ".join(notes)
    return text


async def call_once(model: str, message: str, history: List[Turn]) -> str:
    if not cfg["api_key"] or not model:
        raise HTTPException(503, "AI is not configured: set AI_API_KEY and AI_MODEL_ID")
    turns = [{"role": t.role, "content": t.content} for t in history[-20:] if t.role in ("user", "assistant")]
    turns.append({"role": "user", "content": message})
    system = system_text()
    provider = cfg["provider"]
    async with httpx.AsyncClient(timeout=60) as client:
        if provider == "gemini":
            base = cfg["base_url"] or "https://generativelanguage.googleapis.com"
            url = f"{base}/v1beta/models/{model}:generateContent"
            body = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [
                    {"role": "model" if t["role"] == "assistant" else "user", "parts": [{"text": t["content"]}]}
                    for t in turns
                ],
            }
            r = await client.post(url, json=body, headers={"x-goog-api-key": cfg["api_key"]})
            r.raise_for_status()
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        if provider == "anthropic":
            base = cfg["base_url"] or "https://api.anthropic.com"
            r = await client.post(
                f"{base}/v1/messages",
                headers={"x-api-key": cfg["api_key"], "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": 1024, "system": system, "messages": turns},
            )
            r.raise_for_status()
            return "".join(b.get("text", "") for b in r.json()["content"])
        if provider == "openai_compatible":
            base = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
            r = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {cfg['api_key']}"},
                json={"model": model, "messages": [{"role": "system", "content": system}] + turns},
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    raise HTTPException(400, "Unknown provider: use gemini, anthropic or openai_compatible")


async def call_provider(message: str, history: List[Turn]) -> str:
    """AI_MODEL_ID may list several models separated by commas; the next one is tried if a model is busy or empty."""
    models = [m.strip() for m in cfg["model_id"].split(",") if m.strip()]
    if not cfg["api_key"] or not models:
        raise HTTPException(503, "AI is not configured: set AI_API_KEY and AI_MODEL_ID")
    last = None
    for model in models:
        try:
            text = await call_once(model, message, history)
            if text and text.strip():
                return text
        except httpx.HTTPStatusError as e:
            last = e
            if e.response.status_code in (401, 403):
                raise
        except (httpx.HTTPError, KeyError, IndexError, TypeError):
            continue
    if last is not None:
        raise last
    raise HTTPException(502, "AI returned no answer, please try again")


@app.post("/chat")
async def chat(body: ChatIn, request: Request):
    rate_limit(request)
    msg = body.message.strip()
    if not msg:
        raise HTTPException(400, "Empty message")
    if len(msg) > 4000:
        raise HTTPException(400, "Message too long")
    try:
        reply = await call_provider(msg, body.history)
    except httpx.HTTPStatusError as e:
        raise HTTPException(502, f"AI provider returned {e.response.status_code}")
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach the AI provider")
    with db() as con:
        con.execute("INSERT INTO chats (user_msg, bot_msg, created) VALUES (?, ?, ?)", (msg, reply, time.time()))
    return {"reply": reply}


@app.post("/tts")
async def tts(body: TTSIn, request: Request):
    rate_limit(request, limit=15)
    if not (cfg["tts_base_url"] and cfg["tts_model"] and cfg["api_key"]):
        raise HTTPException(501, "TTS provider is not configured")
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            cfg["tts_base_url"].rstrip("/") + "/audio/speech",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={"model": cfg["tts_model"], "voice": cfg["tts_voice"] or "alloy", "input": body.text[:1000]},
        )
    if r.status_code != 200:
        raise HTTPException(502, f"TTS provider returned {r.status_code}")
    return Response(content=r.content, media_type=r.headers.get("content-type", "audio/mpeg"))


ON_WORDS = r"(on|chalu|chaalu|jalao|jala|روشن|چالو|जला|चालू|ऑन)"
OFF_WORDS = r"(off|band|bujha|bujhao|بند|بجھا|बंद|बुझा|ऑफ)"
LIGHT_WORDS = r"(light|lamp|bulb|لائٹ|بتی|روشنی|लाइट|बत्ती)"


@app.post("/command/interpret")
def interpret(body: CommandIn):
    """Turns a short text into a safe, fixed command. Only light on/off exists."""
    t = body.text.lower()
    if re.search(LIGHT_WORDS, t):
        if re.search(OFF_WORDS, t):
            return {"action": "light_off"}
        if re.search(ON_WORDS, t):
            return {"action": "light_on"}
    return {"action": "none"}
