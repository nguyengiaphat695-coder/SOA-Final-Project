import { apiFetch, isAdmin, requireAuth, sessionReady } from "./api.js";
import { bindAdminReviews } from "./reviews.js";
import { bindAdminWork } from "./admin-work.js";
import { bindAdminDashboard } from "./admin-dashboard.js";
import {
  bindFallbackImages,
  escapeHtml,
  FALLBACK_COVER,
  formatDateTime,
  formatVnd,
  initLayout,
  normalizeBook,
  renderBadge,
  renderPagination,
  renderTrackingTimeline,
  showToast,
} from "./ui.js";

const SHIPMENT_NEXT = {
  READY_TO_SHIP: [{ status: "PICKED_UP", label: "Bàn giao cho đơn vị vận chuyển" }],
  PICKED_UP: [{ status: "IN_TRANSIT", label: "Đang trung chuyển" }],
  IN_TRANSIT: [{ status: "OUT_FOR_DELIVERY", label: "Đang giao hàng" }],
  OUT_FOR_DELIVERY: [
    { status: "DELIVERED", label: "Giao thành công" },
    { status: "DELIVERY_FAILED", label: "Giao thất bại / khách từ chối" },
  ],
  DELIVERY_FAILED: [{ status: "OUT_FOR_DELIVERY", label: "Giao lại" }],
};

let categories = [];
let publishers = [];
let cachedBooks = [];
const pageState = { books: 1, orders: 1, shipments: 1, payments: 1 };

function switchAdminTab(tabName) {
  document.querySelectorAll(".admin-tab").forEach((btn) => {
    const active = btn.dataset.adminTab === tabName;
    if (active) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
    btn.className = active
      ? "admin-tab px-4 py-2.5 rounded-xl text-sm font-bold bg-[#C92127] text-white"
      : "admin-tab px-4 py-2.5 rounded-xl text-sm font-bold text-gray-600 hover:bg-gray-100";
  });
  document.querySelectorAll(".admin-section").forEach((sec) => {
    if (sec.id === `tab-${tabName}`) sec.classList.remove("hidden");
    else sec.classList.add("hidden");
  });
}

let authorsList = [];
const picked = { authors: [], translators: [] };

async function loadMetaLists() {
  const [cats, pubs, authors] = await Promise.all([
    apiFetch("/api/v1/categories"),
    apiFetch("/api/v1/publishers"),
    apiFetch("/api/v1/admin/authors"),
  ]);
  categories = cats;
  publishers = pubs;
  authorsList = authors;

  document.getElementById("bf-category").innerHTML = categories
    .map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`)
    .join("");
  document.getElementById("bf-publisher").innerHTML = publishers
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
    .join("");
  // Same names are different people: show the disambiguation so the admin picks the right record.
  const options = authorsList
    .map((a) => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.display_name)}${a.disambiguation ? ` (${escapeHtml(a.disambiguation)})` : ""}</option>`)
    .join("");
  document.getElementById("bf-author-pick").innerHTML = options;
  document.getElementById("bf-translator-pick").innerHTML = options;
}

function renderPicked(kind) {
  const list = document.getElementById(kind === "authors" ? "bf-authors" : "bf-translators");
  list.innerHTML = picked[kind]
    .map((id, i) => {
      const a = authorsList.find((x) => x.id === id);
      return `<li class="flex items-center justify-between gap-2"><span>${escapeHtml(a ? a.display_name : id)}</span>
        <span class="whitespace-nowrap">
          <button type="button" data-kind="${kind}" data-up="${i}" class="px-1.5 border rounded">↑</button>
          <button type="button" data-kind="${kind}" data-rm="${i}" class="px-1.5 border rounded text-rose-700">×</button>
        </span></li>`;
    })
    .join("");
  list.querySelectorAll("[data-up]").forEach((b) =>
    b.addEventListener("click", () => {
      const i = Number(b.dataset.up);
      if (i > 0) [picked[kind][i - 1], picked[kind][i]] = [picked[kind][i], picked[kind][i - 1]];
      renderPicked(kind);
    })
  );
  list.querySelectorAll("[data-rm]").forEach((b) =>
    b.addEventListener("click", () => {
      picked[kind].splice(Number(b.dataset.rm), 1);
      renderPicked(kind);
    })
  );
}

async function loadLowStock() {
  try {
    const data = await apiFetch("/api/v1/admin/inventory/low-stock");
    document.getElementById("low-stock-count").textContent = String(data.items.length);
    return data.items;
  } catch {
    return [];
  }
}

async function showLedger(bookId, title) {
  const data = await apiFetch(`/api/v1/admin/inventory/movements?book_id=${encodeURIComponent(bookId)}&size=100`);
  document.getElementById("ledger-title").textContent = `Sổ biến động kho — ${title}`;
  const label = { RECEIPT: "Nhập kho", ADJUSTMENT: "Điều chỉnh", RESERVE: "Giữ cho đơn", RELEASE: "Trả giữ", CONSUME: "Xuất (bàn giao)", RETURN_RESTOCK: "Nhập lại hàng hoàn", RETURN_WRITE_OFF: "Hàng hoàn hỏng" };
  document.getElementById("ledger-body").innerHTML = `
    <table class="w-full text-left border-collapse">
      <thead><tr class="border-b bg-gray-50 text-gray-500 uppercase"><th class="p-2">Thời điểm</th><th class="p-2">Loại</th><th class="p-2 text-right">SL</th>
        <th class="p-2 text-right">Trước → Sau</th><th class="p-2">Chứng từ / Lý do / Đơn</th><th class="p-2">Ghi chú</th><th class="p-2">Người</th></tr></thead>
      <tbody class="divide-y">${data.items
        .map(
          (m) => `<tr><td class="p-2 whitespace-nowrap">${escapeHtml(formatDateTime(m.created_at))}</td><td class="p-2">${escapeHtml(label[m.movement_type] || m.movement_type)}</td>
          <td class="p-2 text-right">${m.quantity}</td><td class="p-2 text-right whitespace-nowrap">${m.available_before} → ${m.available_after}</td>
          <td class="p-2">${escapeHtml(m.document_no || m.reason_code || (m.order_id ? `Đơn ${m.order_id.slice(0, 8)}` : ""))}</td>
          <td class="p-2">${escapeHtml(m.note || "")}</td><td class="p-2">${escapeHtml(m.actor_type)}</td></tr>`
        )
        .join("") || `<tr><td colspan="7" class="p-3 text-gray-500">Chưa có biến động.</td></tr>`}</tbody>
    </table>`;
  document.getElementById("ledger-modal").classList.remove("hidden");
}

