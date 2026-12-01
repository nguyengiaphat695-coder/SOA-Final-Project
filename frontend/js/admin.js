import { apiFetch, isAdmin, requireAuth, sessionReady } from "./api.js";
import {
  bindFallbackImages,
  escapeHtml,
  FALLBACK_COVER,
  formatDateTime,
  formatVnd,
  initLayout,
  renderBadge,
  renderPagination,
  renderTrackingTimeline,
  showToast,
} from "./ui.js";

const SHIPMENT_NEXT = {
  READY_TO_SHIP: [{ status: "PICKED_UP", label: "Đã lấy hàng" }],
  PICKED_UP: [{ status: "IN_TRANSIT", label: "Đang trung chuyển" }],
  IN_TRANSIT: [{ status: "OUT_FOR_DELIVERY", label: "Đang giao hàng" }],
  OUT_FOR_DELIVERY: [
    { status: "DELIVERED", label: "Giao thành công" },
    { status: "RETURNED", label: "Hoàn hàng" },
  ],
};

let categories = [];
let publishers = [];
let cachedBooks = [];
const pageState = { books: 1, orders: 1, shipments: 1, payments: 1 };

function switchAdminTab(tabName) {
  document.querySelectorAll(".admin-tab").forEach((btn) => {
    const active = btn.dataset.adminTab === tabName;
    btn.className = active
      ? "admin-tab px-4 py-2.5 rounded-xl text-sm font-bold bg-[#C92127] text-white"
      : "admin-tab px-4 py-2.5 rounded-xl text-sm font-bold text-gray-600 hover:bg-gray-100";
  });
  document.querySelectorAll(".admin-section").forEach((sec) => {
    if (sec.id === `tab-${tabName}`) sec.classList.remove("hidden");
    else sec.classList.add("hidden");
  });
}

