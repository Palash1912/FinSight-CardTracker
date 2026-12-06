# FinSight AI: Architecture

This document explains how FinSight AI works at runtime: what each part does, how a statement moves through the system, and where data is stored. For setup and feature lists, see the [README](README.md).

## 1. Overview

FinSight AI is a personal credit-card tracker with three parts:

| Part | Tech | Role |
|---|---|---|
| Frontend | Next.js 15, React 19, TanStack Query | Pages for cards, statements, transactions, rewards, analytics, payments, assistant, and settings |
| Backend | FastAPI (async), SQLAlchemy 2, Alembic | REST API under `/api/v1`, statement parsing, reward engine, analytics |
| Database | PostgreSQL 16 | Every persistent record, including encrypted secrets |

There are no background workers and no scheduler. Every action (upload, Gmail sync, reward recalculation) runs inside an API request.

```mermaid
flowchart LR
    U[Browser] -->|HTTPS JSON + Bearer token| FE[Next.js frontend]
    FE -->|REST /api/v1| API[FastAPI backend]
    API --> DB[(PostgreSQL)]
    API --> FS[(storage/ uploaded PDFs)]
    API -->|Gmail API, read only| G[Gmail]
    API -->|optional, if AI_ENABLED| LLM[OpenAI API]
```

## 2. Backend layout

```
backend/app/
├── main.py            App factory, CORS, security headers, router mount at /api/v1
├── config.py          Settings from environment (.env)
├── database.py        Async engine and session
├── dependencies.py    get_current_user (Bearer token → User)
├── api/               Thin HTTP layer, one module per area
├── services/          Business logic (no HTTP here)
├── parsers/           Bank-specific statement readers + generic fallback
├── models/            SQLAlchemy tables
├── schemas/           Pydantic request/response shapes
├── repositories/      Card lookups
└── storage/           Local file storage for uploaded PDFs
```

The rule is simple: **routes call services, services talk to the database.** Parsers and the reward engine are pure logic and do not touch HTTP.

### API areas

| Router | Prefix area | What it does |
|---|---|---|
| `auth` | `/auth/*` | Signup, login, logout, recovery code, reset password, current user |
| `cards` | `/cards/*` | Card CRUD, card summaries, billing cycle info |
| `statements` | `/statements/*` | Upload PDF, review parsed rows, confirm, delete |
| `statement_passwords` | `/statement-passwords/*` | Save, list, and delete PDF unlock passwords per bank |
| `transactions` | `/transactions/*` | List, filter, recategorise |
| `payments` | `/payments/*` | Record card bill payments, bill status |
| `analytics` | `/analytics/*` | Monthly spend, category and merchant breakdowns, card-by-month |
| `rewards` | `/rewards/*` | Ledger, caps, purchase advisor, reconciliation |
| `email` | `/email/*` | Gmail connection, sync, imports list |
| `assistant` | `/assistant/*` | Chat with the financial assistant |
| `documents` | `/documents/*` | Upload policy documents for RAG search |
| `data` | `/data/*` | Data export and backup support |
| `health` | `/health` | Liveness check |

Every router except `health` requires a logged-in user. The `CurrentUser` dependency reads `Authorization: Bearer <token>`, hashes the token, and looks up an unexpired row in `user_sessions`. Missing or invalid tokens get `401`.

## 3. Frontend layout

- **Pages** (`frontend/src/app/`): dashboard (`/`), `cards`, `statements`, `statements/[id]/review`, `transactions`, `rewards`, `analytics`, `payments`, `documents`, `assistant`, `settings`, `settings/gmail/callback`, and the public `login`, `signup`, `reset-password`.
- **Data hooks** (`frontend/src/hooks/`): one file per area. Each wraps an API call in a TanStack Query hook, so screens share cached data and refetch after mutations.
- **API client** (`frontend/src/lib/api.ts`): adds the Bearer token to each request. On a `401` outside `/auth/`, it clears the stored token and redirects to `/login`.
- **Auth gate** (`components/auth/auth-gate.tsx`): public pages render directly. Every other page waits for a session check and redirects to `/login` if there is none.
- **Token storage**: the session token lives in `localStorage` under `finsight_session`.

## 4. Authentication

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as /auth API
    participant DB as PostgreSQL
    B->>A: POST /auth/signup (email, password)
    A->>DB: store scrypt hash, create recovery code hash
    A-->>B: token + recovery code (shown once)
    B->>A: POST /auth/login
    A->>DB: verify scrypt hash, insert user_sessions row (SHA-256 of token)
    A-->>B: token (30-day session)
    B->>A: any call with Authorization: Bearer token