async function loadAdminBooks() {
  const q = document.getElementById("admin-book-q").value.trim();
  const includeInactive = document.getElementById("admin-book-inactive").checked;
  const qs = new URLSearchParams({ page: String(pageState.books), size: "10", status: includeInactive ? "all" : "active" });
  if (q) qs.set("q", q);

  const data = await apiFetch(`/api/v1/admin/books?${qs.toString()}`);
  cachedBooks = (data.items || []).map((b) => ({ ...normalizeBook(b), held: b.held || 0 }));
  loadLowStock();

  const tbody = document.getElementById("admin-books-tbody");
  tbody.innerHTML = cachedBooks
    .map(
      (b) => `
      <tr class="hover:bg-gray-50/70">
        <td class="p-3">
          <div class="flex items-center gap-3">
            <img src="${escapeHtml(b.cover_url || FALLBACK_COVER)}" alt="" data-fallback="1" class="w-10 h-14 object-contain rounded border border-gray-200 bg-gray-50 shrink-0" />
            <div class="min-w-0 max-w-xs">
              <div class="font-bold text-gray-900 truncate">${escapeHtml(b.title)}</div>
              <div class="text-xs text-gray-500 truncate">${escapeHtml(b.author)} &bull; ${escapeHtml(b.publisher_name)}</div>
            </div>
          </div>
        </td>
        <td class="p-3 text-xs">
          <div class="font-mono text-gray-700">${escapeHtml(b.isbn)}</div>
          <div class="text-gray-500 mt-0.5">${escapeHtml(b.category_name)}</div>
        </td>
        <td class="p-3 text-right text-xs">
          <div class="font-extrabold text-[#C92127]">${formatVnd(b.sale_price)}</div>
          <div class="text-gray-400 line-through">${formatVnd(b.original_price)}</div>
        </td>
        <td class="p-3 text-center whitespace-nowrap">
          <span class="px-2.5 py-1 rounded-full text-xs font-extrabold ${
            b.stock_quantity > 5 ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
          }">${b.stock_quantity}</span>
          <span class="text-xs text-gray-500"> / ${b.held}</span>
        </td>
        <td class="p-3 text-center">
          <span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
            b.is_active ? "bg-emerald-100 text-emerald-800" : "bg-gray-200 text-gray-600"
          }">${b.is_active ? "Đang bán" : "Ngừng kinh doanh"}</span>
        </td>
        <td class="p-3 text-right space-x-1 whitespace-nowrap">
          <button type="button" data-inv-book="${escapeHtml(b.id)}" class="btn-inv-book px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-bold text-slate-800">Kho</button>
          <button type="button" data-edit-book="${escapeHtml(b.id)}" class="btn-edit-book px-2.5 py-1 rounded-lg border border-gray-300 hover:bg-gray-50 text-xs font-bold">Sửa</button>
          <button type="button" data-toggle-book="${escapeHtml(b.id)}" class="btn-toggle-book px-2.5 py-1 rounded-lg border ${
            b.is_active ? "border-rose-200 text-rose-700 hover:bg-rose-50" : "border-emerald-200 text-emerald-700 hover:bg-emerald-50"
          } text-xs font-bold">${b.is_active ? "Ngừng bán" : "Mở bán"}</button>
        </td>
      </tr>
    `
    )
    .join("");

  bindFallbackImages(tbody);

  tbody.querySelectorAll(".btn-edit-book").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        openBookModal(normalizeBook(await apiFetch(`/api/v1/books/${encodeURIComponent(btn.dataset.editBook)}`)), true);
      } catch (err) {
        showToast(err.message || "Không thể tải sách", "error");
      }
    });
  });

  tbody.querySelectorAll(".btn-inv-book").forEach((btn) => {
    btn.addEventListener("click", () => {
      const book = cachedBooks.find((x) => x.id === btn.dataset.invBook);
      if (!book) return;
      document.getElementById("inv-book-id").value = book.id;
      document.getElementById("inv-book-title").textContent = book.title;
      document.getElementById("inv-current").textContent = `${book.stock_quantity} quyển`;
      document.getElementById("inv-held").textContent = `${book.held} quyển`;
      document.getElementById("inv-value").value = "10";
      document.getElementById("inv-doc").value = "";
      document.getElementById("inv-note").value = "";
      document.querySelector('input[name="inv_mode"][value="receipt"]').checked = true;
      syncInvMode();
      document.getElementById("inv-modal").classList.remove("hidden");
    });
  });

  tbody.querySelectorAll(".btn-toggle-book").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const book = cachedBooks.find((x) => x.id === btn.dataset.toggleBook);
      if (!book) return;
      try {
        await apiFetch(`/api/v1/admin/books/${encodeURIComponent(book.id)}/status`, {
          method: "PATCH",
          body: JSON.stringify({ is_active: !book.is_active }),
        });
        showToast(book.is_active ? "Đã ngừng kinh doanh đầu sách" : "Đã mở bán lại đầu sách");
        loadAdminBooks();
      } catch (err) {
        showToast(err.message || "Không thể đổi trạng thái", "error");
      }
    });
  });

  renderPagination(document.getElementById("admin-books-pagination"), data.page, Math.max(1, Math.ceil(data.total / data.size)), (p) => {
    pageState.books = p;
    loadAdminBooks();
  });
}

function syncInvMode() {
  const mode = document.querySelector('input[name="inv_mode"]:checked').value;
  document.getElementById("inv-doc-wrap").classList.toggle("hidden", mode !== "receipt");
  document.getElementById("inv-reason-wrap").classList.toggle("hidden", mode !== "adjust");
  document.getElementById("inv-value-label").textContent =
    mode === "receipt" ? "Số lượng nhập" : mode === "adjust" ? "Số điều chỉnh (+ tăng / − giảm)" : "Số đếm thực tế trong kho (gồm cả hàng đang giữ)";
  document.getElementById("inv-note-req").textContent = mode === "receipt" ? "(tùy chọn)" : "*";
}