async function loadMetaLists() {
  const [cats, pubs] = await Promise.all([
    apiFetch("/api/v1/categories"),
    apiFetch("/api/v1/publishers"),
  ]);
  categories = cats;
  publishers = pubs;

  document.getElementById("bf-category").innerHTML = categories
    .map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`)
    .join("");
  document.getElementById("bf-publisher").innerHTML = publishers
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
    .join("");
}

async function loadAdminBooks() {
  const q = document.getElementById("admin-book-q").value.trim();
  const includeInactive = document.getElementById("admin-book-inactive").checked;
  const qs = new URLSearchParams({
    page: String(pageState.books),
    page_size: "10",
    include_inactive: String(includeInactive),
  });
  if (q) qs.set("q", q);

  const data = await apiFetch(`/api/v1/books?${qs.toString()}`);
  document.getElementById("kpi-books").textContent = String(data.total);
  cachedBooks = data.items || [];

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
        <td class="p-3 text-center">
          <span class="px-2.5 py-1 rounded-full text-xs font-extrabold ${
            b.stock_quantity > 5 ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"
          }">${b.stock_quantity}</span>
        </td>
        <td class="p-3 text-center">
          <span class="px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
            b.is_active ? "bg-emerald-100 text-emerald-800" : "bg-gray-200 text-gray-600"
          }">${b.is_active ? "Đang bán" : "Ngừng bán"}</span>
        </td>
        <td class="p-3 text-right space-x-1 whitespace-nowrap">
          <button type="button" data-inv-book="${escapeHtml(b.id)}" class="btn-inv-book px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-bold text-slate-800">Kho</button>
          <button type="button" data-edit-book="${escapeHtml(b.id)}" class="btn-edit-book px-2.5 py-1 rounded-lg border border-gray-300 hover:bg-gray-50 text-xs font-bold">Sửa</button>
          ${
            b.is_active
              ? `<button type="button" data-del-book="${escapeHtml(b.id)}" class="btn-del-book px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-bold">Ẩn</button>`
              : ""
          }
        </td>
      </tr>
    `
    )
    .join("");

  bindFallbackImages(tbody);

  tbody.querySelectorAll(".btn-edit-book").forEach((btn) => {
    btn.addEventListener("click", () => {
      const book = cachedBooks.find((x) => x.id === btn.dataset.editBook);
      if (book) openBookModal(book);
    });
  });

  tbody.querySelectorAll(".btn-inv-book").forEach((btn) => {
    btn.addEventListener("click", () => {
      const book = cachedBooks.find((x) => x.id === btn.dataset.invBook);
      if (!book) return;
      document.getElementById("inv-book-id").value = book.id;
      document.getElementById("inv-book-title").textContent = book.title;
      document.getElementById("inv-current").textContent = `${book.stock_quantity} quyển`;
      document.getElementById("inv-value").value = "10";
      document.getElementById("inv-modal").classList.remove("hidden");
    });
  });

  tbody.querySelectorAll(".btn-del-book").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/v1/books/${encodeURIComponent(btn.dataset.delBook)}`, {
          method: "DELETE",
        });
        showToast("Đã ngừng bán (soft delete) đầu sách");
        loadAdminBooks();
      } catch (err) {
        showToast(err.message || "Không thể ẩn sách", "error");
      }
    });
  });

  renderPagination(document.getElementById("admin-books-pagination"), data.page, data.total_pages, (p) => {
    pageState.books = p;
    loadAdminBooks();
  });
}

function openBookModal(book = null) {
  const isEdit = Boolean(book);
  document.getElementById("book-modal-title").textContent = isEdit ? "Cập nhật thông tin sách" : "Thêm đầu sách mới";
  document.getElementById("bf-id").value = book ? book.id : "";
  document.getElementById("bf-isbn").value = book ? book.isbn : "";
  document.getElementById("bf-title").value = book ? book.title : "";
  document.getElementById("bf-author").value = book ? book.author : "";
  document.getElementById("bf-cover").value = book ? book.cover_url : "/assets/covers/de-men-phieu-luu-ky.svg";
  if (book) {
    document.getElementById("bf-category").value = book.category_id;
    document.getElementById("bf-publisher").value = book.publisher_id;
  }
  document.getElementById("bf-year").value = book ? String(book.publish_year) : "2025";
  document.getElementById("bf-pages").value = book ? String(book.pages) : "250";
  document.getElementById("bf-weight").value = book ? String(book.weight_grams) : "320";
  document.getElementById("bf-orig-price").value = book ? String(book.original_price) : "120000";
  document.getElementById("bf-sale-price").value = book ? String(book.sale_price) : "96000";
  document.getElementById("bf-stock").value = book ? String(book.stock_quantity) : "25";
  document.getElementById("bf-featured").checked = book ? Boolean(book.is_featured) : false;
  document.getElementById("bf-active").checked = book ? Boolean(book.is_active) : true;
  document.getElementById("bf-desc").value = book ? book.description || "" : "";

  if (isEdit) {
    document.getElementById("bf-stock-wrap").classList.add("hidden");
    document.getElementById("bf-active-wrap").classList.remove("hidden");
  } else {
    document.getElementById("bf-stock-wrap").classList.remove("hidden");
    document.getElementById("bf-active-wrap").classList.add("hidden");
  }

  document.getElementById("book-modal").classList.remove("hidden");
}

async function loadAdminOrders() {
  const q = document.getElementById("admin-order-q").value.trim();
  const statusFilter = document.getElementById("admin-order-status").value;
  const qs = new URLSearchParams({ page: String(pageState.orders), page_size: "10" });
  if (q) qs.set("q", q);
  if (statusFilter) qs.set("status", statusFilter);

  const data = await apiFetch(`/api/v1/orders/admin/all?${qs.toString()}`);
  document.getElementById("kpi-orders").textContent = String(data.total);
  const tbody = document.getElementById("admin-orders-tbody");

  tbody.innerHTML = (data.items || [])
    .map((o) => {
      const actions = [];
      if (o.status === "PENDING_PAYMENT" && o.payment_status === "PAID") {
        actions.push(`<button type="button" data-order-act="CONFIRMED" data-order-id="${escapeHtml(o.id)}" class="btn-ao-status px-2.5 py-1 rounded-lg bg-blue-600 text-white text-xs font-bold">Xác nhận</button>`);
      }
      if (o.status === "CONFIRMED") {
        actions.push(`<button type="button" data-order-act="PROCESSING" data-order-id="${escapeHtml(o.id)}" class="btn-ao-status px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-xs font-bold">Đóng gói</button>`);
      }
      if (
        (o.status === "PENDING_PAYMENT" || o.status === "CONFIRMED") &&
        !(o.payment_method === "VNPAY" && o.payment_status === "PAID")
      ) {
        actions.push(`<button type="button" data-order-act="CANCELLED" data-order-id="${escapeHtml(o.id)}" class="btn-ao-status px-2.5 py-1 rounded-lg border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-bold">Hủy</button>`);
      }
      actions.push(`<button type="button" data-order-view="${escapeHtml(o.id)}" class="btn-ao-view px-2.5 py-1 rounded-lg border border-gray-300 text-xs font-bold">Xem</button>`);

      const addr = o.shipping_address || {};
      return `
        <tr class="hover:bg-gray-50/70">
          <td class="p-3">
            <div class="font-mono font-bold text-gray-900">${escapeHtml(o.order_code)}</div>
            <div class="text-[11px] text-gray-500">${formatDateTime(o.created_at)}</div>
          </td>
          <td class="p-3 text-xs">
            <div class="font-bold text-gray-800">${escapeHtml(addr.recipient_name)}</div>
            <div class="text-gray-500">${escapeHtml(addr.recipient_phone)} &bull; ${escapeHtml(addr.province)}</div>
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

  tbody.querySelectorAll(".btn-ao-status").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = btn.dataset.orderAct;
      const body = { status: target };
      if (target === "CANCELLED") {
        body.reason = "Quản trị viên hủy đơn hàng";
      }
      try {
        await apiFetch(`/api/v1/orders/admin/${encodeURIComponent(btn.dataset.orderId)}/status`, {
          method: "PATCH",
          body: JSON.stringify(body),
        });
        showToast(`Đã cập nhật trạng thái đơn sang ${target}`);
        await Promise.all([loadAdminOrders(), loadAdminShipments(), loadAdminPayments(), loadAdminBooks()]);
      } catch (err) {
        showToast(err.message || "Không thể chuyển trạng thái đơn", "error");
      }
    });
  });

  tbody.querySelectorAll(".btn-ao-view").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const order = data.items.find((x) => x.id === btn.dataset.orderView);
      if (!order) return;
      document.getElementById("ao-modal-title").textContent = `Đơn hàng ${order.order_code}`;
      document.getElementById("ao-modal-body").innerHTML = `
        <div class="flex flex-wrap gap-2">${renderBadge(order.status, "order")} ${renderBadge(order.payment_status, "payment")}</div>
        <div class="bg-gray-50 p-3 rounded-xl border border-gray-200 text-xs">
          <strong>Giao tới:</strong> ${escapeHtml(order.shipping_address.recipient_name)} (${escapeHtml(order.shipping_address.recipient_phone)}) — ${escapeHtml(order.shipping_address.street_address)}, ${escapeHtml(order.shipping_address.ward)}, ${escapeHtml(order.shipping_address.district)}, ${escapeHtml(order.shipping_address.province)}
        </div>
        <div class="divide-y divide-gray-100 border border-gray-200 rounded-xl">
          ${order.items
            .map(
              (i) => `<div class="p-3 flex justify-between text-xs"><span><strong>${escapeHtml(i.book_title_snapshot)}</strong> &times; ${i.quantity}</span><span class="font-bold">${formatVnd(i.line_total)}</span></div>`
            )
            .join("")}
        </div>
      `;
      document.getElementById("admin-order-modal").classList.remove("hidden");
    });
  });

  renderPagination(document.getElementById("admin-orders-pagination"), data.page, data.total_pages, (p) => {
    pageState.orders = p;
    loadAdminOrders();
  });
}

