"""Read-only reconciliation of legacy stock movements (catalog_db) against legacy orders (order_db) — ERD 10.4 step 0.

    python infra/db/reconcile_reservations.py <export_dir> <report.md>

Input: CSV exports made with `\\copy (...) TO STDOUT WITH CSV HEADER` from a COPY of the legacy databases (never the
live volume): catalog_inventory_logs.csv, catalog_books.csv, order_orders.csv, order_items.csv and, when available,
shipping_shipments.csv (order_id, order_code, status, picked_up_at, delivered_at, cancelled_at, is_tombstone).
A reservation of a SHIPPING/DELIVERED order is never classified as consumable from order_db alone: the hand-over or
delivery must be proven by the Shipping export (Architect P6-04: "không tự consume").
Output: a Markdown table classifying every order referenced by a RESERVE/RELEASE movement, plus orphans, duplicates
and books whose stock differs from the sum of movements. Nothing is written to any database: each case is either
"enough evidence" (what a reviewed reconstruction would do) or "manual list" (a person decides, with evidence).
Reservations reconstructed for baseline orders must use the key uuid5(LEGACY_RESERVATION_NS, order_code)
(bookstore_shared.contracts) so that an order never gets two reservations.
"""
import csv
import pathlib
import sys
import uuid
from collections import defaultdict

LEGACY_RESERVATION_NS = uuid.UUID("6f1b6c5e-5f2a-4c39-9a52-7d5a8b0c3e11")


def load(d: pathlib.Path, name: str, optional: bool = False) -> list[dict]:
    path = d / f"{name}.csv"
    if optional and not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


HANDED_OVER = ("PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED", "RETURNED")


