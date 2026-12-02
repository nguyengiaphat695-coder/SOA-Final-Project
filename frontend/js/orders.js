import { apiFetch, generateIdempotencyKey, getToken, getUser, sessionReady } from "./api.js";
import { loadMyReview, openOrderReview } from "./reviews.js?v=order-review-1";
import {
  bindFallbackImages,
  escapeHtml,
  FALLBACK_COVER,
  formatDate,
  formatDateTime,
  formatVnd,
  initLayout,
  renderBadge,
  renderPagination,
  renderTrackingTimeline,
  showToast,
} from "./ui.js";

const state = {
  status: "",
  page: 1,
  page_size: 8,
};
const paymentsInFlight = new Set();

function payButton(order) {
  if (order.status !== "PENDING_PAYMENT" || order.payment_method !== "VNPAY"
      || Date.parse(order.payment_deadline_at) <= Date.now()) return "";
  return `<button type="button" data-pay-order="${escapeHtml(order.id)}" class="px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 disabled:opacity-60 text-white text-xs font-bold">Thanh toán VNPay</button>`;
}

async function payOrder(button) {
  const orderId = button.dataset.payOrder;
  if (paymentsInFlight.has(orderId)) return;
  const storageKey = `bookstore.payment.request.${orderId}`;
  let key = sessionStorage.getItem(storageKey);
  if (!key) {
    key = generateIdempotencyKey();
    sessionStorage.setItem(storageKey, key);
  }
  paymentsInFlight.add(orderId);
  button.disabled = true;
  try {
    const result = await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}/payments`, {
      method: "POST", headers: { "Idempotency-Key": key },
    });
    sessionStorage.removeItem(storageKey);
    if (result.payment_url) {
      window.location.assign(result.payment_url);
    } else {
      showToast("Lần thử này không còn liên kết thanh toán. Kiểm tra trạng thái đơn trước khi thử lại.");
    }
  } catch (err) {
    // A transport error or 5xx may follow a committed S4. Keep that key for the next retry.
    if (err.status >= 400 && err.status < 500 && err.status !== 408 && err.status !== 429) {
      sessionStorage.removeItem(storageKey);
    }
    showToast(err.message || "Không thể kết nối thanh toán", "error");
  } finally {
    paymentsInFlight.delete(orderId);
    button.disabled = false;
  }
}

function canCancelOrder(order) {
  return order.status === "PENDING_PAYMENT" || order.status === "CONFIRMED"; // BR-CAN: customer, before packing
}

function bindOrderReviews(container, items) {
  for (const [index, button] of container.querySelectorAll("[data-order-review]").entries()) {
    const { book_id: bookId, title_snapshot: title } = items[index];
    let opened = false;
    function update(review) {
      button.textContent = review?.status === "HIDDEN" ? "Đánh giá đã ẩn · Sửa"
        : review ? "Đã đánh giá · Sửa" : "Đánh giá";
    }
    button.addEventListener("click", () => {
      opened = true;
      openOrderReview(bookId, title, update);
    });
    loadMyReview(bookId).then((review) => { if (!opened) update(review); }).catch(() => {});
  }
}

function renderShipmentBox(shipment) {
  return `
    <div class="space-y-4">
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs bg-white rounded-xl p-3.5 border border-gray-200">
        <div>
          <div class="text-gray-400">Mã vận đơn</div>
          <div class="font-mono font-extrabold text-gray-900 mt-0.5">${escapeHtml(shipment.tracking_code)}</div>
        </div>
        <div>
          <div class="text-gray-400">Trạng thái vận chuyển mô phỏng</div>
          <div class="mt-0.5">${renderBadge(shipment.status, "shipment")}</div>
        </div>
        <div>
          <div class="text-gray-400">Tỉnh/thành &amp; ngày giao dự kiến</div>
          <div class="font-semibold text-gray-800 mt-0.5">${escapeHtml(shipment.province)} &bull; ${formatDate(shipment.estimated_delivery_date)}</div>
        </div>
      </div>
      <div>
        <div class="text-xs font-extrabold text-gray-800 uppercase tracking-wide mb-3">Lịch sử hành trình</div>
        ${renderTrackingTimeline(shipment.events || shipment.tracking_events)}
      </div>
    </div>
  `;
}

async function lookupTrackingCode(code) {
  const resultBox = document.getElementById("track-lookup-result");
  const trimmed = code.trim();
  if (!trimmed) {
    resultBox.classList.add("hidden");
    return;
  }
  resultBox.classList.remove("hidden");
  resultBox.innerHTML = `<div class="text-xs text-gray-500">Đang tra cứu vận đơn ${escapeHtml(trimmed)}...</div>`;
  try {
    const shipment = await apiFetch(`/api/v1/tracking/${encodeURIComponent(trimmed)}`);
    resultBox.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div class="text-sm font-bold text-gray-900">Kết quả tra cứu vận đơn</div>
        <button id="btn-close-track-box" type="button" class="text-xs text-gray-500 hover:text-gray-800 font-bold">Ẩn</button>
      </div>
      ${renderShipmentBox(shipment)}
    `;
    document.getElementById("btn-close-track-box")?.addEventListener("click", () => {
      resultBox.classList.add("hidden");
    });
  } catch (err) {
    resultBox.innerHTML = `<div class="text-xs font-semibold text-rose-700">${escapeHtml(err.message || "Không tìm thấy vận đơn")}</div>`;
  }
}