async function loadAdminShipments() {
  const q = document.getElementById("admin-ship-q").value.trim();
  const statusFilter = document.getElementById("admin-ship-status").value;
  const qs = new URLSearchParams({ page: String(pageState.shipments), page_size: "10" });
  if (q) qs.set("q", q);
  if (statusFilter) qs.set("status", statusFilter);

  const data = await apiFetch(`/api/v1/shipments/admin/all?${qs.toString()}`);
  document.getElementById("kpi-shipments").textContent = String(data.total);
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
      document.getElementById("as-ship-code").textContent = s.tracking_code;
      document.getElementById("as-status").innerHTML = opts
        .map((o) => `<option value="${o.status}">${o.status} — ${o.label}</option>`)
        .join("");
      document.getElementById("as-location").value = `Kho trung chuyển ${s.province}`;
      document.getElementById("as-desc").value = `Cập nhật trạng thái vận đơn ${s.tracking_code}`;
      document.getElementById("admin-ship-modal").classList.remove("hidden");
    });
  });

  tbody.querySelectorAll(".btn-as-history").forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = data.items.find((x) => x.id === btn.dataset.shipHistory);
      if (!s) return;
      document.getElementById("ao-modal-title").textContent = `Hành trình ${s.tracking_code}`;
      document.getElementById("ao-modal-body").innerHTML = renderTrackingTimeline(s.tracking_events);
      document.getElementById("admin-order-modal").classList.remove("hidden");
    });
  });

  renderPagination(document.getElementById("admin-shipments-pagination"), data.page, data.total_pages, (p) => {
    pageState.shipments = p;
    loadAdminShipments();
  });
}

