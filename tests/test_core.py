import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from stock_hold_guard import Product, Hold, analyze, parse_products_csv, parse_holds_csv, render_text
NOW="2026-12-20T05:00:00+06:00"
def P(sku="A",on=5,rp=2,listed=True,cost=100): return Product(sku=sku,name="Item",on_hand=on,reorder_point=rp,listed=listed,unit_cost=cost)
def H(oid,sku="A",qty=1,status="confirmed",at="2026-12-19T10:00:00+06:00",hh=48):
    return Hold(order_id=oid,sku=sku,qty=qty,status=status,created_at=at,hold_hours=hh)
class T(unittest.TestCase):
    def row(self,rep,sku="A"): return next(r for r in rep["products"] if r["sku"]==sku)
    def test_available_subtracts_confirmed(self):
        r=self.row(analyze([P()],[H("1",qty=2)],now=NOW)); self.assertEqual((r["reserved"],r["available"]), (2,3))
    def test_oversold_and_shortage(self):
        rep=analyze([P(on=5)],[H("1",qty=3),H("2",qty=3,status="pending_confirmation")],now=NOW)
        r=self.row(rep); self.assertEqual(r["state"],"oversold"); self.assertEqual(r["shortage"],1)
        self.assertEqual(r["value_at_risk"],100)
    def test_fifo_allocation_partial(self):
        rep=analyze([P(on=5)],[H("late",qty=3,at="2026-12-19T12:00:00+06:00"),H("early",qty=3)],now=NOW)
        a=self.row(rep)["allocations"]; self.assertEqual(a[0]["order_id"],"early")
        self.assertEqual((a[0]["state"],a[1]["state"],a[1]["allocated"]),("fulfilled","partial",2))
    def test_expired_pending_releases_stock(self):
        rep=analyze([P(on=1)],[H("1",status="pending_confirmation",at="2026-12-17T09:00:00+06:00")],now=NOW)
        r=self.row(rep); self.assertEqual(r["available"],1); self.assertEqual(r["expired_holds"],["1"])
    def test_expiring_soon_flagged(self):
        rep=analyze([P()],[H("1",status="pending_confirmation",at="2026-12-18T08:00:00+06:00")],now=NOW)
        self.assertEqual(self.row(rep)["expiring_holds"],["1"])
    def test_dispatched_and_cancelled_reserve_nothing(self):
        rep=analyze([P(on=2)],[H("1",status="dispatched"),H("2",status="cancelled")],now=NOW)
        self.assertEqual(self.row(rep)["available"],2)
    def test_returned_good_counts_ungraded_damaged_do_not(self):
        rep=analyze([P(on=2)],[H("1",status="returned_good"),H("2",status="returned_ungraded"),H("3",status="returned_damaged")],now=NOW)
        r=self.row(rep); self.assertEqual(r["effective_stock"],3); self.assertEqual(r["ungraded_units"],1); self.assertEqual(r["damaged_units"],1)
    def test_overdue_return_grading(self):
        rep=analyze([P()],[H("1",status="returned_ungraded",at="2026-12-18T09:00:00+06:00")],now=NOW)
        self.assertEqual(self.row(rep)["overdue_return_grading"],["1"])
    def test_stale_listing(self):
        rep=analyze([P(on=0)],[ ],now=NOW); r=self.row(rep)
        self.assertTrue(r["stale_listing"]); self.assertEqual(rep["summary"]["stale_listings"],1)
    def test_unlisted_zero_is_not_stale(self):
        rep=analyze([P(on=0,listed=False)],[],now=NOW); self.assertFalse(self.row(rep)["stale_listing"])
    def test_low_stock_and_reorder_qty(self):
        rep=analyze([P(on=2,rp=2)],[],now=NOW); r=self.row(rep)
        self.assertEqual(r["state"],"low_stock"); self.assertEqual(r["reorder_qty"],1)
    def test_ok_no_reorder(self):
        r=self.row(analyze([P(on=9,rp=2)],[],now=NOW)); self.assertEqual((r["state"],r["reorder_qty"]),("ok",0))
    def test_unknown_sku_reported_not_crash(self):
        rep=analyze([P()],[H("1",sku="ZZZ")],now=NOW)
        self.assertEqual(rep["summary"]["unknown_skus_in_holds"],["ZZZ"])
    def test_duplicate_sku_rejected(self):
        with self.assertRaises(ValueError): analyze([P(),P()],[],now=NOW)
    def test_bad_status_rejected(self):
        with self.assertRaises(ValueError): H("1",status="shipped-ish")
    def test_negative_stock_rejected(self):
        with self.assertRaises(ValueError): P(on=-1)
    def test_csv_parsing(self):
        ps=parse_products_csv("sku,name,variant,on_hand,reorder_point,listed,unit_cost\nA,Tee,M,5,2,true,450\n")
        hs=parse_holds_csv("order_id,sku,qty,status,created_at,hold_hours,customer\nO1,A,2,confirmed,2026-12-19T10:00:00+06:00,48,X\n")
        self.assertEqual((ps[0].on_hand,hs[0].qty),(5,2))
    def test_actions_bilingual_and_prioritised(self):
        rep=analyze([P(on=0)],[H("1",qty=2)],now=NOW)
        self.assertEqual(rep["actions"][0]["type"],"oversold")
        self.assertIn("beshi",rep["actions"][0]["message_bn"])
    def test_render_text(self):
        out=render_text(analyze([P(on=0)],[],now=NOW)); self.assertIn("STALE LISTING",out)
    def test_summary_totals(self):
        rep=analyze([P(on=1),P(sku="B",on=0)],[H("1",qty=3)],now=NOW)
        self.assertEqual(rep["summary"]["total_shortage_units"],2)
if __name__=="__main__": unittest.main()
