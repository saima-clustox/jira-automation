# Jira AI Test Automation — Proof of Concept

Automate QA workflows in **Jira Cloud** by connecting board status changes to a local AI service and executable browser tests. When a developer moves a ticket through the workflow, the system generates Selenium/pytest scripts from the ticket description, runs them against the target URL, and files **Bug** issues for failures—without hardcoding application URLs or test scope in the codebase.

---

## Overview

| Capability | Trigger (Jira status) | Outcome |
|------------|----------------------|---------|
| **Generate tests** | Move ticket to **To Do** | AI writes `test_{ISSUE_KEY}.py`, attaches it to the ticket, adds a comment |
| **Execute tests** | Move ticket to **Ready to Dev** | pytest + headless Chrome runs the script; Story gets a report; each failure becomes a linked **Bug** |

**Design principle:** The target website URL and what to verify live **only in the Jira ticket description**. The application reads that text at runtime—nothing is baked into the Python source.

---

## Architecture

```mermaid
flowchart TB
    subgraph external [External]
        Jira[Jira Cloud]
        Site[Target website]
    end

    subgraph local [Your machine / server]
        Ngrok[ngrok tunnel]
        API[FastAPI :8000]
        WH[webhook_handler]
        JC[jira_client]
        LLM[llm_service]
        TR[test_runner]
        Ollama[Ollama :11434]
        Pytest[pytest + Chrome]
    end

    Jira -->|POST webhook| Ngrok
    Ngrok --> API
    API --> WH
    WH -->|To Do| JC
    JC --> LLM
    LLM --> Ollama
    LLM --> JC
    WH -->|Ready to Dev| JC
    JC --> TR
    TR --> Pytest
    Pytest --> Site
    TR --> JC
    JC --> Jira
```

### Request flow (simplified)

```
Jira (status change)
  → ngrok → POST /webhook/jira (main.py)
  → webhook_handler.py (route by status)
       ├─ TO DO:      jira_client → llm_service → Ollama → attach .py + comment
       └─ READY TO DEV: jira_client → test_runner → pytest/Chrome → comments + Bugs
```

### Components

| Component | Role |
|-----------|------|
| **Jira webhook** | Notifies the app when an issue is updated (configured in Jira admin). |
| **ngrok** | Exposes local port 8000 to the internet so Jira Cloud can reach the webhook. Does not call Ollama or run tests. |
| **`app/main.py`** | FastAPI entry point; receives webhook JSON and delegates to the handler. |
| **`app/webhook_handler.py`** | Parses status changes, runs Flow 1 or Flow 2, prevents duplicate processing. |
| **`app/jira_client.py`** | Jira REST API: read issues, attach/download files, comments, create Bugs, link issues. |
| **`app/llm_service.py`** | OpenAI-compatible chat API to **Ollama** (or LM Studio); generates Python test code from ticket text. |
| **`app/test_runner.py`** | Saves generated tests to disk, runs `pytest`, parses results into a report. |
| **`app/config.py`** | Loads settings from `.env` (Jira credentials, LLM URL, status names). |
| **Ollama** | Local LLM used **only** when generating tests (Flow 1). |
| **pytest + Selenium** | Used **only** when executing tests (Flow 2); opens the URL from the generated file. |

---

## Technology stack

- **Python 3.8+** with FastAPI and uvicorn
- **httpx** — async HTTP to Jira
- **OpenAI Python SDK** — compatible with Ollama’s `/v1/chat/completions` endpoint
- **Ollama** (recommended) or LM Studio — local LLM, no paid API required for generation
- **Selenium + pytest + Google Chrome** — real browser test execution
- **ngrok** — webhook tunnel for local development
- **Jira Cloud** — SCRUM/Kanban board, **Bug** issue type, REST API + webhooks

---

## Prerequisites

Before setup, ensure you have:

