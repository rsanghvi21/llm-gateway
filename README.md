# LLM Gateway

A small gateway that stops an AI agent with access to private files from using cloud models.

## Why

AI agents put file contents into the prompts they send. If an agent that can read your files is pointed at a cloud model by mistake, those files leave your machine. This gateway turns that mistake into an error.

## How it works

Each agent gets its own key, called a badge. The gateway checks the badge and the requested model before forwarding anything.

```mermaid
flowchart LR
    P[Private agent] --> G{Gateway}
    N[General agent] --> G
    G -->|local models| O[Ollama]
    G -.->|general badge only, planned| C[Cloud models]
```

| Badge | Local model | Any other model |
|---|---|---|
| Private | Allowed | Blocked (403) |
| General | Allowed | Permitted, not connected yet (501) |
| Unknown | Rejected (401) | Rejected (401) |

Local models are on an explicit allowlist, so an unrecognized model is never treated as local.

## Stack

Python, FastAPI, httpx, Ollama. Tested with Hermes Agent on macOS.

## Setup

Requires Python 3 and [Ollama](https://ollama.com).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

ollama pull gemma4:12b
ollama create gemma4-64k -f Modelfile

echo "PRIVATE_KEY=private-$(openssl rand -hex 16)" > .env
echo "GENERAL_KEY=general-$(openssl rand -hex 16)" >> .env

uvicorn main:app --env-file .env
```

## Usage

The gateway accepts OpenAI-style chat completion requests at `http://localhost:8000/v1`.

```bash
source .env
curl localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $PRIVATE_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma4-64k","messages":[{"role":"user","content":"Say hi"}]}'
```

Asking for a non-local model with the private badge returns:

```json
{"detail":"Blocked: private badge is local only"}
```

## Limitations

- Only model calls that go through the gateway are checked. An agent with terminal or web tools could still send data out another way.
- The gateway checks badges, not message contents.
- Agents need their own file and tool restrictions.

## Roadmap

- [x] Local model forwarding with streaming
- [x] Per-agent badges and blocking
- [ ] Run as a background service
- [x] Request logging (SQLite, no message contents)
- [ ] Cloud providers for the general badge
- [ ] Usage dashboard