function openBookModal(book = null, isEdit = false) {
  document.getElementById("book-modal-title").textContent = isEdit ? "Cập nhật thông tin sách" : "Thêm đầu sách mới";
  document.getElementById("bf-id").value = book ? book.id : "";
  document.getElementById("bf-isbn").value = book ? book.isbn : "";
  document.getElementById("bf-title").value = book ? book.title : "";
  document.getElementById("bf-cover").value = book?.cover_url || "";
  if (book) {
    document.getElementById("bf-category").value = book.category_id;
    document.getElementById("bf-publisher").value = book.publisher_id;
  }
  document.getElementById("bf-year").value = book?.publish_year ?? "";
  document.getElementById("bf-pages").value = book?.pages ?? "";
  document.getElementById("bf-weight").value = book?.weight_grams ?? "";
  document.getElementById("bf-orig-price").value = book ? String(book.original_price) : "120000";
  document.getElementById("bf-sale-price").value = book ? String(book.sale_price) : "96000";
  document.getElementById("bf-threshold").value = book && book.low_stock_threshold != null ? String(book.low_stock_threshold) : "5";
  document.getElementById("bf-featured").checked = book ? Boolean(book.is_featured) : false;
  document.getElementById("bf-desc").value = book ? book.description || "" : "";
  picked.authors = book && book._authors ? book._authors.map((a) => a.id) : [];
  picked.translators = book && book._translators ? book._translators.map((a) => a.id) : [];
  renderPicked("authors");
  renderPicked("translators");
  document.getElementById("book-modal").classList.remove("hidden");
}

async function loadAdminOrders() {
  const q = document.getElementById("admin-order-q").value.trim();
  const statusFilter = document.getElementById("admin-order-status").value;
  const qs = new URLSearchParams({ page: String(pageState.orders), size: "10" });
  if (q) qs.set("q", q);
  if (["to_pack", "failed", "returning"].includes(statusFilter)) qs.set("queue", statusFilter);
  else if (statusFilter) qs.set("status", statusFilter);

  const data = await apiFetch(`/api/v1/admin/orders?${qs.toString()}`);
  const tbody = document.getElementById("admin-orders-tbody");

  tbody.innerHTML = (data.items || [])
    .map((o) => {
      const actions = [];
      if (o.status === "CONFIRMED") {
        actions.push(`<button type="button" data-start="${escapeHtml(o.id)}" class="btn-ao-start px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-bold">Bắt đầu đóng gói</button>`);
      }
      if (["PENDING_PAYMENT", "CONFIRMED", "PROCESSING"].includes(o.status)) {
        actions.push(`<button type="button" data-cancel="${escapeHtml(o.id)}" data-code="${escapeHtml(o.order_code)}" class="btn-ao-cancel px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-bold">Hủy</button>`);
      }
      actions.push(`<button type="button" data-order-view="${escapeHtml(o.id)}" class="btn-ao-view px-2.5 py-1 rounded-lg border border-gray-300 text-xs font-bold">Xem</button>`);
      return `
        <tr class="hover:bg-gray-50/70">
          <td class="p-3">
            <div class="font-mono font-bold text-gray-900">${escapeHtml(o.order_code)}</div>
            <div class="text-[11px] text-gray-500">${formatDateTime(o.created_at)}</div>
          </td>
          <td class="p-3 text-xs">
            <div class="font-bold text-gray-800">${escapeHtml(o.recipient_name)}</div>
            <div class="text-gray-500">${escapeHtml(o.recipient_phone)} &bull; ${escapeHtml(o.province)}</div>
          </td>
          <td class="p-3 text-right font-extrabold text-[#C92127]">${formatVnd(o.total_amount)}</td>
          <td class="p-3 text-center space-y-1">
            <div class="text-xs font-bold">${escapeHtml(o.payment_method)}</div>
            <div>${renderBadge(o.payment_status, "payment")}</div>
          </td>
          <td class="p-3 text-center">${renderBadge(o.status, "order")}</td>
          <td class="p-3 text-right space-x-1 whitespace-nowrap">${actions.join("")}</td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".btn-ao-start").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/v1/admin/orders/${encodeURIComponent(btn.dataset.start)}/start-processing`, { method: "POST" });
        showToast("Đơn đã chuyển sang PROCESSING");
        await loadAdminOrders();
      } catch (err) {
        showToast(err.message || "Không thể chuyển trạng thái đơn", "error");
      }
    });
  });

  tbody.querySelectorAll(".btn-ao-cancel").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const reason = (window.prompt(`Lý do hủy đơn ${btn.dataset.code} (bắt buộc, ít nhất 5 ký tự):`) || "").trim();
      if (!reason) return;
      if (reason.length < 5) {
        showToast("Lý do hủy cần ít nhất 5 ký tự", "error");
        return;
      }
      try {
        await apiFetch(`/api/v1/admin/orders/${encodeURIComponent(btn.dataset.cancel)}/cancel`, {
          method: "POST",
          body: JSON.stringify({ reason }),
        });
        showToast("Đã hủy đơn; kho và voucher được trả lại qua outbox");
        await Promise.allSettled([loadAdminOrders(), loadAdminBooks(), loadAdminVouchers()]);
      } catch (err) {
        showToast(err.message || "Không thể hủy đơn", "error");
      }
    });
  });

  tbody.querySelectorAll(".btn-ao-view").forEach((btn) => {
    btn.addEventListener("click", async () => {
      let d;
      try {
        d = await apiFetch(`/api/v1/admin/orders/${encodeURIComponent(btn.dataset.orderView)}`);
      } catch (err) {
        showToast(err.message || "Không tải được đơn hàng", "error");
        return;
      }
      const order = d.order;
      document.getElementById("ao-modal-title").textContent = `Đơn hàng ${order.order_code}`;
      document.getElementById("ao-modal-body").innerHTML = `
        <div class="flex flex-wrap gap-2">${renderBadge(order.status, "order")} ${renderBadge(order.payment_status, "payment")}
          <span class="text-xs font-bold">${escapeHtml(order.payment_method)}</span></div>
        ${order.cancel_note ? `<div class="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs"><strong>Lý do hủy:</strong> ${escapeHtml(order.cancel_note)}</div>` : ""}
        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-xs">
          <strong>Giao tới:</strong> ${escapeHtml(order.recipient_name)} (${escapeHtml(order.recipient_phone)}) — ${escapeHtml(order.street_address)}, ${escapeHtml(order.ward)}, ${escapeHtml(order.province)}
          <div class="mt-1 text-gray-500">Khách: ${escapeHtml(order.customer_email || "")}</div>
        </div>
        <div class="divide-y divide-gray-100 border border-gray-200 rounded-xl">
          ${d.items.map((i) => `<div class="p-3 flex justify-between text-xs"><span><strong>${escapeHtml(i.title_snapshot)}</strong> · ${escapeHtml(i.isbn_snapshot)} · ${formatVnd(i.unit_price)} &times; ${i.quantity}</span><span class="font-bold">${formatVnd(i.line_total)}</span></div>`).join("")}
          <div class="p-3 text-xs flex justify-between"><span>Tiền sách ${formatVnd(order.subtotal)} − giảm ${formatVnd(order.discount_amount)} + phí ${formatVnd(order.shipping_fee)}</span><strong class="text-[#C92127]">${formatVnd(order.total_amount)}</strong></div>
        </div>
        ${d.voucher ? `<div class="text-xs">Voucher <strong>${escapeHtml(d.voucher.voucher_code)}</strong>: ${formatVnd(d.voucher.discount_amount)} (${escapeHtml(d.voucher.status)})</div>` : ""}
        ${(d.refund_requests || []).map((r) => `<div class="text-xs">Hoàn tiền mô phỏng ${formatVnd(r.amount)}: <strong>${escapeHtml(r.status)}</strong></div>`).join("")}
        ${order.status === "RETURNING" ? `
          <form id="return-inspection" class="border border-gray-200 rounded-xl p-3 space-y-2">
            <h4 class="font-bold text-sm">Kiểm tra hàng hoàn</h4>
            ${d.items.map((i) => `<label class="flex flex-wrap justify-between gap-2 items-center text-xs">
              <span>${escapeHtml(i.title_snapshot)} · ${i.quantity} cuốn</span>
              <span>Số sách còn bán được
                <input class="w-16 p-1 border rounded" type="number" min="0" max="${i.quantity}" required
                  data-book-id="${escapeHtml(i.book_id)}" data-quantity="${i.quantity}" />
              </span>
            </label>`).join("")}
            <p class="text-xs text-gray-600">Các cuốn còn lại được ghi nhận là sách hỏng.</p>
            <button type="submit" class="px-3 py-2 rounded-lg bg-indigo-600 text-white text-xs font-bold">Xác nhận nhận hàng hoàn</button>
          </form>` : ""}
        <div>
          <div class="text-xs font-extrabold text-gray-800 mb-1">Lịch sử trạng thái</div>
          <ol class="text-xs space-y-1">${d.history.map((h) => `<li>${escapeHtml(formatDateTime(h.created_at))} · ${escapeHtml(h.from_status || "—")} → <strong>${escapeHtml(h.to_status)}</strong> · ${escapeHtml(h.actor_type)}${h.reason ? ` · ${escapeHtml(h.reason)}` : ""}</li>`).join("")}</ol>
        </div>
        <div>
          <div class="text-xs font-extrabold text-gray-800 mb-1">Sự kiện outbox (giao tiếp với dịch vụ khác)</div>
          <table class="w-full text-[11px]"><thead><tr class="text-gray-500 text-left"><th>#</th><th>Đích</th><th>Sự kiện</th><th>Trạng thái</th><th>Ghi chú</th></tr></thead>
          <tbody>${(d.outbox || []).map((e) => `<tr class="border-t border-gray-100"><td>${e.aggregate_seq}</td><td>${escapeHtml(e.destination)}</td><td>${escapeHtml(e.event_type)}</td><td><strong>${escapeHtml(e.status)}</strong> (${e.attempts})</td><td class="text-gray-500">${escapeHtml(e.last_error || "")}</td></tr>`).join("")}</tbody></table>
        </div>
      `;
      document.getElementById("return-inspection")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const submit = form.querySelector("button[type=submit]");
        const lines = Array.from(form.querySelectorAll("[data-book-id]"), (input) => ({
          book_id: input.dataset.bookId,
          restock_qty: input.valueAsNumber,
          write_off_qty: Number(input.dataset.quantity) - input.valueAsNumber,
        }));
        submit.disabled = true;
        try {
          await apiFetch(`/api/v1/admin/orders/${encodeURIComponent(order.id)}/return-inspection`, {
            method: "POST", body: JSON.stringify({ lines }),
          });
          document.getElementById("admin-order-modal").classList.add("hidden");
          showToast("Đã ghi nhận kiểm tra hàng hoàn");
          await Promise.allSettled([loadAdminOrders(), loadAdminShipments(), loadAdminBooks(), loadFulfillmentPayments()]);
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          submit.disabled = false;
        }
      });
      document.getElementById("admin-order-modal").classList.remove("hidden");
    });
  });

  renderPagination(document.getElementById("admin-orders-pagination"), data.page, Math.max(1, Math.ceil(data.total / data.size)), (p) => {
    pageState.orders = p;
    loadAdminOrders();
  });
}