async function openOrderDetailModal(orderId) {
  const modal = document.getElementById("order-detail-modal");
  const titleEl = document.getElementById("modal-order-title");
  const dateEl = document.getElementById("modal-order-date");
  const bodyEl = document.getElementById("modal-order-body");

  titleEl.textContent = "Đang tải chi tiết đơn hàng...";
  dateEl.textContent = "";
  bodyEl.innerHTML = `<div class="py-8 text-center text-sm text-gray-500">Đang tổng hợp dữ liệu từ Order, Payment và Shipping Service...</div>`;
  modal.classList.remove("hidden");

  let data;
  try {
    data = await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}`);
  } catch (err) {
    bodyEl.innerHTML = `<div class="p-4 rounded-xl bg-rose-50 text-rose-700 text-sm">${escapeHtml(err.message || "Không tải được đơn hàng")}</div>`;
    return;
  }
  const order = data.order;
  const allowReview = order.status === "DELIVERED" && getUser()?.role === "customer" && getUser()?.email_verified;
  titleEl.textContent = `Đơn hàng ${order.order_code}`;
  dateEl.textContent = `Đặt lúc ${formatDateTime(order.created_at)}`;
  const actor = { CUSTOMER: "Khách hàng", ADMIN: "Quản trị viên", SYSTEM: "Hệ thống", PAYMENT: "Thanh toán", SHIPPING: "Vận chuyển" };
  bodyEl.innerHTML = `
    <div class="flex flex-wrap items-center gap-2">
      ${renderBadge(order.status, "order")}
      ${renderBadge(order.payment_status, "payment")}
      <span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-gray-100 text-gray-700 border border-gray-200">${escapeHtml(order.payment_method)}</span>
    </div>
    ${order.cancel_note ? `<div class="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"><strong>Lý do hủy:</strong> ${escapeHtml(order.cancel_note)}</div>` : ""}
    ${order.status === "PENDING_PAYMENT" ? `<div class="flex flex-wrap items-center gap-3 p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900"><span>Hạn thanh toán ${escapeHtml(formatDateTime(order.payment_deadline_at))}</span>${payButton(order)}</div>` : ""}
    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
      <div class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs space-y-1">
        <div class="font-bold text-gray-800 mb-1">Địa chỉ nhận hàng (đã chụp lúc đặt)</div>
        <div class="font-semibold text-gray-900">${escapeHtml(order.recipient_name)} &bull; ${escapeHtml(order.recipient_phone)}</div>
        <div class="text-gray-600">${escapeHtml(order.street_address)}, ${escapeHtml(order.ward)}, ${escapeHtml(order.province)}</div>
      </div>
      <div class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs space-y-1">
        <div class="font-bold text-gray-800 mb-1">Thanh toán, voucher, hoàn tiền</div>
        <div>Phương thức: <strong>${escapeHtml(order.payment_method)}</strong> · Trạng thái: <strong>${escapeHtml(order.payment_status)}</strong></div>
        ${data.voucher ? `<div>Voucher <strong>${escapeHtml(data.voucher.voucher_code)}</strong>: giảm ${formatVnd(data.voucher.discount_amount)} (${escapeHtml(data.voucher.status)})</div>` : ""}
        ${(data.refund_requests || []).map((r) => `<div>Yêu cầu hoàn ${formatVnd(r.amount)}: ${escapeHtml(r.status)} (hoàn tiền mô phỏng)</div>`).join("")}
      </div>
    </div>
    <section id="order-shipment" class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs" aria-live="polite">Đang tải vận đơn…</section>
    <div class="border border-gray-200 rounded-xl overflow-hidden">
      <div class="bg-gray-50 px-4 py-2.5 text-xs font-extrabold text-gray-700 border-b border-gray-200">Sản phẩm trong đơn</div>
      <div class="divide-y divide-gray-100">
        ${data.items.map((item) => `
          <div class="p-3.5 flex items-center gap-3">
            <img src="${escapeHtml(item.cover_url_snapshot || FALLBACK_COVER)}" alt="" data-fallback="1" class="w-11 h-14 object-contain rounded border border-gray-100 bg-gray-50 shrink-0" />
            <div class="flex-1 min-w-0">
              <div class="text-sm font-bold text-gray-900 truncate">${escapeHtml(item.title_snapshot)}</div>
              <div class="text-xs text-gray-500">${escapeHtml(item.authors_snapshot || "")} · ISBN ${escapeHtml(item.isbn_snapshot)} · ${formatVnd(item.unit_price)} &times; ${item.quantity}</div>
              ${allowReview ? '<button type="button" data-order-review class="mt-2 text-xs font-bold text-[#C92127] underline">Mở mục đánh giá</button>' : ""}
            </div>
            <div class="text-sm font-extrabold text-gray-900">${formatVnd(item.line_total)}</div>
          </div>`).join("")}
      </div>
      <div class="bg-gray-50 px-4 py-3 border-t border-gray-200 text-xs space-y-1">
        <div class="flex justify-between text-gray-600"><span>Tiền sách</span><span>${formatVnd(order.subtotal)}</span></div>
        <div class="flex justify-between text-gray-600"><span>Giảm giá</span><span>− ${formatVnd(order.discount_amount)}</span></div>
        <div class="flex justify-between text-gray-600"><span>Phí vận chuyển</span><span>${formatVnd(order.shipping_fee)}</span></div>
        <div class="flex justify-between text-sm font-extrabold text-[#C92127] pt-1 border-t border-gray-200"><span>Tổng cộng</span><span>${formatVnd(order.total_amount)}</span></div>
      </div>
    </div>
    <div class="bg-gray-50 rounded-xl p-4 border border-gray-200">
      <div class="text-sm font-extrabold text-gray-900 mb-3">Dòng thời gian đơn hàng</div>
      <ol class="space-y-1.5 text-xs">${data.history.map((h) => `<li><span class="text-gray-500">${escapeHtml(formatDateTime(h.created_at))}</span> · ${escapeHtml(h.from_status || "—")} → <strong>${escapeHtml(h.to_status)}</strong> · ${escapeHtml(actor[h.actor_type] || h.actor_type)}${h.reason ? ` · ${escapeHtml(h.reason)}` : ""}</li>`).join("")}</ol>
    </div>
  `;
  bindFallbackImages(bodyEl);
  if (allowReview) bindOrderReviews(bodyEl, data.items);
  bodyEl.querySelector("[data-pay-order]")?.addEventListener("click", (event) => payOrder(event.currentTarget));
  const shipmentBox = bodyEl.querySelector("#order-shipment");
  try {
    const shipment = await apiFetch(`/api/v1/shipments/by-order/${encodeURIComponent(orderId)}`);
    shipmentBox.innerHTML = renderShipmentBox(shipment);
  } catch (err) {
    shipmentBox.textContent = err.status === 404 ? "Vận đơn chưa được tạo." : "Chưa tải được vận đơn. Vui lòng thử lại.";
  }
}

function openCancelModal(orderId, orderCode) {
  document.getElementById("cancel-order-id").value = orderId;
  document.getElementById("cancel-order-code").textContent = orderCode;
  document.getElementById("cancel-reason-input").value = "";
  document.getElementById("cancel-order-modal").classList.remove("hidden");
}

function closeCancelModal() {
  document.getElementById("cancel-order-modal").classList.add("hidden");
}

async function loadMyOrders() {
  const listEl = document.getElementById("orders-list");
  const pagEl = document.getElementById("orders-pagination");
  listEl.innerHTML = `<div class="bg-white rounded-2xl p-8 border border-gray-200 text-center text-sm text-gray-500">Đang tải danh sách đơn hàng...</div>`;

  const qs = new URLSearchParams();
  if (state.status) qs.set("status", state.status);
  qs.set("page", String(state.page));
  qs.set("size", String(state.page_size));

  try {
    const data = await apiFetch(`/api/v1/orders?${qs.toString()}`);
    if (!data.items || data.items.length === 0) {
      listEl.innerHTML = `
        <div class="bg-white rounded-2xl p-10 border border-gray-200 text-center space-y-3">
          <div class="text-base font-bold text-gray-800">Chưa có đơn hàng nào ở trạng thái này</div>
          <a href="/" class="inline-flex px-5 py-2 rounded-xl bg-[#C92127] text-white text-xs font-bold">Mua sắm ngay</a>
        </div>
      `;
      pagEl.innerHTML = "";
      return;
    }

    listEl.innerHTML = data.items
      .map((order) => {
        const previewItems = (order.items || []).slice(0, 2);
        const moreCount = Math.max(0, (order.items || []).length - 2);
        return `
          <div class="bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
            <div class="px-5 py-3.5 bg-gray-50 border-b border-gray-100 flex flex-wrap items-center justify-between gap-2">
              <div class="flex flex-wrap items-center gap-2.5 text-xs">
                <span class="font-mono font-extrabold text-sm text-gray-900">${escapeHtml(order.order_code)}</span>
                <span class="text-gray-400">&bull;</span>
                <span class="text-gray-500">${formatDateTime(order.created_at)}</span>
                ${order.tracking_code ? `<span class="px-2 py-0.5 rounded bg-white border border-gray-200 font-mono text-[11px] text-gray-700">Vận đơn: ${escapeHtml(order.tracking_code)}</span>` : ""}
              </div>
              <div class="flex flex-wrap items-center gap-2">
                ${renderBadge(order.status, "order")}
                ${renderBadge(order.payment_status, "payment")}
              </div>
            </div>

            <div class="p-5 space-y-3">
              ${previewItems
                .map(
                  (item) => `
                <div class="flex items-center gap-3">
                  <img src="${escapeHtml(item.cover_url_snapshot || FALLBACK_COVER)}" alt="${escapeHtml(item.title_snapshot)}" data-fallback="1" class="w-12 h-16 object-contain rounded border border-gray-100 bg-gray-50 shrink-0" />
                  <div class="flex-1 min-w-0">
                    <div class="text-sm font-bold text-gray-900 truncate">${escapeHtml(item.title_snapshot)}</div>
                    <div class="text-xs text-gray-500">SL: ${item.quantity} &times; ${formatVnd(item.unit_price)}</div>
                  </div>
                  <div class="text-sm font-bold text-gray-800">${formatVnd(item.line_total)}</div>
                </div>
              `
                )
                .join("")}
              ${moreCount > 0 ? `<div class="text-xs text-gray-500 font-medium">+ ${moreCount} đầu sách khác trong đơn hàng này</div>` : ""}
              ${!previewItems.length ? `<div class="text-xs text-gray-500">${order.item_lines || 0} đầu sách · bấm "Chi tiết" để xem</div>` : ""}
            </div>

            <div class="px-5 py-3.5 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3 bg-gray-50/50">
              <div class="text-sm">
                <span class="text-gray-500">Tổng thanh toán (${escapeHtml(order.payment_method)}):</span>
                <span class="font-black text-lg text-[#C92127] ml-1">${formatVnd(order.total_amount)}</span>
              </div>
              <div class="flex flex-wrap items-center gap-2">
                ${payButton(order)}
                ${
                  canCancelOrder(order)
                    ? `<button type="button" data-cancel-id="${escapeHtml(order.id)}" data-cancel-code="${escapeHtml(order.order_code)}" class="btn-open-cancel px-3.5 py-2 rounded-xl border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-bold transition">Hủy đơn</button>`
                    : ""
                }
                <button type="button" data-detail-id="${escapeHtml(order.id)}" class="btn-open-detail px-4 py-2 rounded-xl bg-[#C92127] hover:bg-[#A61B20] text-white text-xs font-bold transition">
                  Chi tiết &amp; Vận đơn
                </button>
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    bindFallbackImages(listEl);
    listEl.querySelectorAll("[data-pay-order]").forEach((button) => {
      button.addEventListener("click", () => payOrder(button));
    });

    listEl.querySelectorAll(".btn-open-detail").forEach((btn) => {
      btn.addEventListener("click", () => openOrderDetailModal(btn.dataset.detailId));
    });

    listEl.querySelectorAll(".btn-open-cancel").forEach((btn) => {
      btn.addEventListener("click", () => openCancelModal(btn.dataset.cancelId, btn.dataset.cancelCode));
    });

    renderPagination(pagEl, data.page, Math.max(1, Math.ceil(data.total / data.size)), (p) => {
      state.page = p;
      loadMyOrders();
    });
  } catch (err) {
    listEl.innerHTML = `<div class="bg-rose-50 text-rose-700 p-5 rounded-2xl border border-rose-200 text-sm">${escapeHtml(err.message || "Không thể tải đơn hàng")}</div>`;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  const params = new URLSearchParams(window.location.search);

  document.getElementById("track-lookup-form").addEventListener("submit", (e) => {
    e.preventDefault();
    lookupTrackingCode(document.getElementById("track-code-input").value);
  });

  const trackParam = params.get("track");
  if (trackParam) {
    document.getElementById("track-code-input").value = trackParam;
    lookupTrackingCode(trackParam);
  }

  await sessionReady; // Access token is memory-only and needed for the private order history.
  initLayout();

  document.getElementById("btn-close-detail-modal").addEventListener("click", () => {
    document.getElementById("order-detail-modal").classList.add("hidden");
  });
  document.getElementById("btn-close-cancel-modal").addEventListener("click", closeCancelModal);
  document.getElementById("btn-abort-cancel").addEventListener("click", closeCancelModal);

  document.querySelectorAll(".cancel-reason-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("cancel-reason-input").value = btn.dataset.reason;
    });
  });

  document.getElementById("cancel-order-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const orderId = document.getElementById("cancel-order-id").value;
    const reasonCode = document.getElementById("cancel-reason-code").value;
    const note = document.getElementById("cancel-reason-input").value.trim();
    try {
      await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason_code: reasonCode, note: note || null }),
      });
      closeCancelModal();
      showToast("Đã hủy đơn hàng; kho được trả lại tự động");
      loadMyOrders();
    } catch (err) {
      showToast(err.message || "Không thể hủy đơn hàng", "error");
    }
  });

  document.querySelectorAll(".order-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.status = tab.dataset.status;
      state.page = 1;
      document.querySelectorAll(".order-tab").forEach((t) => {
        const active = t.dataset.status === state.status;
        t.className = active
          ? "order-tab px-3.5 py-1.5 rounded-full text-xs font-bold bg-[#C92127] text-white"
          : "order-tab px-3.5 py-1.5 rounded-full text-xs font-semibold bg-gray-100 text-gray-700 hover:bg-gray-200";
      });
      if (getToken()) loadMyOrders();
    });
  });

  if (!getToken()) {
    document.getElementById("orders-guest-note").classList.remove("hidden");
    return;
  }

  await loadMyOrders();
  const openOrderId = params.get("order_id") || params.get("id");
  if (openOrderId) {
    openOrderDetailModal(openOrderId);
  }
});