def main(export_dir: str, out: str) -> int:
    d = pathlib.Path(export_dir)
    logs, books = load(d, "catalog_inventory_logs"), {b["id"]: b for b in load(d, "catalog_books")}
    orders = {o["order_code"]: o for o in load(d, "order_orders")}
    ships = {s["order_code"]: s for s in load(d, "shipping_shipments", optional=True)}
    has_ship = bool(ships)
    by_id = {o["id"]: o for o in orders.values()}
    items = defaultdict(dict)
    for it in load(d, "order_items"):
        items[it["order_id"]][it["book_id"]] = items[it["order_id"]].get(it["book_id"], 0) + int(it["quantity"])

    reserve, release, seen_pairs, dups = defaultdict(lambda: defaultdict(int)), defaultdict(lambda: defaultdict(int)), defaultdict(int), []
    for lg in logs:
        if lg["action_type"] not in ("RESERVE", "RELEASE"):
            continue
        key = (lg["reference_code"], lg["book_id"], lg["action_type"])
        seen_pairs[key] += 1
        if seen_pairs[key] == 2:
            dups.append(key)
        target = reserve if lg["action_type"] == "RESERVE" else release
        target[lg["reference_code"]][lg["book_id"]] += abs(int(lg["change_amount"]))

    rows = []
    for code in sorted(set(reserve) | set(release)):
        o = orders.get(code)
        res, rel = dict(reserve.get(code, {})), dict(release.get(code, {}))
        if o is None:
            verdict, plan = "Danh sách thủ công", "Biến động không khớp đơn nào (REPRO-11): không tạo phiếu, không tự cộng kho; Admin kiểm kê rồi điều chỉnh có lý do"
            status = "—"
        else:
            status, match = o["status"], res == items.get(o["id"], {})
            if not res:
                verdict, plan = "Danh sách thủ công", "Có RELEASE nhưng không có RESERVE"
            elif not match:
                verdict, plan = "Danh sách thủ công", "RESERVE không khớp dòng đơn (sách/số lượng)"
            elif status in ("PENDING_PAYMENT", "CONFIRMED", "PROCESSING") and not rel:
                sh = ships.get(code)
                if sh and sh["status"] in HANDED_OVER:
                    verdict, plan = "Danh sách thủ công", f"Đơn {status} nhưng vận đơn đã {sh['status']}: mâu thuẫn, cần người xác minh"
                else:
                    verdict, plan = "Đủ bằng chứng", "Tái tạo phiếu HELD từ order_items" + (f" (vận đơn {sh['status']}, chưa bàn giao)" if sh else "")
            elif status in ("SHIPPING", "DELIVERED") and not rel:
                sh = ships.get(code)
                if sh and sh["status"] == "DELIVERED" and sh["delivered_at"] and status == "DELIVERED":
                    verdict, plan = "Đủ bằng chứng", (f"Bằng chứng Shipping: vận đơn DELIVERED lúc {sh['delivered_at']}. Bước tái tạo đã duyệt ghi phiếu "
                                                      "CONSUMED + delivered_at; không tự động")
                elif sh and sh["status"] in HANDED_OVER and status == "SHIPPING":
                    verdict, plan = "Đủ bằng chứng", f"Bằng chứng Shipping: vận đơn {sh['status']}. Bước tái tạo đã duyệt ghi phiếu CONSUMED; không tự động"
                else:
                    verdict, plan = "Danh sách thủ công", ("Chưa có bằng chứng bàn giao/giao hàng từ Shipping" if not has_ship else
                                                           f"Vận đơn {sh['status'] if sh else 'không có'} không chứng minh bàn giao") + ": không tự CONSUMED"
            elif status == "CANCELLED" and rel == res:
                verdict, plan = "Đủ bằng chứng", "Phiếu RELEASED"
            elif status == "CANCELLED" and not rel:
                verdict, plan = "Danh sách thủ công", "Đơn hủy có RESERVE nhưng không có RELEASE: có dấu hiệu chưa trả kho; kiểm đếm thực tế trước khi trả"
            else:
                verdict, plan = "Danh sách thủ công", "RESERVE/RELEASE không nhất quán với trạng thái đơn"
        fmt = lambda m: ", ".join(f"{books.get(b, {}).get('title', b[:8])} ×{q}" for b, q in sorted(m.items())) or "—"  # noqa: E731
        rows.append((code, status, fmt(res), fmt(rel), verdict, plan, str(uuid.uuid5(LEGACY_RESERVATION_NS, code)) if o else "—"))

    referenced = set(reserve) | set(release)
    no_reserve = [o for o in orders.values() if o["inventory_released"] in ("f", "false", "False") and o["order_code"] not in reserve
                  and o["status"] != "CANCELLED"]
    stock_diff = []
    sums = defaultdict(int)
    for lg in logs:
        sums[lg["book_id"]] += int(lg["change_amount"])
    for bid, b in books.items():
        moves = [lg for lg in logs if lg["book_id"] == bid]
        if moves:
            first_before = int(sorted(moves, key=lambda x: x["created_at"])[0]["stock_before"])
            if first_before + sums[bid] != int(b["stock_quantity"]):
                stock_diff.append((b["title"], first_before, sums[bid], b["stock_quantity"]))

    lines = ["# P6-04 — Đối chiếu biến động kho legacy với đơn hàng legacy (chỉ đọc)", "",
             f"Nguồn: bản xuất CSV từ bản sao legacy `bs3p-p600-legacy-copy` (`infra/db/reconcile_reservations.py`, checksum trong evidence). "
             + ("Có bản xuất Shipping (bằng chứng bàn giao/giao hàng). " if has_ship else "Không có bản xuất Shipping: đơn SHIPPING/DELIVERED vào danh sách thủ công. ")
             +
             f"{sum(1 for lg in logs if lg['action_type'] in ('RESERVE', 'RELEASE'))} biến động RESERVE/RELEASE, {len(orders)} đơn. "
             "**Không ghi vào database nào.** Khóa phiếu khi tái tạo cho đơn baseline: `uuid5(LEGACY_RESERVATION_NS, order_code)`.", "",
             "| Mã đơn | Trạng thái đơn | RESERVE | RELEASE | Kết luận | Xử lý đề xuất | Khóa phiếu nếu tái tạo |", "|---|---|---|---|---|---|---|"]
    lines += [f"| `{c}` | {s} | {r} | {rl} | **{v}** | {p} | `{k}` |" for c, s, r, rl, v, p, k in rows]
    lines += ["", f"- Biến động lặp cho cùng (đơn, sách, loại): {len(dups)}" + (": " + ", ".join(f"`{c}`/{a}" for c, _, a in dups) if dups else ""),
              f"- Đơn `inventory_released = false` chưa hủy mà không có RESERVE: {len(no_reserve)}"
              + (" — " + ", ".join(f"`{o['order_code']}` ({o['status']})" for o in no_reserve) if no_reserve else ""),
              f"- Sách có biến động mà tồn hiện tại ≠ tồn trước biến động đầu + Σ thay đổi: {len(stock_diff)}"
              + ("".join(f"\n  - {t}: {a} + ({s}) ≠ {c}" for t, a, s, c in stock_diff) if stock_diff else ""),
              f"- Đơn không có biến động RESERVE/RELEASE nào: {len(set(orders) - referenced)} (đơn tạo trước khi baseline ghi sổ, hoặc đơn VNPay chưa giữ kho)", ""]
    pathlib.Path(out).write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(rows)} orders classified; enough={sum(1 for r in rows if r[4] == 'Đủ bằng chứng')} manual={sum(1 for r in rows if r[4] != 'Đủ bằng chứng')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