// ------------------------------------------------------------------ vouchers (UC27)
let cachedVouchers = [];

function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function loadAdminVouchers() {
  const data = await apiFetch("/api/v1/admin/vouchers");
  cachedVouchers = data.items || [];
  const now = Date.now();
  document.getElementById("admin-vouchers-tbody").innerHTML = cachedVouchers
    .map((v) => {
      const state = !v.is_active ? "Đã tắt" : new Date(v.ends_at).getTime() < now ? "Hết hạn" : new Date(v.starts_at).getTime() > now ? "Chưa bắt đầu" : "Đang chạy";
      const value = v.discount_type === "PERCENT" ? `${v.discount_value}%${v.max_discount ? ` (tối đa ${formatVnd(v.max_discount)})` : ""}` : formatVnd(v.discount_value);
      return `<tr class="hover:bg-gray-50/70">
        <td class="p-3"><div class="font-mono font-bold">${escapeHtml(v.code)}</div><div class="text-[11px] text-gray-500">${escapeHtml(v.name)}</div></td>
        <td class="p-3 text-xs">${value}<div class="text-gray-500">Đơn từ ${formatVnd(v.min_order_amount)}</div></td>
        <td class="p-3 text-xs">${escapeHtml(formatDateTime(v.starts_at))}<br/>→ ${escapeHtml(formatDateTime(v.ends_at))}</td>
        <td class="p-3 text-xs text-center">${v.redeemed_count}${v.usage_limit_total ? ` / ${v.usage_limit_total}` : ""}
          <div class="text-gray-500">dùng ${v.used} · giữ ${v.reserved} · trả ${v.released} · ${v.usage_limit_per_user}/người</div></td>
        <td class="p-3 text-xs text-center font-bold">${state}</td>
        <td class="p-3 text-right"><button type="button" data-edit-voucher="${escapeHtml(v.id)}" class="px-2.5 py-1 rounded-lg border border-gray-300 text-xs font-bold">Sửa</button></td>
      </tr>`;
    })
    .join("") || `<tr><td colspan="6" class="p-4 text-center text-sm text-gray-500">Chưa có mã giảm giá</td></tr>`;
  document.querySelectorAll("[data-edit-voucher]").forEach((btn) =>
    btn.addEventListener("click", () => openVoucherModal(cachedVouchers.find((v) => v.id === btn.dataset.editVoucher)))
  );
}

