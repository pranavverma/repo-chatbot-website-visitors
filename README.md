# Website Visitor Chatbot

A production-ready, embeddable chat assistant for any website.  Drop a single
`<script>` tag into your page — a floating chat button appears, and visitors
get a real-time streaming AI conversation powered by OpenAI.  The backend
manages visitor sessions, streams responses token-by-token over WebSocket, and
tracks lightweight analytics.

---

## How it works

```
Visitor's browser
       │
       │  WebSocket (streaming tokens)
       │  HTTP (session start, single-turn fallback)
       ▼
┌──────────────────────────────────────────────────┐
│           FastAPI  Backend                       │
│                                                  │
│  POST /chat/session  ──► SessionManager          │
│                              │ creates/resumes   │
│  WS   /chat/ws/{id}  ──► ChatEngine             │
│                              │ streams tokens    │
│                              ▼                   │
│                         OpenAI API               │
│                         (gpt-4o-mini)            │
│                                                  │
│  GET  /analytics/summary ──► AnalyticsTracker    │
│  GET  /widget/*          ──► Static widget files │
└──────────────────────────────────────────────────┘
```

**Session flow:**
1. Widget generates a persistent `visitor_id` (localStorage) and calls `POST /chat/session`.
2. Server returns a `session_id` (stored in sessionStorage — new session per tab).
3. Widget opens a WebSocket to `/chat/ws/{session_id}`.
4. Each message is sent as plain text; the server streams tokens back, ending with `<<END>>`.

---

## Technical stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI + Uvicorn |
| Real-time | WebSocket (native FastAPI support) |
| LLM | OpenAI GPT-4o-mini (configurable) |
| Session store | In-memory with TTL eviction |
| Analytics | In-memory (swap for ClickHouse/BigQuery) |
| Frontend | Vanilla JavaScript — zero dependencies |
| Testing | pytest + pytest-asyncio |

---

## Prerequisites

**OpenAI API key:**

```bash
cp .env.example .env
# Set OPENAI_API_KEY in .env
```

**Python 3.11+:**

```bash
python -m venv venv
source venv/bin/activate    # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

---

## Quick start

### 1. Start the server

```bash
uvicorn api.main:app --reload
```

The server starts at `http://localhost:8000`.

### 2. Open the demo page

Visit `http://localhost:8000/widget/index.html` — the chat button is in the
bottom-right corner.  Click it to start a conversation.

### 3. Smoke-test via script

```bash
python scripts/seed.py
```

Expected output:

```
Target: http://localhost:8000

Health: {'status': 'ok', 'active_sessions': 0, 'model': 'gpt-4o-mini'}

Session: a3f9b2c1d4e5...

  User: Hi! What can you help me with?
  Bot : Hi there! I'm here to help you with any questions about our products
        and services. What would you like to know?

  User: Tell me more about your services.
  Bot : We offer a wide range of services including...

Analytics: {'total_sessions': 1, 'total_messages': 4, 'user_messages': 2, 'top_pages': [...]}
```

---

## Embedding on your website

Add one script tag before `</body>`:

```html
<script
  src="https://your-backend.com/widget/widget.js"
  data-api-url="https://your-backend.com"
  data-title="Chat with us"
  data-primary-color="#2563eb"
  defer
></script>
```

### Widget attributes

| Attribute | Default | Description |
|-----------|---------|-------------|
| `data-api-url` | `http://localhost:8000` | Backend URL |
| `data-title` | `Chat with us` | Panel header title |
| `data-primary-color` | `#2563eb` | Brand colour for button and header |

---

## API reference

### `POST /chat/session`

Create or resume a visitor session.

**Request body:**

```json
{
  "visitor_id": "v_abc123",
  "page_url": "https://yoursite.com/pricing",
  "session_id": null,
  "metadata": { "referrer": "https://google.com" }
}
```

**Response:** `{ "session_id": "a3f9..." }`

