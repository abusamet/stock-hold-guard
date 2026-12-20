<p align="center"><img src="assets/banner.svg" alt="Stock Hold Guard" width="100%"></p>

<h1 align="center">Stock Hold Guard</h1>
<p align="center"><b>Stop overselling what you no longer have — stock holds with expiry, FIFO allocation, stale-listing and return-grading alerts for F-commerce sellers.</b></p>

<p align="center">
<img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-c9a227">
<img alt="CI" src="https://img.shields.io/badge/CI-GitHub%20Actions-2e5f8a">
<img alt="Version" src="https://img.shields.io/badge/version-0.1.0-0a1628">
<img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-2e5f8a">
<img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-c9a227">
</p>

## Why This Exists

A typical Bangladesh F-commerce shop runs on a Facebook Page, Messenger or
WhatsApp orders, a spreadsheet or notebook for stock, and a courier account.
Two documented failure modes follow: there is no live stock tracking, so
items keep selling after the last unit is gone; and returned parcels sit
ungraded in a corner instead of going back on sale the same day. Unconfirmed
COD orders make it worse — units are informally "held" for buyers who never
confirm, while confirmed buyers are told the item is finished.

Stock Hold Guard is the missing guardrail between the inbox and the shelf.
Feed it two CSVs you already have — stock per SKU/variant and one row per
order line — and it tells you exactly what is available, which orders the
stock can actually fulfil (earliest first), which holds are about to expire,
which live listings must be paused, and which returns still need grading.
Zero dependencies, runs offline, works for any shop that can export a CSV.

## Key Features

- **Hold engine with expiry** — `pending_confirmation` orders reserve stock
  for `hold_hours` (default 48) then release it automatically; `confirmed`
  orders reserve until dispatched.
- **FIFO allocation** — earliest orders get stock first; every reserving
  order is marked `fulfilled`, `partial`, or `unfulfilled`.
- **Oversell detection** — shortage units and value at risk
  (`shortage × unit_cost`) per SKU.
- **Stale-listing alerts** — a listed SKU with nothing available is flagged
  so the post/ad can be paused before the next apology.
- **Return grading queue** — `returned_good` units count as restock-ready;
  `returned_ungraded` past the SLA (default 24h) and `returned_damaged`
  units never inflate stock.
- **Reorder signals** — low-stock state and minimum reorder quantity from
  your reorder point.
- **Prioritised EN/BN actions** — P1 oversold → P4 reorder, each with an
  English and Banglish draft a human approves before sending.
- **Text or JSON output**, `--strict` exit code 2 for cron/CI guardrails,
  unknown-SKU warnings instead of crashes.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

`products.csv` + `holds.csv` → hold engine (expiry, FIFO allocation, return
grading) → per-SKU risk states → prioritised EN/BN actions as text or JSON.
`available = (on_hand + returned_good) − reserved`.

## Quick Start

Requires Python 3.9+. No dependencies, nothing to install for the demo:

```bash
git clone https://github.com/abusamet/stock-hold-guard.git
cd stock-hold-guard
PYTHONPATH=src python3 -m stock_hold_guard \
  --products examples/products.csv \
  --holds examples/holds.csv \
  --now 2026-12-20T05:00:00+06:00
```

Output (verified against the bundled examples):

```text
Stock Hold Guard report @ 2026-12-20T05:00:00+06:00
SKUs 3 | oversold 1 | stale listings 2 | low stock 0
Expired holds 1 | expiring soon 0 | overdue return grading 1
Shortage 1 unit(s), value at risk 450.00

TEE-BLK-M Classic Tee Black / M: effective 5 reserved 6 available -1 [oversold] STALE LISTING
TEE-BLK-L Classic Tee Black / L: effective 0 reserved 0 available 0 [out_of_stock] STALE LISTING
BAG-TAN Canvas Tote Tan: effective 13 reserved 0 available 13 [ok]

Actions:
 P1 TEE-BLK-M Classic Tee Black / M: oversold by 1 unit(s). Pause the listing/ad and contact unfulfilled buyers before dispatch.
 P2 TEE-BLK-L Classic Tee Black / L: listed but nothing available. Mark sold out or pause the ad.
 P3 Returned parcel for order ORD-1004 (BAG-TAN Canvas Tote Tan) is still ungraded past 24h. Grade it and restock good units today.
 P4 TEE-BLK-L Classic Tee Black / L: available 0 at/below reorder point 2. Reorder at least 3 unit(s).
```

JSON and strict mode for automation:

```bash
PYTHONPATH=src python3 -m stock_hold_guard --products examples/products.csv \
  --holds examples/holds.csv --now 2026-12-20T05:00:00+06:00 --json --strict
echo $?   # 2 = oversold or stale listing present
```

Or install the console script: `pip install .` then `stock-hold-guard ...`.
This package is not published on PyPI; install from source.

### Input format

`products.csv` — one row per SKU/variant:
`sku,name,variant,on_hand,reorder_point,listed,unit_cost`

`holds.csv` — one row per order line:
`order_id,sku,qty,status,created_at,hold_hours,customer`
where `status` is one of `pending_confirmation`, `confirmed`, `dispatched`,
`cancelled`, `returned_ungraded`, `returned_good`, `returned_damaged`.

Semantics: `on_hand` is saleable stock on the shelf and excludes ungraded
returns. When you physically restock a `returned_good` unit, add it to
`on_hand` and remove that hold row so it is not counted twice.

### Library use

```python
import sys; sys.path.insert(0, "src")
from stock_hold_guard import Product, Hold, analyze
report = analyze(
    [Product(sku="TEE-M", name="Tee", on_hand=5, reorder_point=2)],
    [Hold(order_id="O1", sku="TEE-M", qty=6, status="confirmed",
          created_at="2026-12-19T10:00:00+06:00")],
    now="2026-12-20T05:00:00+06:00")
print(report["summary"])  # oversold_skus: 1, total_shortage_units: 1, ...
```

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — operator-agent
  system prompt: never promise unfulfilled units, human approval before any
  buyer message, mirror the buyer's language.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) —
  hourly run, exit-code guardrail, daily return grading, weekly review.

## Roadmap

- Per-warehouse stock and transfers
- Hold-extension policy with buyer-confirmation evidence
- Sheet-friendly templates (Google Sheets / Excel) with data validation
- Optional webhook summary for team chat (human-approved sends only)

## Limitations

- CSV in, report out: no Facebook, Messenger, courier, or payment integration.
- It trusts your counts — wrong `on_hand` in, wrong availability out.
- One stock pool per SKU (no multi-warehouse split yet).
- Message drafts are suggestions; a human approves and sends them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run tests with
`python3 -m unittest discover -s tests -v`.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