function openVoucherModal(v = null) {
  const f = document.getElementById("voucher-form");
  f.reset();
  document.getElementById("voucher-modal-title").textContent = v ? `Sửa mã ${v.code}` : "Tạo mã giảm giá";
  f.elements.voucher_id.value = v ? v.id : "";
  f.elements.code.readOnly = !!v;
  if (v) {
    for (const k of ["code", "name", "description", "discount_type", "discount_value", "max_discount", "min_order_amount", "usage_limit_total", "usage_limit_per_user"]) {
      f.elements[k].value = v[k] ?? "";
    }
    f.elements.starts_at.value = toLocalInput(v.starts_at);
    f.elements.ends_at.value = toLocalInput(v.ends_at);
    f.elements.is_active.checked = !!v.is_active;
  } else {
    f.elements.usage_limit_per_user.value = "1";
    f.elements.min_order_amount.value = "0";
    f.elements.is_active.checked = true;
  }
  document.getElementById("voucher-modal").classList.remove("hidden");
}

async function submitVoucher(e) {
  e.preventDefault();
  const f = e.target;
  const num = (name) => (f.elements[name].value === "" ? null : Number(f.elements[name].value));
  if (!f.elements.starts_at.value || !f.elements.ends_at.value) {
    showToast("Chọn thời gian bắt đầu và kết thúc", "error");
    return;
  }
  const body = {
    code: f.elements.code.value.trim().toUpperCase(),
    name: f.elements.name.value.trim(),
    description: f.elements.description.value.trim() || null,
    discount_type: f.elements.discount_type.value,
    discount_value: num("discount_value"),
    max_discount: f.elements.discount_type.value === "PERCENT" ? num("max_discount") : null,
    min_order_amount: num("min_order_amount") ?? 0,
    starts_at: new Date(f.elements.starts_at.value).toISOString(),
    ends_at: new Date(f.elements.ends_at.value).toISOString(),
    usage_limit_total: num("usage_limit_total"),
    usage_limit_per_user: num("usage_limit_per_user") ?? 1,
    is_active: f.elements.is_active.checked,
  };
  const id = f.elements.voucher_id.value;
  try {
    await apiFetch(id ? `/api/v1/admin/vouchers/${encodeURIComponent(id)}` : "/api/v1/admin/vouchers", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(body),
    });
    showToast(id ? "Đã cập nhật mã giảm giá" : "Đã tạo mã giảm giá");
    document.getElementById("voucher-modal").classList.add("hidden");
    await loadAdminVouchers();
  } catch (err) {
    const detail = Array.isArray(err.details) ? err.details.map((x) => x.message || x.msg).join("; ") : "";
    showToast(`${err.message || "Không lưu được mã giảm giá"}${detail ? `: ${detail}` : ""}`, "error");
  }
}

