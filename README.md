# 💳 FinSight AI

### Personal credit card intelligence, deterministic rewards, and a statement pipeline

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#-tech-stack)
[![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)](#-tech-stack)
[![Next.js](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](#-tech-stack)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](#-tech-stack)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](#-quick-start)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](#-license)

> **Self-hostable and privacy-first.** Your statements and transactions stay on your machine.
> Every reward figure comes from deterministic Python and SQL. No LLM does the arithmetic.

What if your credit cards could tell you how to save more money?

Managing multiple credit cards made me realise how fragmented personal financial insights can be.

So, instead of managing another spreadsheet, I decided to build something myself.

🚀 Introducing **FinSight AI**: your personal AI-powered credit card intelligence platform.

A self-hostable, privacy-first platform that transforms credit card statements into actionable financial insights.

---

## 🧭 Contents

- [✨ Features](#-features)
- [🖼️ How it works](#️-how-it-works)
- [🏗️ Architecture](#️-architecture)
- [🚀 Quick start](#-quick-start)
- [⚙️ Configuration](#️-configuration)
- [🌐 Service map](#-service-map)
- [📄 Statement support](#-statement-support)
- [🧪 Testing](#-testing)
- [💾 Backup and restore](#-backup-and-restore)
- [🔒 Security principles](#-security-principles)
- [🧰 Tech stack](#-tech-stack)
- [🗺️ Roadmap](#️-roadmap)
- [🤝 Contributing](#-contributing)
- [📜 License](#-license)

---

## ✨ Features

<table>
<tr>
<td width="50%" valign="top">

### 💳 Card portfolio
Cards are grouped by issuer (ICICI, Axis, HSBC, Scapia first). Each group shows its shared credit limit. Cards from one issuer share one limit.

### 📄 Statement pipeline
Upload PDFs or sync them from Gmail, for a recent window or a past date range. Each statement is deduplicated by SHA-256. Each row is routed to the card that actually made it.

### 🎁 Rewards intelligence
Points match the printed statement. Cashback, caps, and category accelerators are tracked. A pre-purchase advisor ranks your cards for a planned spend.

</td>
<td width="50%" valign="top">

### 📊 Analytics
Monthly spend by statement cycle, category trends, merchant explorer, and a card-by-month matrix. An **Overall** tab combines every year with statements: totals per year, a category donut, a top-20 merchant list, and the merchant explorer.

### 🧾 Payments
Settlements, overdue alerts, and history. Payments are also recorded from bank and CRED confirmation emails, including CRED's masked card numbers (`•••• 0457`).

### 🔍 Reconciliation
Flags reward leaks, unrewarded spend such as fuel and rent, and benefits lost to exhausted caps.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🤖 AI assistant
Answers questions with read-only deterministic tools. It never computes totals in its head.

</td>
<td width="50%" valign="top">

### 📚 Policy search
Searches bank cardmember agreements and cites page numbers, for example `[HDFC Millennia Circular, Page 2]`.

</td>
</tr>
</table>

---

## 📸 Screenshots

Screenshots use a demo account with made-up cards, merchants, and amounts.

**Quick tour** (demo data, about 30 seconds):

![FinSight AI demo: sign in, dashboard, cards, analytics heat map, rewards and assistant](docs/screenshots/demo.gif)

| Dashboard | Analytics |
|---|---|
| ![Dashboard with monthly trend and category split](docs/screenshots/dashboard.png) | ![Analytics with combined monthly spend per card](docs/screenshots/analytics.png) |

| Cards | Sign in |
|---|---|
| ![Credit cards with limits and due dates](docs/screenshots/cards.png) | ![Sign-in page](docs/screenshots/login.png) |

**Card × month heat map.** Darker cells mean higher spend for that card in that month.

![Card by month heat map on the analytics page](docs/screenshots/analytics-heatmap.png)

| Rewards and cashback tracking | Pre-purchase card advisor |
|---|---|
| ![Rewards page with cashback and points by month](docs/screenshots/rewards.png) | ![Advisor recommending the best card for a purchase](docs/screenshots/purchase-recommendation.png) |

**AI assistant.** Answers are built from your data by a fixed set of tools, so the numbers are not written by a language model. It works with AI turned off.

![AI assistant answering a reward question](docs/screenshots/assistant.png)

---

## 🖼️ How it works

```mermaid
flowchart LR
    A[📄 PDF statement] --> B{Detect issuer}
    G[📧 Gmail alert] --> B
    B --> C[🔓 Unlock with password]
    C --> D[🧩 Parse rows and card]
    D --> E[(🗄️ PostgreSQL)]
    E --> F[🎁 Reward engine]
    F --> H[📊 Dashboard and reports]
    E --> H
```

<details>
<summary><b>What happens on import</b></summary>

1. **Detect.** The issuer and sender are matched to a parser.
2. **Unlock.** The PDF is decrypted with the passwords you saved in the app. If none opens it, the app asks you for that bank's password. It is stored encrypted in the database, not in `.env`.
3. **Parse.** Each transaction row is read. ICICI rows are assigned to the card shown on them.
4. **Deduplicate.** Each row gets a fingerprint from card, date, amount, type, and cleaned description. Repeats are skipped.
5. **Reward.** Points are taken from the statement as printed. Cashback uses its rules.
6. **Reconcile.** The app compares its totals to the statement's figures and shows any gap.

</details>

---

## 🏗️ Architecture

```mermaid
flowchart TB
    subgraph UI["Frontend · Next.js 15 · React 19"]
        P1[Dashboard]
        P2[Cards]
        P3[Statements]
        P4[Transactions]
        P5[Rewards]
        P6[Analytics]
        P7[Payments]
        P8[AI Assistant]
    end

    subgraph API["Backend · FastAPI · async SQLAlchemy"]
        R[REST API · /api/v1]
        RE[Reward engine]
        PA[Statement parsers]
        AN[Analytics service]
        AI[Assistant tools]
        RAG[Policy search]
    end

    DB[(PostgreSQL 16)]

    UI -->|REST| R
    R --> RE
    R --> PA
    R --> AN
    R --> AI
    R --> RAG
    RE --> DB
    PA --> DB
    AN --> DB
    AI --> DB
    RAG --> DB
```

| Layer | Responsibility | Key location |
|---|---|---|
| Parsers | Read statement PDFs into rows | `backend/app/parsers/` |
| Reward engine | Points and cashback, using printed figures | `backend/app/services/reward_engine.py` |
| Reconciliation | Compares app totals with statement totals | `backend/app/services/reward_reconciliation.py` |
| Credit limits | Pools shared limits per issuer | `backend/app/services/credit_limits.py` |
| Analytics | Dashboard and monthly figures | `backend/app/services/analytics_service.py` |
| Migrations | Schema history | `backend/alembic/versions/` |

---

## 🚀 Quick start

**You need:** Docker with Compose v2.

### 1. Clone and configure

```bash
git clone https://github.com/Palash1912/FinSight-CardTracker.git finsight-ai
cd finsight-ai
cp .env.example .env
```

Edit `.env` and set at least `POSTGRES_PASSWORD` and `SECRET_KEY`.

### 2. Start the stack

```bash
docker compose up --build -d
```

### 3. Apply migrations

```bash
docker compose exec backend alembic upgrade head
```

### 4. Open the app

| What | Where |
|---|---|
| 🖥️ Web app | [http://localhost:3000](http://localhost:3000) |
| 📘 API docs (Swagger) | [http://localhost:8001/docs](http://localhost:8001/docs) |
| 🗄️ PostgreSQL | `localhost:5433` |

<details>
<summary><b>🧯 Troubleshooting</b></summary>

- **Frontend shows network errors.** `NEXT_PUBLIC_API_URL` is baked in at build time. Set it in `.env` to `http://localhost:8001`, then run `docker compose up -d --force-recreate frontend`.
- **Backend has stale environment values.** `docker compose restart` does not reload `.env`. Run `docker compose up -d`.
- **Port already in use.** Change the left-hand side of the port mapping in `docker-compose.yml`.
- **Docker socket permission denied.** Check that your user can run `docker ps`.

</details>

---

## 📧 Connect Gmail (optional)

Gmail sync needs a Google OAuth client. You create it once, in your own Google Cloud project.

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project and enable the **Gmail API**.
2. Open **Google Auth Platform → Audience** (older consoles: **OAuth consent screen**). Set it to **External** and add the Gmail address you will sync as a **test user**.
3. Open **Clients → Create client**. Choose type **Web application**.
4. Under **Authorized redirect URIs**, add `http://localhost:3000/settings/gmail/callback`. It must match `GOOGLE_REDIRECT_URI` in `.env`.
5. Copy the client ID and client secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.
6. Restart the backend so it reads the new values: `docker compose up -d`.
7. In the app, open **Settings → Gmail** and connect your account. Approve the read-only Gmail permission when Google asks.

> **Note:** while the consent screen is in **Testing**, Google expires the connection after about 7 days. Reconnect from Settings → Gmail when that happens. Publishing the app removes the expiry, but it is not needed for personal use.

---

## ⚙️ Configuration

All settings live in `.env`. The full list with comments is in [`.env.example`](.env.example).

<details>
<summary><b>🔑 Key variables</b></summary>

| Variable | Purpose | Default |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | Database credentials | `finsight` / (set it) / `finsight` |
| `SECRET_KEY` | App secret | (set it) |
| `CORS_ORIGINS` | Allowed frontend origin | `http://localhost:3000` |
| `NEXT_PUBLIC_API_URL` | Backend URL used by the browser | `http://localhost:8001` |
| `STORAGE_PATH` | Where uploaded PDFs are kept | `./storage` |
| `MAX_UPLOAD_SIZE_MB` | Upload size limit | `50` |
| `AI_ENABLED` / `OPENAI_API_KEY` | Turns the AI assistant on | `false` |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | Gmail OAuth (optional) | empty |
| `TOKEN_ENCRYPTION_KEY` | Encrypts stored Gmail tokens | falls back to `SECRET_KEY` |

</details>

> ⚠️ **Never commit `.env`.** It holds your database password and secret keys. Statement passwords are entered in the app and stored encrypted in the database.

---

## 🌐 Service map

| Service | Image or build | Host port | Container port |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | `5433` | `5432` |
| `backend` | `./backend` (FastAPI) | `8001` | `8000` |
| `frontend` | `./frontend` (Next.js) | `3000` | `3000` |

Health check: `GET /api/v1/health` on the backend.

---

## 📄 Statement support

| Issuer | Statement | Points | Notes |
|---|---|---|---|
| 🟠 ICICI | ✅ Parsed | ✅ Printed | Rows are routed to each card shown on the statement. 2023–2026 imported. Statement-level points total is not in the PDF text, so it is not checked |
| 🔵 HDFC | ✅ Parsed | ✅ Printed | Reward box (opening, earned, disbursed, adjusted, closing) is stored |
| 🟣 Scapia | ✅ Parsed | ✅ Printed | Coins earned are stored per statement. No opening or closing balance is printed |
| 🟡 HSBC / Axis | ✅ Parsed | Cashback rules | Cashback cards use their rule set |
| ⚪ SBI Cards | ⏸️ Deferred | n/a | Not supported yet |

<details>
<summary><b>🧠 Why printed points?</b></summary>

Reward points are copied from the figures printed on each statement row. The app does not recalculate them from the rules. Rules are used for cashback and cap tracking. This keeps the totals in line with what the bank reports.

A points row is saved to the reward ledger even when no rule matches it. Those rows appear in the monthly earnings views as "Printed statement points".

</details>

---

## 📚 Back-filling past statements

Gmail sync can pull statements for a past date range. Pass an explicit window and, optionally, an issuer. Payment alerts are skipped in a date-range sync.

```bash
curl -X POST http://localhost:8001/api/v1/email/sync \
  -H "Content-Type: application/json" \
  -d '{"days_back":365,"start_date":"2024-01-01","end_date":"2024-12-31","issuer":"icici"}'
```

- Statements arrive as `pending_review`. Confirm them with `POST /api/v1/statements/{id}/confirm`. Use `"update_card_balance": false` when importing history, so a past statement does not overwrite a card's current balance.
- The sync skips PDFs that were already imported, using their SHA-256.
- Gmail must be connected first (Settings → Gmail).

---

## 🧪 Testing

```bash
docker compose exec backend python -m pytest tests -q
```

<details>
<summary><b>📋 What the suite covers</b></summary>

| Area | Test file |
|---|---|
| Billing cycles and due dates | `tests/unit/test_billing.py` |
| Statement parsers | `tests/unit/test_parsers.py` |
| ICICI card-row routing | `tests/unit/test_icici_card_rows.py` |
| Sign handling on statement rows | `tests/unit/test_statement_sign_fixes.py` |
| CRED and bullet-masked payment alerts | `tests/unit/test_cred_alerts.py` |
| Statement passwords | `tests/unit/test_statement_passwords.py`, `tests/integration/test_statement_passwords_api.py` |
| Shared credit limits | `tests/unit/test_credit_limits.py` |
| Rewards and caps | `tests/unit/test_rewards.py` |
| Payments and analytics | `tests/unit/test_payments_and_analytics.py` |
| Gmail alerts and queries | `tests/unit/test_email_alerts*.py`, `test_email_service.py` |
| AI assistant tools | `tests/unit/test_assistant.py` |
| Document chunking and search | `tests/unit/test_documents.py` |
| Export and security headers | `tests/unit/test_data_export.py` |
| API: analytics, cards, statements | `tests/integration/` |

</details>

---

## 💾 Backup and restore

```bash
# Create a compressed backup in ./backups/
bash scripts/backup.sh

# Restore from a backup
bash scripts/restore.sh backups/finsight_backup_YYYYMMDD_HHMMSS.sql.gz
```

---

## 🔒 Security principles

| # | Principle | How it's done |
|---|---|---|
| 1 | 🔢 **Exact money** | Amounts use `Decimal` and `Numeric`. Floats are not used for money. |
| 2 | 🚫 **No full card numbers** | Only issuer, network, and last four digits are stored. No PANs, PINs, or CVVs. |
| 3 | 🔐 **Encrypted tokens** | Gmail OAuth tokens are encrypted at rest with Fernet. |
| 4 | 🧱 **Defensive headers** | `nosniff`, `X-Frame-Options: DENY`, and a strict referrer policy. |
| 5 | 🗑️ **Your data, your control** | JSON and CSV export, plus a full data purge in Settings. |
| 6 | 🧮 **No LLM arithmetic** | The AI assistant only calls read-only tools. |

---

## 🧰 Tech stack

<table>
<tr>
<td valign="top">

**Backend**
- Python 3.12
- FastAPI
- SQLAlchemy 2 (async)
- Alembic
- pypdf, pypdfium2
- pydantic-settings

</td>
<td valign="top">

**Frontend**
- Next.js 15 (App Router)
- React 19
- TanStack Query
- Tailwind CSS
- Recharts
- shadcn/ui-style components

</td>
<td valign="top">

**Infrastructure**
- PostgreSQL 16
- Docker Compose
- Local file storage for PDFs

</td>
</tr>
</table>

---

## 🗺️ Roadmap

- [x] Statement PDF import with password unlock
- [x] Printed-points rewards for ICICI, HDFC, and Scapia, saved to the ledger
- [x] Shared credit limits per issuer, with cards grouped by issuer
- [x] Statement reward box for HDFC and Scapia, filterable by year
- [x] Gmail back-fill for a date range and issuer (ICICI 2023–2026)
- [x] CRED bill-payment confirmation emails
- [x] Analytics Overall tab across all years
- [ ] Statement reward box for ICICI (figures are not in the PDF text layer)
- [ ] Per-card available credit based on the shared limit
- [ ] Confirm HDFC Nutrabay EMI (₹6,093, Jul 17) earns no points, as printed
- [ ] SBI Cards support

---

## 🤝 Contributing

Contributions are welcome.

1. Fork the repo and create a branch.
2. Add or update tests in `backend/tests/`.
3. Run the test suite (see [Testing](#-testing)).
4. Open a pull request with a clear description.

Never include real statements, passwords, or account numbers in issues or pull requests.

---

## 📜 License

MIT. See the [`LICENSE`](LICENSE) file for the full text.

---

<p align="center">
  Built for people who want to know exactly what their cards earned.<br/>
  <a href="#-features">⬆ Back to top</a>
</p>