```

Key points:

- Passwords are hashed with scrypt. Session tokens are random, and only their SHA-256 hash is stored.
- Login and reset attempts are rate-limited per email: 5 failures in 15 minutes locks further attempts. Limits are kept in process memory, so they reset on restart.
- Forgot-password uses the **recovery code** (16 characters, shown once at signup, stored as a hash). A successful reset revokes all sessions and issues a new code.
- The first account can claim the existing data (legacy owner). Later signups create separate, empty accounts.

## 5. Statement import pipeline

A statement reaches the database in one of two ways: a manual upload, or a Gmail sync. Both use the same parsing and storage path.

```mermaid
flowchart TB
    subgraph Sources
        UP[Manual PDF upload]
        GM[Gmail sync: statement and alert emails]
    end
    UP --> DET
    GM --> DET
    DET[Detect issuer and card] --> UNL{Unlock PDF}
    UNL -->|saved password works| PARSE
    UNL -->|no saved password works| ASK[Ask user for password]
    ASK -->|user saves it| UNL
    PARSE[Parser reads rows] --> DEDUP[Fingerprint and dedupe]
    DEDUP --> REV[Statement in pending_review]
    REV -->|user confirms| CONF[Confirmed: transactions and rewards written]
    CONF --> DB[(PostgreSQL)]
```

### Step by step

1. **Detect.** `parsers/detector.py` picks a parser from the issuer name and layout. Unknown layouts fall back to `generic.py`.
2. **Unlock.** Encrypted PDFs are opened with a candidate password. For Gmail, the candidate list comes from the saved passwords for the sender's bank. Manual uploads can also enter a password in the dialog. If nothing opens the file, the app returns `password_required` and asks you for that bank's password.
3. **Parse.** The parser reads each transaction row (date, description, amount, debit or credit). Some issuers print rewards or card digits on the statement; those are read as printed.
4. **Match or create the card.** The card is matched by last four digits and issuer. If none exists, `_auto_create_card` adds one.
5. **Deduplicate.** Each row gets a fingerprint from card, date, amount, type, and cleaned description. Rows that match an existing fingerprint are skipped. Re-syncing the same mail is safe.
6. **Review.** The statement is saved as `pending_review`. Nothing counts in analytics yet. You can check the rows and fix categories.
7. **Confirm.** Confirming writes the transactions and reward ledger rows, and marks the statement final.

### Gmail specifics

- The app requests read-only Gmail access. Tokens are encrypted before storage.
- A sync searches for statement PDFs and alert emails within a date range, then runs the import pipeline on each one.
- A message that needs a password is recorded as `password_required`. It is retried on the next sync once you save the password. Other final outcomes (ingested, skipped as duplicate, ignored, and similar) are not retried.
- Some issuers are intentionally ignored (for now, SBI Card), so no password is requested for them.

### Where uploaded files go

PDFs are written to `storage/` (the `backend_storage` volume in Docker) so the review page can show them.

## 6. Statement passwords

```mermaid
flowchart LR
    U[You enter password in app] --> V[Validate: known bank]
    V --> E[Encrypt with Fernet]
    E --> T[(pdf_passwords table)]
    T --> D[Decrypt only when unlocking a PDF]
