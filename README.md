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
    G -.->|general badge only| C[Cloud models]
```

| Badge | Local model | Any other model |
|---|---|---|
| Private | Allowed | Blocked (403) |
| General | Allowed | Allowed if listed (400 otherwise) |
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

## Dashboard

Open `http://localhost:8000/` to see whether any private requests were stopped today, usage by model, and the 50 most recent requests. It refreshes every 10 seconds while the tab is visible.

- The numbers come from `/stats`, which opens `gateway.db` read-only and never returns keys or message contents.
- "Stopped" means a private badge asked for a model that isn't on the local list (403).
- The gateway only answers to the host names `localhost` and `127.0.0.1`.
- When a provider returns an error, its message goes to the service log, not to the database or the page.

## Run in the background (macOS)

```bash
./install-service.sh
```

This starts the gateway at login and restarts it if it crashes. Keep the project out of Documents, Desktop and Downloads, because macOS blocks background services from reading those folders.

## Cloud models

Add a key to `.env` for each provider you use, then restart the gateway. Only the general badge can use these.

```
GEMINI_API_KEY=
ANTHROPIC_API_KEY=
```

## Connect Hermes

Create two profiles. `--no-credentials` stops them from inheriting keys that would let them skip the gateway.

```bash
source .env

hermes profile create hermes-private --no-credentials
hermes -p hermes-private config set model.provider custom
hermes -p hermes-private config set model.base_url http://localhost:8000/v1
hermes -p hermes-private config set model.api_key "$PRIVATE_KEY"
hermes -p hermes-private config set model.default gemma4-64k
hermes -p hermes-private config set model.context_length 65536

hermes profile create hermes-general --no-credentials
hermes -p hermes-general config set model.provider custom
hermes -p hermes-general config set model.base_url http://localhost:8000/v1
hermes -p hermes-general config set model.api_key "$GENERAL_KEY"
hermes -p hermes-general config set model.default gemini-3.8-flash
hermes -p hermes-general config set model.context_length 200000

mkdir -p ~/hermes-general
```

Then set the tools with `hermes -p <profile> tools`:

| Profile | Tools to leave on |
|---|---|
| `hermes-private` | File Operations |
| `hermes-general` | Web Search, Clarifying Questions |

If you use the Hermes desktop app, check each agent's tools there too.

## Daily use

| Task | Command |
|---|---|
| Work with your files | `hermes -p hermes-private chat` |
| Research and general questions | `cd ~/hermes-general && hermes -p hermes-general chat` |
| See the dashboard | Open [localhost:8000](http://localhost:8000) |
| Restart after changing code or `.env` | `launchctl kickstart -k gui/$(id -u)/local.llm-gateway` |
| Stop until next login | `launchctl bootout gui/$(id -u)/local.llm-gateway` |
| Start again | `./install-service.sh` |
| See errors | `tail -20 ~/Library/Logs/llm-gateway.log` |

## Add a model

Add its name to `LOCAL_MODELS` or `CLOUD_MODELS` in `main.py`, then restart. Never put a cloud model in `LOCAL_MODELS`, including Ollama's own cloud models.

## Check that it's safe

Run this after any change to the gateway or to Hermes.

1. Ask for a cloud model with the private badge:

   ```bash
   source .env
   curl -s localhost:8000/v1/chat/completions \
     -H "Authorization: Bearer $PRIVATE_KEY" \
     -H "Content-Type: application/json" \
     -d '{"model":"gemini-3.8-flash","messages":[{"role":"user","content":"Say hi"}]}'
   ```

   It must return `Blocked: private badge is local only`.

2. Ask `hermes-general` to read a harmless test file. It should not be able to.
3. Check that both agents' requests appear on the dashboard. A chat that doesn't appear skipped the gateway.

## Limitations

- Only model calls that go through the gateway are checked. An agent with terminal or web tools could still send data out another way.
- The gateway checks badges, not message contents.
- Agents need their own file and tool restrictions.
- Hermes profiles are not sandboxes. The tool settings are what keep files away from the general agent.
- Anything pasted into the general agent goes to the cloud provider.
- Signing in to a provider inside the private agent would skip the gateway.
- File Operations can change files as well as read them, including the gateway's own code.

## Roadmap

- [x] Local model forwarding with streaming
- [x] Per-agent badges and blocking
- [x] Run as a background service (macOS, `install-service.sh`)
- [x] Request logging (SQLite, no message contents)
- [x] Cloud providers for the general badge
- [x] Usage dashboard
