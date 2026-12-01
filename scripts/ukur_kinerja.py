#!/usr/bin/env python3
import argparse
import json
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

parser = argparse.ArgumentParser(description="Ukur target kinerja QR-08, QR-09, dan QR-10 pada database uji Kintakun.")
parser.add_argument("--url", default="http://localhost:8069")
parser.add_argument("--db", required=True, help="Gunakan database uji; skrip membuat pesanan dan stok baru.")
parser.add_argument("--admin-password", default="admin")
parser.add_argument("--password", default="kintakun123", help="Password akun role Kintakun")
parser.add_argument("--users", type=int, default=10)
parser.add_argument("--requests", type=int, default=20, help="Permintaan per pengguna untuk QR-09")
parser.add_argument("--output")
args = parser.parse_args()

def rpc(service, method, *params):
    body = json.dumps({"jsonrpc": "2.0", "method": "call", "params": {"service": service, "method": method, "args": params}})
    request = urllib.request.Request(f"{args.url}/jsonrpc", body.encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = json.load(response)
    if "error" in payload:
        raise RuntimeError(payload["error"]["data"]["message"])
    return payload.get("result")


def login(user, password):
    uid = rpc("common", "authenticate", args.db, user, password, {})
    if not uid:
        raise SystemExit(f"Login gagal untuk {user}")

    def call(model, method, *a, **kw):
        return rpc("object", "execute_kw", args.db, uid, password, model, method, list(a), kw)

    return call


def timed(fn):
    start = time.perf_counter()
    result = fn()
    return time.perf_counter() - start, result


def summary(samples, target):
    samples = sorted(samples)
    p95 = samples[max(0, int(round(0.95 * len(samples))) - 1)]
    within = sum(s <= target for s in samples) / len(samples) * 100
    return {
        "n": len(samples),
        "rata": statistics.mean(samples),
        "p95": p95,
        "maks": samples[-1],
        "persen": within,
    }


admin = login("admin", args.admin_password)
sales = login("staf_sales", args.password)
inventory = login("staf_inventory", args.password)

agent = admin("res.partner", "search", [("is_kintakun_agent", "=", True), ("agent_tier", "=", "prioritas")], limit=1)[0]
products = admin("product.product", "search", [("sale_ok", "=", True), ("default_code", "like", "KTK-")])
location = admin("stock.warehouse", "search_read", [], fields=["lot_stock_id"], limit=1)[0]["lot_stock_id"][0]
for product in products:
    quant = admin("stock.quant", "create", {"product_id": product, "location_id": location, "inventory_quantity": 100000})
    admin("stock.quant", "action_apply_inventory", [quant])

line_spec = {"partner_id": {}, "pricelist_id": {}, "amount_total": {}}


def price_request(i):
    def save_and_read():
        order = sales("sale.order", "create", {"partner_id": agent, "order_line": [
            [0, 0, {"product_id": products[i % len(products)], "product_uom_qty": 5}]]})
        return sales("sale.order", "read", [order], fields=["kintakun_pricing_state", "amount_total", "order_line"])[0]

    duration, order = timed(save_and_read)
    assert order["kintakun_pricing_state"] == "applied", "harga khusus tidak terhitung"
    return duration


with ThreadPoolExecutor(max_workers=args.users) as pool:
    qr09 = list(pool.map(price_request, range(args.users * args.requests)))

form_samples = []
for _ in range(30):
    form_samples.append(timed(lambda: (
        sales("sale.order", "get_views", [[False, "form"], [False, "search"]]),
        sales("sale.order", "onchange", [], {}, [], line_spec),
    ))[0])

confirm_samples = []
for _ in range(5):
    lines = [[0, 0, {"product_id": products[j % len(products)], "product_uom_qty": 1}] for j in range(50)]
    order = sales("sale.order", "create", {"partner_id": agent, "order_line": lines})
    confirm_samples.append(timed(lambda: sales("sale.order", "action_confirm", [order]))[0])

sync_samples = []
for _ in range(5):
    order = sales("sale.order", "create", {"partner_id": agent, "order_line": [[0, 0, {"product_id": products[0], "product_uom_qty": 2}]]})
    sales("sale.order", "action_confirm", [order])
    picking = inventory("stock.picking", "search", [("sale_id", "=", order), ("state", "=", "assigned")])[0]
    inventory("stock.picking", "action_kintakun_start_check", [picking])
    for line in inventory("kintakun.fulfillment.check.line", "search_read", [("picking_id", "=", picking)], fields=["qty_demand"]):
        inventory("kintakun.fulfillment.check.line", "write", [line["id"]], {"qty_checked": line["qty_demand"], "product_ok": True})
    inventory("stock.picking", "action_kintakun_finish_check", [picking])
    duration, _ = timed(lambda: inventory("stock.picking", "button_validate", [picking]))
    invoices = admin("sale.order", "read", [order], fields=["invoice_ids"])[0]["invoice_ids"]
    assert invoices, "faktur tidak terbentuk"
    sync_samples.append(duration)

rows = [
    ("QR-09", f"Kalkulasi harga khusus ({args.users} pengguna bersamaan)", 2, "≥ 95% permintaan ≤ 2 detik", summary(qr09, 2), 95),
    ("QR-10", "Muat formulir quick-entry", 3, "≤ 3 detik", summary(form_samples, 3), 100),
    ("QR-10", "Penerbitan SO 50 baris (Confirm)", 5, "≤ 5 detik", summary(confirm_samples, 5), 100),
    ("QR-08", "Validasi pengiriman sampai stok terpotong dan draf faktur terbentuk", 10, "≤ 10 detik", summary(sync_samples, 10), 100),
]
report = [
    "| ID | Skenario | Target | n | Rata-rata (s) | P95 (s) | Maks (s) | Memenuhi target | Status |",
    "|---|---|---|---|---|---|---|---|---|",
]
for qid, name, _target, target_text, s, needed in rows:
    status = "Lulus" if s["persen"] >= needed else "Tidak lulus"
    report.append(
        f"| {qid} | {name} | {target_text} | {s['n']} | {s['rata']:.3f} | {s['p95']:.3f} | {s['maks']:.3f} | {s['persen']:.0f}% | {status} |"
    )
text = "\n".join(report)
print(text)
if args.output:
    with open(args.output, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