```

- Saved per bank, with an optional label (for example, a per-statement password that changes monthly).
- Stored encrypted in `pdf_passwords`. Never written to `.env` and never returned by the API in plain text.
- The encryption key is derived from `TOKEN_ENCRYPTION_KEY` (or `SECRET_KEY` if that is not set).

## 7. Reward engine

Rewards are computed from **printed figures**, not guessed:

- `reward_programs` and `reward_rules` describe each card's earning rules (rates, categories, exclusions, validity dates).
- `reward_engine.py` evaluates a transaction against the active rules for its card and date.
- `cap_tracker.py` tracks how much of each cap has been used in the current period and when it resets.
- Results go to `reward_ledger`. Each statement's printed totals are stored in `statement_reward_balances`.
- `reward_reconciliation.py` compares the app's totals with the statement's printed totals and reports any gap.
- `purchase_advisor.py` uses the same rules to suggest which card to use for a planned purchase.

## 8. Billing cycles and card summaries

`billing.py` computes, from each card's billing-cycle day and payment-due days:

- the current cycle, the previous and next statement dates,
- the next payment due date,
- the outstanding amount, used for the dashboard's "Total outstanding" and "Upcoming dues".

Analytics group transactions by **statement cycle** by default, so a charge appears in the month of its statement. A "transaction date" basis is available for a few views.

## 9. Analytics

`analytics_service.py` runs SQL aggregations over `transactions` and `statements`:

- Monthly spend (debits only, grouped by cycle month). Cashback and card payments are excluded from spend.
- Category and merchant breakdowns, optionally filtered by card and date range.
- Card-by-month matrix for a calendar year.

The dashboard calls these endpoints and shows the current calendar year for the monthly trend and the category pie.

## 10. AI assistant and policy search

- **Assistant** (`assistant_service.py`, graph in `assistant_graph.py`): if `AI_ENABLED=true` and an LLM key is set, a LangGraph agent/tools loop lets the model call a fixed set of read-only tools (for example, "get spend for category X"). The tools run against your data and return numbers, and the model writes the answer. If AI is off, the assistant uses a rule-based advisor that answers from the same tools without calling an LLM.
- **Policy search** (`policy_rag.py`): uploaded documents are split into chunks in `document_chunks`. Search ranks chunks by term relevance and returns page-cited passages. It does not use embeddings.

## 11. Data model

| Table | Holds |
|---|---|
| `users`, `user_sessions` | Accounts, password hashes, recovery code hash, login sessions |
| `pdf_passwords` | Encrypted statement unlock passwords per bank and label |
| `credit_cards` | Cards: issuer, last four, billing cycle, limits |
| `statements` | One row per imported statement, with status (`pending_review` or confirmed) |
| `transactions` | Every parsed row, with a dedupe fingerprint, category, and merchant key |
| `payments` | Bill payments recorded against cards |
| `reward_programs`, `reward_rules`, `reward_caps` | Reward configuration per card |
| `reward_ledger` | Points and cashback earned per transaction |
| `statement_reward_balances` | Printed reward totals per statement, for reconciliation |
| `email_connections`, `email_imports` | Gmail connection (encrypted tokens) and the status of each imported message |
| `documents`, `document_chunks` | Policy documents and their searchable chunks |
| `ai_conversations`, `ai_messages` | Assistant chat history |

Schema changes are managed by Alembic migrations in `backend/alembic/versions/`. Apply them with `alembic upgrade head`.

## 12. Configuration and deployment

Settings come from `.env` (see `.env.example`). The main ones:

| Setting | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `SECRET_KEY` | Basis for encryption keys. Must be replaced before real use |
| `TOKEN_ENCRYPTION_KEY` | Optional dedicated key for encrypting tokens and statement passwords |
| `CORS_ORIGINS` | Allowed frontend origins |
| `STORAGE_PATH` | Where uploaded PDFs are written (default `./storage`) |
| `AI_ENABLED`, `OPENAI_API_KEY`, `OPENAI_MODEL` | Turn the LLM assistant on |
| Gmail OAuth settings | Required only for Gmail sync |

Docker Compose runs three services:

| Service | Host port | Notes |
|---|---|---|
| `postgres` | 5433 | Volume `postgres_data` |
| `backend` | 8001 | Volume `backend_storage` for PDFs |
| `frontend` | 3000 | `NEXT_PUBLIC_API_URL` points at the backend (default `http://localhost:8001`) |

## 13. Security model

- **Secrets at rest:** Gmail tokens and statement passwords are encrypted with Fernet. Session tokens and recovery codes are stored only as hashes.
- **Secrets in transit:** the app is meant to run behind HTTPS in any shared deployment. Local Docker runs use plain HTTP.
- **Access control:** every data route is scoped to the logged-in user. Records belonging to another user are not returned.
- **Known limits:**
  - Rate-limit state is in memory, so it is per process and resets on restart.
  - Signup is open to anyone who can reach the server.
  - The frontend keeps the session token in `localStorage`, so an XSS bug would expose it.
  - A placeholder `SECRET_KEY` weakens encryption. Replace it before storing real data.

## 14. Extending the app

- **New bank:** add a parser in `backend/app/parsers/`, register it in `detector.py`, and add unit tests with a sample (synthetic) statement.
- **New analytics view:** add a function in `analytics_service.py`, expose it in `api/analytics.py`, and add a hook in `frontend/src/hooks/use-analytics.ts`.
- **New reward rule type:** extend `reward_engine.py` and add tests in `tests/unit/`.
