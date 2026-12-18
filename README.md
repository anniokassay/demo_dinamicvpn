# Dinamic VPN

The operational core of a subscription service: PostgreSQL owns money, access duration, and referral accruals, while the bot and HTTP API stay a thin boundary. The service ran in production from April through November 2026: a Telegram bot, YooKassa payments, the Remnawave panel, and a nightly balance charge.

The repository is a sample of how to keep subscription domain rules in SQL instead of spreading them across bot handlers.

## What is implemented

The accounting unit is a ruble balance and a daily tariff price. The expiry date is not stored as a separate operator input: it is derived each time from the remaining balance and the price, in Moscow calendar days. A nightly function charges one day, extends or cuts off access, and reports the new term to the panel in the same transaction.

YooKassa payments are idempotent. A unique `transaction_uid` and an "subscription already active" check stop a repeated webhook from creating a second panel user. Payment purpose is split: a new subscription, a balance top-up, or an extra device.

The referral program lives in a trigger on a state transition, not in button-handler code. Activating an invitee grants the inviter one day of their tariff; a successful payment grants 10% of the amount. Both accruals recalculate the term and push it to the panel. The monthly ranking is a materialized view.

Panel keys and the bot token are not hardcoded into function bodies. SQL reads database parameters; Python reads environment variables. How that is set up, and what to do before publishing git history: [docs/CONFIGURATION.md](docs/CONFIGURATION.md).

Data model, postings, and transaction boundaries: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Stack

PostgreSQL (`SECURITY DEFINER` functions, triggers, `pg_cron`, `pgsql-http`), FastAPI, asyncpg, aiogram, YooKassa, the Remnawave panel API, and VK Long Poll for hourly guest access.

## How to read

1. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — model and responsibility boundaries.
2. `vpn_dwh/vpn/functions/charge_daily_subscribe.sql` — daily charge, locks, panel sync.
3. `vpn_dwh/vpn/functions/create_subscribe.sql` — idempotent subscription open after payment.
4. `vpn_dwh/vpn/functions/trg_user_data_referal_bonus.sql` — referral bonus on a status transition.
5. `FastAPI/payment_processing.py` — shared path for the webhook and a manual payment check.

## Layout

| Directory | Role |
| --- | --- |
| `vpn_dwh/` | Schema, functions, triggers, tariff seed, ranking |
| `FastAPI/` | HTTP boundary to the database, YooKassa, the panel, and the guest VK bot |
| `tg_bot/` | Telegram dialogue: menu, payment, devices, referrals |
| `scripts/server/` | Install and run on a single host |
| `services/` | Sample systemd units |
| `check_server/` | Panel node check: ports and reachability |
| `docs/` | Architecture and configuration |

## Run

Secrets are set locally. The variable template is `scripts/server/env.example`.

```bash
cp scripts/server/env.example scripts/server/.env
bash scripts/server/install.sh
bash scripts/server/run_all.sh
```

SQL apply order and database parameters are in [docs/CONFIGURATION.md](docs/CONFIGURATION.md). The API listens on `127.0.0.1:8000`; the bot reaches it via `API_BASE_URL`.
