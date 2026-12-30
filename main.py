import os
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

app = FastAPI()
client = httpx.Client(timeout=600)
OLLAMA = "http://localhost:11434/v1/chat/completions"
LOCAL_MODELS = {"llama3.2", "gemma4-64k"}
BADGES = {
    os.environ["PRIVATE_KEY"]: "private",
    os.environ["GENERAL_KEY"]: "general",
}

@app.post("/v1/chat/completions")
def chat(body: dict, authorization: str = Header("")):
    badge = BADGES.get(authorization.removeprefix("Bearer "))
    model = body.get("model")
    print(f"badge={badge} model={model}")

    if badge is None:
        raise HTTPException(401, "Unknown badge")

    if model in LOCAL_MODELS:
        r = client.send(client.build_request("POST", OLLAMA, json=body), stream=True)
        return StreamingResponse(
            r.iter_bytes(),
            status_code=r.status_code,
            media_type=r.headers.get("content-type"),
            background=BackgroundTask(r.close),
        )

    if badge == "general":
        raise HTTPException(501, "Allowed, but cloud isn't connected yet")

    raise HTTPException(403, "Blocked: private badge is local only")