async function loadAdminShipments() {
  const q = document.getElementById("admin-ship-q").value.trim();
  const statusFilter = document.getElementById("admin-ship-status").value;
  const qs = new URLSearchParams({ page: String(pageState.shipments), page_size: "10" });
  if (q) qs.set("q", q);
  if (statusFilter) qs.set("status", statusFilter);

  const data = await apiFetch(`/api/v1/admin/shipments?${qs.toString()}`);
  const tbody = document.getElementById("admin-shipments-tbody");

  tbody.innerHTML = (data.items || [])
    .map((s) => {
      const nextOpts = SHIPMENT_NEXT[s.status] || [];
      return `
        <tr class="hover:bg-gray-50/70">
          <td class="p-3 text-xs">
            <div class="font-mono font-bold text-gray-900">${escapeHtml(s.tracking_code)}</div>
            <div class="text-gray-500 mt-0.5">Đơn: <span class="font-mono">${escapeHtml(s.order_code)}</span></div>
          </td>
          <td class="p-3 text-xs">
            <div class="font-bold text-gray-800">${escapeHtml(s.recipient_name)} &bull; ${escapeHtml(s.recipient_phone)}</div>
            <div class="text-gray-500 max-w-xs truncate">${escapeHtml(s.full_address)}</div>
          </td>
          <td class="p-3 text-center text-xs">
            <div class="font-semibold">${escapeHtml(s.zone)}</div>
            <div class="text-[#C92127] font-bold">${formatVnd(s.shipping_fee)}</div>
          </td>
          <td class="p-3 text-center">${renderBadge(s.status, "shipment")}</td>
          <td class="p-3 text-right space-x-1 whitespace-nowrap">
            ${
              nextOpts.length > 0
                ? `<button type="button" data-ship-update="${escapeHtml(s.id)}" class="btn-as-update px-3 py-1 rounded-lg bg-[#C92127] hover:bg-[#A61B20] text-white text-xs font-bold">Cập nhật chặng</button>`
                : ""
            }
            <button type="button" data-ship-history="${escapeHtml(s.id)}" class="btn-as-history px-2.5 py-1 rounded-lg border border-gray-300 text-xs font-bold">Lịch sử</button>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".btn-as-update").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = data.items.find((x) => x.id === btn.dataset.shipUpdate);
      if (!s) return;
      const opts = SHIPMENT_NEXT[s.status] || [];
      document.getElementById("as-ship-id").value = s.id;
      document.getElementById("as-attempt").value = String(s.failed_attempt_count + 1);
      document.getElementById("as-ship-code").textContent = s.tracking_code;
      document.getElementById("as-status").innerHTML = opts
        .map((o) => `<option value="${o.status}">${o.status} — ${o.label}</option>`)
        .join("");
      document.getElementById("as-location").value = "";
      document.getElementById("as-failure").value = "";
      updateFailureField();
      document.getElementById("admin-ship-modal").classList.remove("hidden");
    });
  });

  tbody.querySelectorAll(".btn-as-history").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const s = data.items.find((x) => x.id === btn.dataset.shipHistory);
      if (!s) return;
      try {
        const shipment = await apiFetch(`/api/v1/shipments/by-order/${encodeURIComponent(s.order_id)}`);
        document.getElementById("ao-modal-title").textContent = `Hành trình ${s.tracking_code}`;
        document.getElementById("ao-modal-body").innerHTML = renderTrackingTimeline(shipment.tracking_events);
        document.getElementById("admin-order-modal").classList.remove("hidden");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  renderPagination(document.getElementById("admin-shipments-pagination"), data.page, data.total_pages, (p) => {
    pageState.shipments = p;
    loadAdminShipments();
  });
}

async function loadAdminPayments() {
  const queue = document.getElementById("admin-pay-status").value;
  const qs = new URLSearchParams({ page: String(pageState.payments), size: "10" });
  if (queue) qs.set("queue", queue);

  const tbody = document.getElementById("admin-payments-tbody");
  try {
    const data = await apiFetch(`/api/v1/admin/payments/attempts?${qs}`);
    tbody.innerHTML = data.items.length ? data.items.map((p) => {
      const conflict = p.review_flag === "CONFLICT" && ["FAILED", "EXPIRED"].includes(p.status);
      const canQuery = p.status === "UNCERTAIN" || conflict;
      const canResolve = canQuery && Date.now() - Date.parse(p.created_at) >= 7 * 86400000;
      return `
      <tr class="hover:bg-gray-50/70">
        <td class="p-3 text-xs">
          <div class="font-mono font-bold text-gray-900">${escapeHtml(p.txn_ref)}</div>
          <div class="text-gray-500 mt-0.5">${escapeHtml(p.order_code)}</div>
        </td>
        <td class="p-3 text-center text-xs font-bold">VNPay</td>
        <td class="p-3 text-right font-extrabold">${formatVnd(p.amount)}</td>
        <td class="p-3 text-xs">${escapeHtml(p.review_flag || "—")}</td>
        <td class="p-3 text-center">${renderBadge(p.status, "payment")}</td>
        <td class="p-3 text-right">
          ${canQuery
            ? `<button type="button" data-reconcile="${escapeHtml(p.attempt_id)}" class="px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-bold">Đối soát</button>`
            : ""}
          ${canResolve ? `<button type="button" data-resolve="${escapeHtml(p.attempt_id)}" class="store-text-link">Chốt thủ công</button>` : ""}
          ${p.review_flag ? `<button type="button" data-acknowledge="${escapeHtml(p.attempt_id)}" class="store-text-link">Đã xem xét</button>` : ""}
        </td>
      </tr>
    `; }).join("") : '<tr><td colspan="6" class="p-4 text-center text-gray-500">Không có giao dịch trong hàng đợi.</td></tr>';
    tbody.querySelectorAll("[data-resolve]").forEach((btn) => {
      btn.addEventListener("click", () => openPaymentResolution(data.items.find((row) => row.attempt_id === btn.dataset.resolve)));
    });
    tbody.querySelectorAll("[data-acknowledge]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const note = window.prompt("Ghi chú xem xét giao dịch (ít nhất 3 ký tự)");
        if (note === null) return;
        if (note.trim().length < 3) { showToast("Vui lòng nhập ghi chú.", "error"); return; }
        btn.disabled = true;
        try {
          await apiFetch(`/api/v1/admin/payments/attempts/${btn.dataset.acknowledge}/acknowledge`, {
            method: "POST", body: JSON.stringify({ note: note.trim() }),
          });
          await loadAdminPayments();
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          btn.disabled = false;
        }
      });
    });
    tbody.querySelectorAll("[data-reconcile]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const result = await apiFetch(`/api/v1/admin/payments/attempts/${encodeURIComponent(btn.dataset.reconcile)}/reconcile`, { method: "POST" });
          showToast(result.querydr === "SKIPPED_RATE_LIMIT" ? "Chưa đến lượt truy vấn tiếp theo." : "Đã cập nhật kết quả đối soát.");
          await loadAdminPayments();
        } catch (err) {
          showToast(err.message || "Không thể đối soát giao dịch", "error");
        } finally {
          btn.disabled = false;
        }
      });
    });
    renderPagination(document.getElementById("admin-payments-pagination"), data.page, Math.ceil(data.total / data.size), (page) => {
      pageState.payments = page;
      loadAdminPayments();
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="6" class="p-4 text-rose-700">${escapeHtml(err.message || "Không tải được hàng đợi đối soát")}</td></tr>`;
  }
}

function openPaymentResolution(attempt) {
  const dialog = document.getElementById("payment-resolution");
  const form = document.getElementById("payment-resolution-form");
  const feedback = document.getElementById("payment-resolution-feedback");
  function showRequiredEvidence() {
    const paid = form.elements.result.value === "PAID";
    document.getElementById("payment-paid-fields").classList.toggle("hidden", !paid);
    for (const name of ["transaction_no", "amount", "paid_at"]) form.elements[name].required = paid;
  }
  form.reset();
  form.elements.amount.value = String(attempt.amount);
  if (attempt.status !== "UNCERTAIN") form.elements.result.value = "PAID";
  form.elements.result.options[0].disabled = attempt.status !== "UNCERTAIN";
  feedback.textContent = "";
  form.elements.result.onchange = showRequiredEvidence;
  showRequiredEvidence();
  form.onsubmit = async (event) => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const data = new FormData(form);
      const result = data.get("result");
      const evidence = { reference: data.get("reference").trim(), note: data.get("note").trim() };
      if (result === "PAID") {
        evidence.txn_ref = attempt.txn_ref;
        evidence.amount = Number(data.get("amount"));
        evidence.transaction_no = data.get("transaction_no");
        evidence.paid_at = data.get("paid_at") + "+07:00";
      }
      await apiFetch(`/api/v1/admin/payments/attempts/${attempt.attempt_id}/resolve`, {
        method: "POST", body: JSON.stringify({ result, evidence }),
      });
      dialog.close();
      showToast("Đã ghi nhận kết quả đối soát.");
      await loadAdminPayments();
    } catch (err) {
      feedback.textContent = err.message;
    } finally {
      submit.disabled = false;
    }
  };
  document.getElementById("payment-resolution-close").onclick = () => dialog.close();
  dialog.showModal();
}

function updateFailureField() {
  const failed = document.getElementById("as-status").value === "DELIVERY_FAILED";
  document.getElementById("as-failure-field").classList.toggle("hidden", !failed);
  document.getElementById("as-failure").required = failed;
}

