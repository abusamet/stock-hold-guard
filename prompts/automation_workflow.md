# Automation workflow

1. Export `products.csv` (one row per SKU/variant) and `holds.csv`
   (one row per order line) from your sheet or order system.
2. Run hourly during selling hours:
   `stock-hold-guard --products products.csv --holds holds.csv --json --strict`
3. Exit code 2 = oversold or stale listing: pause the affected ad/post first,
   then work the P1/P2 actions in order.
4. Send buyer messages only after human approval of the EN/BN drafts.
5. Daily: clear overdue return grading; restock `returned_good` units and
   update `on_hand` (then remove those holds to avoid double counting).
6. Weekly: review reorder quantities and expired-hold rate; shorten
   `hold_hours` for SKUs that repeatedly expire unconfirmed.
