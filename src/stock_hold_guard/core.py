# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Core logic: stock holds, oversell detection, return grading queue.

Semantics (important, read before feeding real data):
- ``on_hand`` is physical, saleable stock on the shelf right now. It does
  NOT include returned parcels that have not been graded yet.
- A ``returned_good`` hold is a graded, saleable unit waiting to be put
  back on the shelf, so it counts toward effective stock.
- ``returned_ungraded`` and ``returned_damaged`` never count as stock.
- ``pending_confirmation`` holds reserve stock until they expire
  (``created_at + hold_hours``); expired pending holds release stock.
- ``confirmed`` holds reserve stock until dispatched.
- ``dispatched`` / ``cancelled`` holds reserve nothing.
"""
from __future__ import annotations
import csv, io
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

STATUSES={"pending_confirmation","confirmed","dispatched","cancelled",
          "returned_ungraded","returned_good","returned_damaged"}

def _dt(s):
    if isinstance(s,datetime): return s if s.tzinfo else s.replace(tzinfo=timezone.utc)
    s=str(s).strip().replace("Z","+00:00")
    d=datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

@dataclass
class Product:
    sku:str; name:str=""; variant:str=""; on_hand:int=0
    reorder_point:int=0; listed:bool=True; unit_cost:float=0.0
    def __post_init__(self):
        if not self.sku: raise ValueError("sku is required")
        if self.on_hand<0: raise ValueError(f"{self.sku}: on_hand cannot be negative")
        if self.reorder_point<0: raise ValueError(f"{self.sku}: reorder_point cannot be negative")
        if self.unit_cost<0: raise ValueError(f"{self.sku}: unit_cost cannot be negative")

@dataclass
class Hold:
    order_id:str; sku:str; qty:int; status:str; created_at:object
    hold_hours:float=48.0; customer:str=""
    def __post_init__(self):
        if self.status not in STATUSES: raise ValueError(f"{self.order_id}: unknown status {self.status!r}")
        if self.qty<=0: raise ValueError(f"{self.order_id}: qty must be positive")
        if self.hold_hours<=0: raise ValueError(f"{self.order_id}: hold_hours must be positive")
        self.created_at=_dt(self.created_at)
    @property
    def expires_at(self): return self.created_at+timedelta(hours=self.hold_hours)
    def is_expired(self,now): return self.status=="pending_confirmation" and _dt(now)>=self.expires_at
    def reserves(self,now):
        return self.status=="confirmed" or (self.status=="pending_confirmation" and not self.is_expired(now))

def _bool(s):
    return str(s).strip().lower() in {"1","true","yes","y","listed"}

def parse_products_csv(text):
    out=[]
    for r in csv.DictReader(io.StringIO(text)):
        if not (r.get("sku") or "").strip(): continue
        out.append(Product(sku=r["sku"].strip(),name=(r.get("name") or "").strip(),
            variant=(r.get("variant") or "").strip(),on_hand=int(float(r.get("on_hand") or 0)),
            reorder_point=int(float(r.get("reorder_point") or 0)),
            listed=_bool(r.get("listed","true")),unit_cost=float(r.get("unit_cost") or 0)))
    return out

def parse_holds_csv(text):
    out=[]
    for r in csv.DictReader(io.StringIO(text)):
        if not (r.get("order_id") or "").strip(): continue
        out.append(Hold(order_id=r["order_id"].strip(),sku=(r.get("sku") or "").strip(),
            qty=int(float(r.get("qty") or 1)),status=(r.get("status") or "").strip(),
            created_at=r["created_at"],hold_hours=float(r.get("hold_hours") or 48),
            customer=(r.get("customer") or "").strip()))
    return out

def analyze(products,holds,now=None,expiring_within_hours=6.0,return_grade_sla_hours=24.0):
    now=_dt(now) if now else datetime.now(timezone.utc)
    skus={}
    for p in products:
        if p.sku in skus: raise ValueError(f"duplicate sku {p.sku}")
        skus[p.sku]=p
    unknown=sorted({h.sku for h in holds if h.sku not in skus})
    rows=[]; actions=[]
    for p in products:
        hs=[h for h in holds if h.sku==p.sku]
        restock_ready=sum(h.qty for h in hs if h.status=="returned_good")
        ungraded=[h for h in hs if h.status=="returned_ungraded"]
        damaged=sum(h.qty for h in hs if h.status=="returned_damaged")
        effective=p.on_hand+restock_ready
        reserving=sorted([h for h in hs if h.reserves(now)],key=lambda h:h.created_at)
        expired=[h for h in hs if h.is_expired(now)]
        reserved=sum(h.qty for h in reserving)
        available=effective-reserved
        # FIFO allocation: earliest orders get stock first.
        remaining=effective; allocations=[]
        for h in reserving:
            got=max(0,min(h.qty,remaining)); remaining-=got
            allocations.append({"order_id":h.order_id,"qty":h.qty,"allocated":got,
                "state":"fulfilled" if got==h.qty else ("partial" if got else "unfulfilled"),
                "status":h.status,"customer":h.customer})
        shortage=max(0,-available)
        if shortage: state="oversold"
        elif available==0: state="out_of_stock"
        elif available<=p.reorder_point: state="low_stock"
        else: state="ok"
        stale=bool(p.listed and available<=0)
        reorder_qty=max(0,p.reorder_point-available+1) if available<=p.reorder_point else 0
        expiring=[h for h in reserving if h.status=="pending_confirmation"
                  and h.expires_at-now<=timedelta(hours=expiring_within_hours)]
        overdue_returns=[h for h in ungraded
                         if now-h.created_at>timedelta(hours=return_grade_sla_hours)]
        row={"sku":p.sku,"name":p.name,"variant":p.variant,"on_hand":p.on_hand,
             "restock_ready":restock_ready,"effective_stock":effective,
             "reserved":reserved,"available":available,"shortage":shortage,
             "state":state,"listed":p.listed,"stale_listing":stale,
             "reorder_point":p.reorder_point,"reorder_qty":reorder_qty,
             "damaged_units":damaged,"ungraded_units":sum(h.qty for h in ungraded),
             "value_at_risk":round(shortage*p.unit_cost,2),
             "allocations":allocations,
             "expired_holds":[h.order_id for h in expired],
             "expiring_holds":[h.order_id for h in expiring],
             "overdue_return_grading":[h.order_id for h in overdue_returns]}
        rows.append(row)
        label=f"{p.sku} {p.name} {p.variant}".strip()
        if shortage:
            actions.append({"priority":1,"type":"oversold","sku":p.sku,
                "message_en":f"{label}: oversold by {shortage} unit(s). Pause the listing/ad and contact unfulfilled buyers before dispatch.",
                "message_bn":f"{label}: {shortage} unit beshi order neya hoyeche. Listing/ad pause kore unfulfilled buyer-der janiye din."})
        elif stale:
            actions.append({"priority":2,"type":"stale_listing","sku":p.sku,
                "message_en":f"{label}: listed but nothing available. Mark sold out or pause the ad.",
                "message_bn":f"{label}: stock nai kintu listing live ache. Sold out mark korun ba ad pause korun."})
        for h in expiring:
            actions.append({"priority":2,"type":"hold_expiring","sku":p.sku,"order_id":h.order_id,
                "message_en":f"Order {h.order_id} ({label}) hold expires at {h.expires_at.isoformat()}. Ask the buyer to confirm now or release the stock.",
                "message_bn":f"Order {h.order_id} ({label}) hold shesh hobe {h.expires_at.isoformat()}. Buyer-ke ekhoni confirm korte bolun, na hole stock chere din."})
        for h in overdue_returns:
            actions.append({"priority":3,"type":"grade_return","sku":p.sku,"order_id":h.order_id,
                "message_en":f"Returned parcel for order {h.order_id} ({label}) is still ungraded past {return_grade_sla_hours:g}h. Grade it and restock good units today.",
                "message_bn":f"Order {h.order_id} ({label}) return parcel ekhono grade kora hoyni. Aajkei grade kore bhalo unit stock-e tulun."})
        if reorder_qty and not shortage:
            actions.append({"priority":4,"type":"reorder","sku":p.sku,
                "message_en":f"{label}: available {available} at/below reorder point {p.reorder_point}. Reorder at least {reorder_qty} unit(s).",
                "message_bn":f"{label}: available {available}, reorder point {p.reorder_point}. Kompokkhe {reorder_qty} unit reorder korun."})
    actions.sort(key=lambda a:(a["priority"],a["sku"],a.get("order_id","")))
    summary={"skus":len(rows),
        "oversold_skus":sum(1 for r in rows if r["state"]=="oversold"),
        "stale_listings":sum(1 for r in rows if r["stale_listing"]),
        "low_stock_skus":sum(1 for r in rows if r["state"]=="low_stock"),
        "expired_holds":sum(len(r["expired_holds"]) for r in rows),
        "expiring_holds":sum(len(r["expiring_holds"]) for r in rows),
        "overdue_return_grading":sum(len(r["overdue_return_grading"]) for r in rows),
        "total_shortage_units":sum(r["shortage"] for r in rows),
        "total_value_at_risk":round(sum(r["value_at_risk"] for r in rows),2),
        "unknown_skus_in_holds":unknown}
    return {"generated_at":now.isoformat(),"summary":summary,"products":rows,"actions":actions}

def render_text(report):
    s=report["summary"]; lines=[
      f"Stock Hold Guard report @ {report['generated_at']}",
      f"SKUs {s['skus']} | oversold {s['oversold_skus']} | stale listings {s['stale_listings']} | low stock {s['low_stock_skus']}",
      f"Expired holds {s['expired_holds']} | expiring soon {s['expiring_holds']} | overdue return grading {s['overdue_return_grading']}",
      f"Shortage {s['total_shortage_units']} unit(s), value at risk {s['total_value_at_risk']:.2f}",""]
    for r in report["products"]:
        lines.append(f"{r['sku']} {r['name']} {r['variant']}: effective {r['effective_stock']} "
                     f"reserved {r['reserved']} available {r['available']} [{r['state']}]"
                     +(" STALE LISTING" if r["stale_listing"] else ""))
    if report["actions"]:
        lines+=["","Actions:"]
        for a in report["actions"]: lines.append(f" P{a['priority']} {a['message_en']}")
    if s["unknown_skus_in_holds"]:
        lines+=["",f"Warning: holds reference unknown SKUs: {', '.join(s['unknown_skus_in_holds'])}"]
    return "\n".join(lines)