async function loadAdminPayments() {
  const q = document.getElementById("admin-pay-q").value.trim();
  const method = document.getElementById("admin-pay-method").value;
  const statusFilter = document.getElementById("admin-pay-status").value;
  const qs = new URLSearchParams({ page: String(pageState.payments), page_size: "10" });
  if (q) qs.set("q", q);
  if (method) qs.set("method", method);
  if (statusFilter) qs.set("status", statusFilter);

  const data = await apiFetch(`/api/v1/payments/admin/all?${qs.toString()}`);
  document.getElementById("kpi-payments").textContent = String(data.total);
  const tbody = document.getElementById("admin-payments-tbody");

  tbody.innerHTML = (data.items || [])
    .map(
      (p) => `
      <tr class="hover:bg-gray-50/70">
        <td class="p-3 text-xs">
          <div class="font-mono font-bold text-gray-900">${escapeHtml(p.txn_ref)}</div>
          <div class="text-gray-500 mt-0.5">Đơn: <span class="font-mono">${escapeHtml(p.order_code)}</span></div>
        </td>
        <td class="p-3 text-center text-xs font-bold">${escapeHtml(p.method)}</td>
        <td class="p-3 text-right font-extrabold text-[#C92127]">${formatVnd(p.amount)}</td>
        <td class="p-3 text-xs text-gray-600">
          ${p.vnp_transaction_no ? `<div>GD VNPay: <span class="font-mono">${escapeHtml(p.vnp_transaction_no)}</span></div>` : "<div>—</div>"}
          ${p.vnp_response_code ? `<div>Mã NH: ${escapeHtml(p.vnp_bank_code || "")} (RC: ${escapeHtml(p.vnp_response_code)})</div>` : ""}
        </td>
        <td class="p-3 text-center">${renderBadge(p.status, "payment")}</td>
        <td class="p-3 text-right">
          ${
            p.method === "COD" && p.status === "COD_PENDING"
              ? `<button type="button" data-confirm-cod="${escapeHtml(p.id)}" class="btn-confirm-cod px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold">Xác nhận thu COD</button>`
              : `<span class="text-xs text-gray-400">${p.paid_at ? formatDateTime(p.paid_at) : "—"}</span>`
          }
        </td>
      </tr>
    `
    )
    .join("");

  tbody.querySelectorAll(".btn-confirm-cod").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/v1/payments/admin/${encodeURIComponent(btn.dataset.confirmCod)}/confirm-cod`, {
          method: "POST",
        });
        showToast("Đã xác nhận thu hộ COD & đồng bộ sang Order Service");
        await Promise.all([loadAdminPayments(), loadAdminOrders()]);
      } catch (err) {
        showToast(err.message || "Không thể xác nhận thu COD", "error");
      }
    });
  });

  renderPagination(document.getElementById("admin-payments-pagination"), data.page, data.total_pages, (p) => {
    pageState.payments = p;
    loadAdminPayments();
  });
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

  document.querySelectorAll(".admin-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchAdminTab(btn.dataset.adminTab));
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

  document.getElementById("btn-open-cat-modal").addEventListener("click", () => {
    document.getElementById("meta-kind").value = "category";
    document.getElementById("meta-modal-title").textContent = "Thêm thể loại sách mới";
    document.getElementById("meta-extra-label").textContent = "Mô tả ngắn";
    document.getElementById("meta-name").value = "";
    document.getElementById("meta-extra").value = "";
    document.getElementById("meta-modal").classList.remove("hidden");
  });

  document.getElementById("btn-open-pub-modal").addEventListener("click", () => {
    document.getElementById("meta-kind").value = "publisher";
    document.getElementById("meta-modal-title").textContent = "Thêm Nhà xuất bản mới";
    document.getElementById("meta-extra-label").textContent = "Quốc gia";
    document.getElementById("meta-name").value = "";
    document.getElementById("meta-extra").value = "Việt Nam";
    document.getElementById("meta-modal").classList.remove("hidden");
  });

  document.getElementById("meta-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const kind = document.getElementById("meta-kind").value;
    const name = document.getElementById("meta-name").value.trim();
    const extra = document.getElementById("meta-extra").value.trim();
    try {
      if (kind === "category") {
        await apiFetch("/api/v1/categories", {
          method: "POST",
          body: JSON.stringify({ name, description: extra || null }),
        });
        showToast("Đã thêm thể loại mới");
      } else {
        await apiFetch("/api/v1/publishers", {
          method: "POST",
          body: JSON.stringify({ name, country: extra || "Việt Nam" }),
        });
        showToast("Đã thêm Nhà xuất bản mới");
      }
      document.getElementById("meta-modal").classList.add("hidden");
      await loadMetaLists();
    } catch (err) {
      showToast(err.message || "Không thể tạo danh mục", "error");
    }
  });

  document.getElementById("book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("bf-id").value;
    const basePayload = {
      isbn: document.getElementById("bf-isbn").value.trim(),
      title: document.getElementById("bf-title").value.trim(),
      author: document.getElementById("bf-author").value.trim(),
      category_id: document.getElementById("bf-category").value,
      publisher_id: document.getElementById("bf-publisher").value,
      publish_year: Number(document.getElementById("bf-year").value),
      pages: Number(document.getElementById("bf-pages").value),
      weight_grams: Number(document.getElementById("bf-weight").value),
      original_price: Number(document.getElementById("bf-orig-price").value),
      sale_price: Number(document.getElementById("bf-sale-price").value),
      cover_url: document.getElementById("bf-cover").value.trim(),
      description: document.getElementById("bf-desc").value.trim() || null,
      is_featured: document.getElementById("bf-featured").checked,
    };

    try {
      if (id) {
        await apiFetch(`/api/v1/books/${encodeURIComponent(id)}`, {
          method: "PUT",
          body: JSON.stringify({
            ...basePayload,
            is_active: document.getElementById("bf-active").checked,
          }),
        });
        showToast("Đã cập nhật thông tin sách");
      } else {
        await apiFetch("/api/v1/books", {
          method: "POST",
          body: JSON.stringify({
            ...basePayload,
            stock_quantity: Number(document.getElementById("bf-stock").value),
          }),
        });
        showToast("Đã thêm đầu sách mới");
      }
      document.getElementById("book-modal").classList.add("hidden");
      loadAdminBooks();
    } catch (err) {
      showToast(err.message || "Không thể lưu sách", "error");
    }
  });

  document.getElementById("inv-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const bookId = document.getElementById("inv-book-id").value;
    const mode = document.querySelector('input[name="inv_mode"]:checked').value;
    const value = Number(document.getElementById("inv-value").value);
    const reason = document.getElementById("inv-reason").value.trim() || null;

    const payload =
      mode === "set"
        ? { stock_quantity: Math.max(0, value), reason }
        : { delta: value, reason };

    try {
      await apiFetch(`/api/v1/books/${encodeURIComponent(bookId)}/inventory`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      document.getElementById("inv-modal").classList.add("hidden");
      showToast("Đã cập nhật tồn kho");
      loadAdminBooks();
    } catch (err) {
      showToast(err.message || "Không thể điều chỉnh tồn kho", "error");
    }
  });

  document.getElementById("admin-ship-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const shipId = document.getElementById("as-ship-id").value;
    try {
      await apiFetch(`/api/v1/shipments/admin/${encodeURIComponent(shipId)}/status`, {
        method: "PATCH",
        body: JSON.stringify({
          status: document.getElementById("as-status").value,
          location: document.getElementById("as-location").value.trim(),
          description: document.getElementById("as-desc").value.trim(),
        }),
      });
      document.getElementById("admin-ship-modal").classList.add("hidden");
      showToast("Đã cập nhật chặng vận đơn & đồng bộ sang Order Service");
      await Promise.all([loadAdminShipments(), loadAdminOrders(), loadAdminPayments(), loadAdminBooks()]);
    } catch (err) {
      showToast(err.message || "Không thể cập nhật vận đơn", "error");
    }
  });

  await loadMetaLists();
  await Promise.all([
    loadAdminBooks(),
    loadAdminOrders(),
    loadAdminShipments(),
    loadAdminPayments(),
  ]);
});