---

### `POST /chat/message/{session_id}`

Non-streaming single-turn message (fallback if WebSocket is unavailable).

**Request:** `{ "message": "What are your pricing plans?" }`

**Response:** `{ "reply": "We offer three plans...", "session_id": "a3f9..." }`

---

### `WebSocket /chat/ws/{session_id}`

Real-time streaming endpoint.

| Direction | Format |
|-----------|--------|
| Client → Server | Plain text message |
| Server → Client | Token chunks, then `<<END>>` to signal completion |

---

### `GET /analytics/summary`

```json
{
  "total_sessions": 142,
  "total_messages": 894,
  "user_messages": 447,
  "top_pages": [
    ["/pricing", 38],
    ["/", 31],
    ["/features", 24]
  ]
}
```

### `GET /health`

```json
{ "status": "ok", "active_sessions": 7, "model": "gpt-4o-mini" }
```

---

## Configuration — `config/config.yaml`

| Key | Default | Description |
|-----|---------|-------------|
| `openai.model` | `gpt-4o-mini` | OpenAI model (any chat model) |
| `openai.temperature` | `0.7` | Response creativity |
| `openai.max_tokens` | `512` | Max tokens per reply |
| `openai.system_prompt` | (see file) | Edit to match your website's purpose |
| `session.ttl_minutes` | `30` | Idle session expiry time |
| `session.max_history_messages` | `20` | Context window depth per session |
| `server.cors_origins` | `[localhost:*]` | Allowed origins for CORS |
| `analytics.log_messages` | `false` | Log message content (GDPR consideration) |

### Customising the assistant persona

Edit `openai.system_prompt` in `config/config.yaml`:

```yaml
openai:
  system_prompt: |
    You are a support assistant for Acme Corp, a B2B SaaS company.
    Help users with billing questions, feature requests, and technical issues.
    Escalate to human support by saying "I'll connect you with our team."
    Never discuss competitors.
```

---

## Running tests

```bash
pip install pytest pytest-asyncio
pytest tests/ -v
```

Session manager tests and analytics tests run fully offline.
The ChatEngine test mocks the OpenAI client to avoid API calls.

---

## Project layout

```
├── api/
│   ├── main.py             FastAPI app, CORS, lifespan, static mount
│   ├── schemas.py          Pydantic models
│   └── routes/
│       ├── chat.py         POST /session, POST /message, WS /ws/{id}
│       └── analytics.py    GET /analytics/summary
├── config/
│   └── config.yaml         LLM settings, CORS, session TTL
├── frontend/
│   ├── index.html          Demo page with embedded widget
│   └── widget.js           Self-contained embeddable JS widget
├── scripts/
│   └── seed.py             Smoke-test script
├── src/
│   ├── chat/
│   │   └── engine.py       ChatEngine — wraps OpenAI, builds context, streams
│   ├── sessions/
│   │   └── manager.py      Session + SessionManager — TTL, context window
│   └── analytics/
│       └── tracker.py      Event tracking — sessions, messages, top pages
└── tests/
    ├── test_sessions.py    Session lifecycle + expiry tests (offline)
    └── test_chat.py        ChatEngine mocking + analytics tests (offline)
```

---

## Extending this

- **Persistent sessions** — replace the in-memory dict with a Redis backend
  (`redis-py` async) so sessions survive server restarts and scale horizontally.
- **Human handoff** — detect "speak to a human" intent and POST to your CRM
  or support ticketing system (Zendesk, Intercom) with the conversation transcript.
- **RAG (knowledge base)** — add a vector store retrieval step in `ChatEngine.reply()`
  to ground answers in your product documentation or FAQ.
- **Rate limiting** — add `slowapi` middleware to cap messages per visitor per
  minute and protect against abuse.
- **Analytics persistence** — swap `AnalyticsTracker`'s in-memory list for
  async writes to PostgreSQL or ClickHouse for long-term reporting.