async function loadFulfillmentPayments() {
  const codList = document.getElementById("admin-cod-items");
  const refundList = document.getElementById("admin-refund-items");
  const results = await Promise.allSettled([
    apiFetch("/api/v1/admin/cod-records?status=COLLECTED&size=100"),
    apiFetch("/api/v1/admin/refunds?status=REQUESTED&size=100"),
  ]);
  if (results[0].status === "fulfilled") {
    codList.innerHTML = results[0].value.items.map((r) => `
      <label class="flex items-center gap-2"><input type="checkbox" name="cod_ids" value="${escapeHtml(r.id)}" />
        <span>${escapeHtml(r.order_code)} · ${formatVnd(r.amount)}</span>
      </label>`).join("") || "Không có COD chờ đối soát.";
  } else {
    codList.textContent = "Chưa tải được danh sách COD.";
  }
  if (results[1].status === "fulfilled") {
    refundList.innerHTML = results[1].value.items.map((r) => `
      <form data-refund-id="${escapeHtml(r.id)}" class="border-t pt-2 space-y-2">
        <div class="font-bold">${escapeHtml(r.order_code)} · ${formatVnd(r.amount)}</div>
        <div class="text-xs text-gray-600">${escapeHtml(r.reason)} · ${escapeHtml(r.attempt_role)}</div>
        <label class="block text-xs">Mã tham chiếu
          <input name="reference_no" maxlength="50" required class="block w-full px-2 py-1 border rounded" />
        </label>
        <label class="block text-xs">Ghi chú
          <input name="note" maxlength="500" class="block w-full px-2 py-1 border rounded" />
        </label>
        <button type="submit" class="px-3 py-2 rounded-lg bg-gray-800 text-white text-xs font-bold">Xác nhận hoàn tiền mô phỏng</button>
      </form>`).join("") || "Không có yêu cầu chờ hoàn tiền.";
  } else {
    refundList.textContent = "Chưa tải được danh sách yêu cầu hoàn tiền.";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;
  if (!isAdmin()) {
    document.getElementById("admin-forbidden").classList.remove("hidden");
    return;
  }

  document.getElementById("admin-panel").classList.remove("hidden");
  const loadReviews = bindAdminReviews();
  const work = bindAdminWork({ navigate, reloadMeta: loadMetaLists });
  const loadDashboard = bindAdminDashboard();

  async function openTab(tab) {
    switchAdminTab(tab);
    const loaders = {
      work: work.loadQueues, dashboard: loadDashboard, books: loadAdminBooks, orders: loadAdminOrders, shipments: loadAdminShipments,
      vouchers: loadAdminVouchers, payments: () => Promise.all([loadAdminPayments(), loadFulfillmentPayments()]),
      reviews: loadReviews, catalog: work.loadCollections, mail: work.loadMail,
    };
    try {
      await loaders[tab]();
    } catch (err) {
      showToast(err.message || "Chưa tải được dữ liệu quản trị.", "error");
    }
  }

  async function navigate(queue) {
    if (queue === "pack" || queue === "return") {
      document.getElementById("admin-order-q").value = "";
      document.getElementById("admin-order-status").value = queue === "pack" ? "to_pack" : "returning";
      pageState.orders = 1;
      return openTab("orders");
    }
    if (queue.startsWith("ship:")) {
      document.getElementById("admin-ship-q").value = "";
      document.getElementById("admin-ship-status").value = queue.split(":")[1];
      pageState.shipments = 1;
      return openTab("shipments");
    }
    if (queue === "mail") {
      document.getElementById("admin-mail-status").value = "FAILED";
      return openTab("mail");
    }
    if (queue === "uncertain") {
      document.getElementById("admin-pay-status").value = "UNCERTAIN";
      pageState.payments = 1;
    }
    await openTab("payments");
    if (queue === "refund" || queue === "cod") {
      document.getElementById(queue === "refund" ? "admin-refund-items" : "admin-cod-form").scrollIntoView({ block: "nearest" });
    }
  }

  document.querySelectorAll(".admin-tab").forEach((btn) => {
    btn.addEventListener("click", () => openTab(btn.dataset.adminTab));
  });

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.closeModal)?.classList.add("hidden");
    });
  });

  document.getElementById("btn-search-admin-books").addEventListener("click", () => {
    pageState.books = 1;
    loadAdminBooks();
  });
  document.getElementById("btn-search-admin-orders").addEventListener("click", () => {
    pageState.orders = 1;
    loadAdminOrders();
  });
  document.getElementById("btn-search-admin-shipments").addEventListener("click", () => {
    pageState.shipments = 1;
    loadAdminShipments();
  });
  document.getElementById("btn-search-admin-payments").addEventListener("click", () => {
    pageState.payments = 1;
    loadAdminPayments();
  });

  document.getElementById("btn-open-add-book").addEventListener("click", () => openBookModal(null));
  document.getElementById("btn-open-add-voucher").addEventListener("click", () => openVoucherModal(null));
  document.getElementById("voucher-form").addEventListener("submit", submitVoucher);

  const openMeta = (kind, title, extraLabel, extraValue) => {
    document.getElementById("meta-kind").value = kind;
    document.getElementById("meta-modal-title").textContent = title;
    document.getElementById("meta-extra-label").textContent = extraLabel;
    document.getElementById("meta-name").value = "";
    document.getElementById("meta-extra").value = extraValue;
    document.getElementById("meta-modal").classList.remove("hidden");
  };
  document.getElementById("btn-open-cat-modal").addEventListener("click", () => openMeta("categories", "Thêm thể loại sách mới", "Mô tả ngắn", ""));
  document.getElementById("btn-open-pub-modal").addEventListener("click", () => openMeta("publishers", "Thêm Nhà xuất bản mới", "Quốc gia", "Việt Nam"));
  document.getElementById("btn-open-author-modal").addEventListener("click", () =>
    openMeta("authors", "Thêm tác giả / người dịch", "Ghi chú phân biệt (khi trùng tên, tùy chọn)", "")
  );
  document.getElementById("btn-low-stock").addEventListener("click", async () => {
    const items = await loadLowStock();
    document.getElementById("ledger-title").textContent = "Sách sắp hết / hết hàng (đang bán)";
    document.getElementById("ledger-body").innerHTML = items.length
      ? `<table class="w-full text-left"><thead><tr class="border-b bg-gray-50 uppercase text-gray-500"><th class="p-2">Sách</th><th class="p-2">ISBN</th><th class="p-2 text-right">Có thể bán</th><th class="p-2 text-right">Ngưỡng</th></tr></thead><tbody class="divide-y">${items
          .map((b) => `<tr><td class="p-2">${escapeHtml(b.title)} ${b.out_of_stock ? '<span class="ml-1 px-2 rounded-full bg-rose-100 text-rose-700 font-bold">Hết hàng</span>' : ""}</td><td class="p-2 font-mono">${escapeHtml(b.isbn13)}</td><td class="p-2 text-right">${b.available}</td><td class="p-2 text-right">${b.low_stock_threshold}</td></tr>`)
          .join("")}</tbody></table>`
      : `<div class="text-gray-500">Không có sách nào dưới ngưỡng.</div>`;
    document.getElementById("ledger-modal").classList.remove("hidden");
  });

  document.getElementById("meta-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const kind = document.getElementById("meta-kind").value;
    const name = document.getElementById("meta-name").value.trim();
    const extra = document.getElementById("meta-extra").value.trim();
    const body =
      kind === "categories"
        ? { name, description: extra || null }
        : kind === "publishers"
          ? { name, country: extra || "Việt Nam" }
          : { display_name: name, disambiguation: extra || null };
    try {
      await apiFetch(`/api/v1/admin/${kind}`, { method: "POST", body: JSON.stringify(body) });
      showToast("Đã thêm vào danh mục");
      document.getElementById("meta-modal").classList.add("hidden");
      await loadMetaLists();
    } catch (err) {
      showToast(err.message || "Không thể tạo danh mục", "error");
    }
  });

  document.getElementById("bf-author-add").addEventListener("click", () => {
    const id = document.getElementById("bf-author-pick").value;
    if (id && !picked.authors.includes(id) && picked.authors.length < 10) picked.authors.push(id);
    renderPicked("authors");
  });
  document.getElementById("bf-translator-add").addEventListener("click", () => {
    const id = document.getElementById("bf-translator-pick").value;
    if (id && !picked.translators.includes(id) && picked.translators.length < 5) picked.translators.push(id);
    renderPicked("translators");
  });

  document.getElementById("book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("bf-id").value;
    if (picked.authors.length === 0) {
      showToast("Cần ít nhất một tác giả", "error");
      return;
    }
    const payload = {
      isbn: document.getElementById("bf-isbn").value.trim(),
      title: document.getElementById("bf-title").value.trim(),
      author_ids: picked.authors,
      translator_ids: picked.translators,
      category_id: document.getElementById("bf-category").value,
      publisher_id: document.getElementById("bf-publisher").value,
      publish_year: Number(document.getElementById("bf-year").value),
      pages: Number(document.getElementById("bf-pages").value),
      weight_grams: Number(document.getElementById("bf-weight").value),
      original_price: Number(document.getElementById("bf-orig-price").value),
      sale_price: Number(document.getElementById("bf-sale-price").value),
      low_stock_threshold: Number(document.getElementById("bf-threshold").value),
      cover_url: document.getElementById("bf-cover").value.trim(),
      description: document.getElementById("bf-desc").value.trim() || null,
      is_featured: document.getElementById("bf-featured").checked,
    };
    try {
      if (id) {
        await apiFetch(`/api/v1/admin/books/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Đã cập nhật thông tin sách");
      } else {
        await apiFetch("/api/v1/admin/books", { method: "POST", body: JSON.stringify(payload) });
        showToast("Đã thêm đầu sách mới (tồn 0 — nhập kho qua nút Kho)");
      }
      document.getElementById("book-modal").classList.add("hidden");
      loadAdminBooks();
    } catch (err) {
      showToast(err.message || "Không thể lưu sách", "error");
    }
  });

  document.querySelectorAll('input[name="inv_mode"]').forEach((r) => r.addEventListener("change", syncInvMode));
  document.getElementById("inv-show-ledger").addEventListener("click", () => {
    const id = document.getElementById("inv-book-id").value;
    showLedger(id, document.getElementById("inv-book-title").textContent).catch((err) => showToast(err.message, "error"));
  });

  document.getElementById("inv-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const bookId = document.getElementById("inv-book-id").value;
    const mode = document.querySelector('input[name="inv_mode"]:checked').value;
    const value = Number(document.getElementById("inv-value").value);
    const note = document.getElementById("inv-note").value.trim();
    let url;
    let payload;
    if (mode === "receipt") {
      url = "/api/v1/admin/inventory/receipts";
      payload = { book_id: bookId, quantity: value, document_no: document.getElementById("inv-doc").value.trim(), note: note || null };
    } else if (mode === "adjust") {
      url = "/api/v1/admin/inventory/adjustments";
      payload = { book_id: bookId, change: value, reason_code: document.getElementById("inv-reason").value, note };
    } else {
      url = "/api/v1/admin/inventory/stocktakes";
      payload = { book_id: bookId, counted_on_hand: value, note };
    }
    try {
      const res = await apiFetch(url, { method: "POST", body: JSON.stringify(payload) });
      document.getElementById("inv-modal").classList.add("hidden");
      showToast(mode === "stocktake" ? `Kiểm kê: chênh lệch ${res.difference}` : "Đã ghi sổ kho");
      loadAdminBooks();
    } catch (err) {
      showToast(err.message || "Không thể ghi sổ kho", "error");
    }
  });

  document.querySelectorAll("[data-refresh-fulfillment]").forEach((btn) => {
    btn.addEventListener("click", loadFulfillmentPayments);
  });
  document.getElementById("admin-cod-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    const cod_ids = data.getAll("cod_ids");
    if (!cod_ids.length) {
      showToast("Chọn ít nhất một bản ghi đã thu COD", "error");
      return;
    }
    const submit = form.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      const result = await apiFetch("/api/v1/admin/cod-records/settle", {
        method: "POST", body: JSON.stringify({ cod_ids, settlement_ref: data.get("settlement_ref") }),
      });
      showToast(`Đã đối soát ${result.settled.length} bản ghi · Bỏ qua ${result.skipped.length}`);
      form.reset();
      await loadFulfillmentPayments();
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      submit.disabled = false;
    }
  });
  document.getElementById("admin-refund-items").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const data = new FormData(form);
    const submit = form.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      await apiFetch(`/api/v1/admin/refunds/${encodeURIComponent(form.dataset.refundId)}/complete`, {
        method: "POST", body: JSON.stringify({ reference_no: data.get("reference_no"), note: data.get("note") }),
      });
      showToast("Đã ghi nhận hoàn tiền mô phỏng");
      await Promise.allSettled([loadFulfillmentPayments(), loadAdminOrders()]);
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      submit.disabled = false;
    }
  });

  document.getElementById("as-status").addEventListener("change", updateFailureField);
  document.getElementById("admin-ship-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const shipId = document.getElementById("as-ship-id").value;
    const status = document.getElementById("as-status").value;
    const endpoint = `/api/v1/admin/shipments/${encodeURIComponent(shipId)}`;
    const submit = e.currentTarget.querySelector("button[type=submit]");
    submit.disabled = true;
    try {
      if (status === "PICKED_UP") {
        await apiFetch(`${endpoint}/handover`, { method: "POST" });
      } else {
        const body = { status, location: document.getElementById("as-location").value.trim() || null };
        if (["OUT_FOR_DELIVERY", "DELIVERY_FAILED"].includes(status)) {
          body.delivery_attempt_no = Number(document.getElementById("as-attempt").value);
        }
        if (status === "DELIVERY_FAILED") body.failure_reason = document.getElementById("as-failure").value;
        await apiFetch(`${endpoint}/events`, { method: "POST", body: JSON.stringify(body) });
      }
      document.getElementById("admin-ship-modal").classList.add("hidden");
      showToast("Đã cập nhật chặng vận đơn & đồng bộ sang Order Service");
      await Promise.allSettled([loadAdminShipments(), loadAdminOrders(), loadAdminPayments(), loadAdminBooks()]);
    } catch (err) {
      showToast(err.message || "Không thể cập nhật vận đơn", "error");
    } finally {
      submit.disabled = false;
    }
  });

  await Promise.allSettled([loadMetaLists(), openTab("work")]);
});
