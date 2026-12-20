# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
import argparse, json, sys
from pathlib import Path
from .core import analyze, parse_holds_csv, parse_products_csv, render_text

def main(argv=None):
    ap=argparse.ArgumentParser(prog="stock-hold-guard",
        description="Prevent F-commerce overselling: stock holds, expiry, stale listings, return grading.")
    ap.add_argument("--products",required=True,help="products CSV")
    ap.add_argument("--holds",required=True,help="orders/holds CSV")
    ap.add_argument("--now",help="ISO timestamp to evaluate at (default: now, UTC)")
    ap.add_argument("--expiring-within-hours",type=float,default=6.0)
    ap.add_argument("--return-grade-sla-hours",type=float,default=24.0)
    ap.add_argument("--json",action="store_true",help="emit JSON")
    ap.add_argument("--strict",action="store_true",
                    help="exit 2 if any SKU is oversold or a listing is stale")
    a=ap.parse_args(argv)
    try:
        products=parse_products_csv(Path(a.products).read_text(encoding="utf-8"))
        holds=parse_holds_csv(Path(a.holds).read_text(encoding="utf-8"))
        report=analyze(products,holds,now=a.now,
                       expiring_within_hours=a.expiring_within_hours,
                       return_grade_sla_hours=a.return_grade_sla_hours)
    except (OSError,ValueError,KeyError) as e:
        print(f"error: {e}",file=sys.stderr); return 1
    print(json.dumps(report,indent=2,ensure_ascii=False) if a.json else render_text(report))
    if a.strict and (report["summary"]["oversold_skus"] or report["summary"]["stale_listings"]):
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
