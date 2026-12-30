import os
import re
import sqlite3
import time
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse

app = FastAPI()
client = httpx.Client(timeout=600)
OLLAMA = "http://localhost:11434/v1/chat/completions"
LOCAL_MODELS = {"llama3.2", "gemma4-64k"}
GEMINI = ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY")
ANTHROPIC = ("https://api.anthropic.com/v1/chat/completions", "ANTHROPIC_API_KEY")
CLOUD_MODELS = {
    "gemini-3.8-flash": GEMINI,
    "claude-haiku-5-5": ANTHROPIC,
}
BADGES = {
    os.environ["PRIVATE_KEY"]: "private",
    os.environ["GENERAL_KEY"]: "general",
}

def db():
    return sqlite3.connect("gateway.db", timeout=10)

with db() as conn:
    conn.execute("""CREATE TABLE IF NOT EXISTS requests (
        time TEXT DEFAULT (datetime('now', 'localtime')),
        badge TEXT, model TEXT, status INTEGER, seconds REAL,
        prompt_tokens INTEGER, completion_tokens INTEGER)""")

def log(badge, model, status, start, tail=b""):
    def count(name):
        found = re.findall(rb'"%s":\s*(\d+)' % name, tail)
        return int(found[-1]) if found else None

    row = (badge or "unknown", str(model), status, round(time.time() - start, 2),
           count(b"prompt_tokens"), count(b"completion_tokens"))
    print("badge=%s model=%s status=%s seconds=%s" % row[:4])
    with db() as conn:
        conn.execute("""INSERT INTO requests
            (badge, model, status, seconds, prompt_tokens, completion_tokens)
            VALUES (?, ?, ?, ?, ?, ?)""", row)

@app.post("/v1/chat/completions")
def chat(body: dict, authorization: str = Header("")):
    start = time.time()
    badge = BADGES.get(authorization.removeprefix("Bearer "))
    model = body.get("model")

    def reject(status, message):
        log(badge, model, status, start)
        raise HTTPException(status, message)

    if badge is None:
        reject(401, "Unknown badge")
    if model in LOCAL_MODELS:
        url, headers = OLLAMA, {}
    elif badge != "general":
        reject(403, "Blocked: private badge is local only")
    elif model not in CLOUD_MODELS:
        reject(400, "Model is not on the gateway's list")
    else:
        url, key_name = CLOUD_MODELS[model]
        key = os.environ.get(key_name)
        if not key:
            reject(503, f"{key_name} is not set")
        headers = {"Authorization": f"Bearer {key}"}

    if body.get("stream"):
        body["stream_options"] = {"include_usage": True}
    try:
        r = client.send(client.build_request("POST", url, json=body, headers=headers), stream=True)
    except httpx.HTTPError:
        reject(502, "Can't reach the model provider")

    def relay():
        tail = b""
        try:
            for chunk in r.iter_bytes():
                tail = (tail + chunk)[-4000:]
                yield chunk
        finally:
            r.close()
            log(badge, model, r.status_code, start, tail)

    return StreamingResponse(relay(), r.status_code,
                             media_type=r.headers.get("content-type"))