1. **Python 3.8+** and `pip`
2. **Jira Cloud** project with API token ([Atlassian API tokens](https://id.atlassian.com/manage-profile/security/api-tokens))
3. **Bug** issue type enabled on the project (for failed-test tickets)
4. **Ollama** installed with a model (e.g. `llama3.1`) — see [Using Ollama](#using-ollama-recommended)
5. **Google Chrome** or Chromium (for headless Selenium)
6. **ngrok** account and CLI ([ngrok](https://ngrok.com))

---

## Quick start

### 1. Clone and install dependencies

```bash
cd jira
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your Jira site, email, API token, LLM URL, and board status names. Status values must match your Jira columns (case-insensitive), for example:

```env
JIRA_BASE_URL=https://yoursite.atlassian.net
JIRA_EMAIL=you@example.com
JIRA_API_TOKEN=your-api-token

LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1

JIRA_TODO_STATUS=TO DO
JIRA_READY_TO_DEV_STATUS=READY TO DEV
```

### 3. Start services

**Terminal 1 — application**

```bash
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Verify: `curl http://localhost:8000/health`

**Terminal 2 — ngrok**

```bash
ngrok http 8000
```

Copy the HTTPS forwarding URL (e.g. `https://abc123.ngrok-free.app`).

**Ollama** (if not already running as a service)

```bash
ollama serve
# In another shell: ollama pull llama3.1
```

Verify: `curl http://localhost:11434/api/tags`

### 4. Configure Jira webhook

1. Jira → **Settings** → **System** → **WebHooks** (or your site’s webhook admin URL).
2. **Create webhook**
   - **URL:** `https://YOUR-NGROK-URL/webhook/jira`
   - **Events:** **Issue updated** only
3. Save.

### 5. Run a test ticket

Use the sample in [`TEST_TICKET_EXAMPLE.md`](TEST_TICKET_EXAMPLE.md): create a Story with a **Website:** URL and numbered checks in the description, then:

1. Move to **To Do** → wait ~2–4 minutes → attachment `test_SCRUM-XX.py` + comment  
2. Move to **Ready to Dev** → wait ~3–5 minutes → test report comments + Bug tickets for failures  

---

## Demo script (presentation)

Use this sequence when demonstrating to stakeholders.

| Step | Action | What to show |
|------|--------|----------------|
| 1 | Show running terminals: `uvicorn`, `ngrok`, Ollama (optional `curl` health checks) | Infrastructure is local and under your control |
| 2 | Open a Jira Story; paste description from `TEST_TICKET_EXAMPLE.md` (URL + test bullets) | **No code deploy** — requirements live in the ticket |
| 3 | Move ticket to **To Do** | Webhook fires; server logs `FLOW 1` |
| 4 | Refresh ticket | Attachment `test_{KEY}.py` and comment: “Move to Ready to Dev to execute” |
| 5 | Optionally open attachment | Generated pytest/Selenium code uses URL from description |
| 6 | Move ticket to **Ready to Dev** | Webhook fires; server logs `FLOW 2`, pytest runs |
| 7 | Refresh ticket | `[AUTO-TEST-RESULTS]` comment with pass/fail counts and pytest excerpt |
| 8 | Show linked **Bug** issues | One Bug per failed test; Story has summary comment with bug keys |
| 9 | Open target site in browser | Explain failures: real UI checks vs AI assumptions (selectors, imports) |

**Talking points**

- **Separation of concerns:** AI generates code; the server executes it; Jira stores artifacts and defects.
- **Cost:** Generation can stay on free local Ollama; execution does not use the LLM.
- **Extensibility:** Swap `LLM_BASE_URL` for Claude/OpenAI later without changing the Jira or pytest pipeline.

---

## Workflow details

### Flow 1 — To Do (generate)

1. Webhook payload includes `changelog` with new status.
2. Handler fetches issue via Jira API and extracts plain-text description.
3. `llm_service` sends ticket summary + description to Ollama with a strict system prompt (pytest + Selenium, headless Chrome, one test per requirement).
4. Response is attached as `test_{ISSUE_KEY}.py`.
5. Comment confirms attachment and reminds to move to **Ready to Dev**.

If a valid test file is already attached, Flow 1 is skipped to avoid duplicates.

### Flow 2 — Ready to Dev (execute)

1. Handler downloads the latest `test_*.py` attachment from Jira.
2. `test_runner` writes the file under `/tmp/jira_tests/` and runs `python3 -m pytest`.
3. Selenium opens the **BASE_URL** embedded in the generated script (from the ticket).
4. Full report is posted as a comment on the **Story**.
5. For each failure, a **Bug** is created and linked to the Story (**Blocks**). A second comment lists pass/fail counts and bug keys.

**Note:** Bug tickets receive a **description** only, not automation comments.

---

## Configuration reference

| Variable | Description |
|----------|-------------|
| `JIRA_BASE_URL` | Cloud site URL, no trailing slash (e.g. `https://team.atlassian.net`) |
| `JIRA_EMAIL` | Atlassian account email |
| `JIRA_API_TOKEN` | API token from Atlassian account security |
| `LLM_BASE_URL` | OpenAI-compatible base URL (`http://localhost:11434/v1` for Ollama) |
| `LLM_MODEL` | Model name for Ollama (e.g. `llama3.1`); optional for LM Studio |
| `JIRA_TODO_STATUS` | Board column name that triggers test **generation** |
| `JIRA_READY_TO_DEV_STATUS` | Board column name that triggers test **execution** |

There is **no** `TEST_BASE_URL` in configuration. The URL must appear in each ticket description (e.g. `Website: http://...`).

---

## Using Ollama (recommended)

Ollama runs headless and works well on Linux servers (including Ubuntu 20.04 where LM Studio may fail due to GLIBC requirements).

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.1
```

```env
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1
```

Confirm the API: `curl http://localhost:11434/api/tags`

---

## Using LM Studio (alternative)

1. Install [LM Studio](https://lmstudio.ai) and load a model (e.g. Llama 3.1 8B).
2. Start the local server (default `http://localhost:1234`).
3. Set in `.env`:

```env
LLM_BASE_URL=http://localhost:1234/v1
LLM_MODEL=
```

Verify: `curl http://localhost:1234/v1/models`

Test **execution** (Flow 2) still requires Chrome and pytest regardless of which LLM you use.

---

## Project structure

```
jira/
├── app/
│   ├── main.py              # FastAPI app, POST /webhook/jira, GET /health
│   ├── webhook_handler.py   # Status routing, Flow 1 & Flow 2 orchestration
│   ├── jira_client.py       # Jira REST API (issues, attachments, comments, bugs)
│   ├── llm_service.py       # Ollama / LM Studio test code generation
│   ├── test_runner.py       # Save tests, run pytest, build report
│   └── config.py            # Environment settings
├── .env.example             # Template for required variables
├── requirements.txt         # Python dependencies
├── TEST_TICKET_EXAMPLE.md   # Sample ticket text for demos
└── README.md
```

---

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/webhook/jira` | Jira webhook receiver (configure this URL in Jira + ngrok) |
| `GET` | `/health` | Health check; returns configured Jira and LLM URLs |

---

## Troubleshooting

| Symptom | Likely cause | What to do |
|---------|----------------|------------|
| No attachment or comments | ngrok stopped or wrong webhook URL | Restart ngrok; update Jira webhook URL |
| `Connection refused` on LLM | Ollama not running | `ollama serve` or check `LLM_BASE_URL` |
| Flow ignored in logs | Status name mismatch | Align `JIRA_TODO_STATUS` / `JIRA_READY_TO_DEV_STATUS` with board |
| `401` from Jira | Bad email or token | Regenerate API token; check `.env` |
| Ready to Dev does nothing | No `test_*.py` attachment | Run Flow 1 first (To Do) |
| pytest / Chrome errors | Chrome not installed | Install Google Chrome or Chromium |
| Duplicate comments | Jira retries webhooks | Restart uvicorn to clear in-memory locks; avoid rapid re-moves |
| Bug create fails (400) | No Bug issue type | Add **Bug** to the Jira project |
| Tests fail on real site | AI guessed selectors | Make ticket description more specific (exact link text, elements) |

---

## Limitations (POC)

- Webhook handling uses in-memory locks (restarts clear state; not suitable for multi-instance production without Redis or similar).
- Generated tests may include incorrect imports or selectors; human review of attachments is recommended before trusting results.
- Long-running Ollama generation can take several minutes per ticket.
- ngrok free URLs change on restart unless using a reserved domain.

---

## Future enhancements

- Replace Ollama with **Claude API** or OpenAI for generation only (`llm_service.py` + `.env`).
- Deploy FastAPI to a cloud host and drop ngrok for production webhooks.
- Stricter prompts: require `import time`, only assert items explicitly listed in the description.
- CI integration: run attached tests on pull request instead of board status.

---

## License and status

Internal proof of concept for demonstration and evaluation. Not production-hardened.

For questions during a demo, refer to `TEST_TICKET_EXAMPLE.md` and server logs (`uvicorn` stdout) for `FLOW 1` / `FLOW 2` markers.
