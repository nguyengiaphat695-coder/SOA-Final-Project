import { apiFetch, getToken, sessionReady } from "./api.js";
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

function canCancelOrder(order) {
  return order.status === "PENDING_PAYMENT" || (order.status === "CONFIRMED" && order.payment_method === "COD");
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
          <div class="text-gray-400">Trạng thái vận chuyển</div>
          <div class="mt-0.5">${renderBadge(shipment.status, "shipment")}</div>
        </div>
        <div>
          <div class="text-gray-400">Đơn vị &amp; Dự kiến</div>
          <div class="font-semibold text-gray-800 mt-0.5">${escapeHtml(shipment.carrier_name)} &bull; ${formatDate(shipment.estimated_delivery_date)}</div>
        </div>
      </div>
      <div>
        <div class="text-xs font-extrabold text-gray-800 uppercase tracking-wide mb-3">Lịch sử hành trình</div>
        ${renderTrackingTimeline(shipment.tracking_events)}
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
    const shipment = await apiFetch(`/api/v1/shipments/track/${encodeURIComponent(trimmed)}`);
    resultBox.innerHTML = `
      <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div class="text-sm font-bold text-gray-900">Đơn hàng: <span class="font-mono">${escapeHtml(shipment.order_code)}</span> &bull; Người nhận: ${escapeHtml(shipment.recipient_name)}</div>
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

  const [orderRes, paymentRes, shipRes] = await Promise.allSettled([
    apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}`),
    apiFetch(`/api/v1/payments/order/${encodeURIComponent(orderId)}`),
    apiFetch(`/api/v1/shipments/order/${encodeURIComponent(orderId)}`),
  ]);

  if (orderRes.status !== "fulfilled") {
    bodyEl.innerHTML = `<div class="p-4 rounded-xl bg-rose-50 text-rose-700 text-sm">${escapeHtml(orderRes.reason?.message || "Không tải được đơn hàng")}</div>`;
    return;
  }

  const order = orderRes.value;
  titleEl.textContent = `Đơn hàng ${order.order_code}`;
  dateEl.textContent = `Đặt lúc ${formatDateTime(order.created_at)}`;

  const addr = order.shipping_address || {};
  const paymentHtml =
    paymentRes.status === "fulfilled"
      ? `
      <div class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs space-y-1.5">
        <div class="flex items-center justify-between">
          <span class="font-bold text-gray-800">Thông tin thanh toán</span>
          ${renderBadge(paymentRes.value.status, "payment")}
        </div>
        <div>Phương thức: <strong>${escapeHtml(paymentRes.value.method)}</strong> &bull; Mã GD: <span class="font-mono">${escapeHtml(paymentRes.value.txn_ref)}</span></div>
        ${paymentRes.value.vnp_transaction_no ? `<div>Mã GD VNPay: <span class="font-mono">${escapeHtml(paymentRes.value.vnp_transaction_no)}</span> (${escapeHtml(paymentRes.value.vnp_bank_code || "VNPay")})</div>` : ""}
        ${paymentRes.value.paid_at ? `<div>Thanh toán lúc: ${formatDateTime(paymentRes.value.paid_at)}</div>` : ""}
        ${
          order.status === "PENDING_PAYMENT" && paymentRes.value?.payment_url
            ? `<div class="pt-1.5"><a href="${escapeHtml(paymentRes.value.payment_url)}" class="inline-flex items-center px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition">Thanh toán ngay qua VNPay</a></div>`
            : ""
        }
      </div>
    `
      : `<div class="text-xs text-gray-500">Chưa có dữ liệu thanh toán chi tiết.</div>`;

  const shipHtml =
    shipRes.status === "fulfilled"
      ? renderShipmentBox(shipRes.value)
      : `<div class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs text-gray-500">Vận đơn sẽ được khởi tạo ngay sau khi đơn hàng được xác nhận thanh toán.</div>`;

  bodyEl.innerHTML = `
    <div class="flex flex-wrap items-center gap-2">
      ${renderBadge(order.status, "order")}
      ${renderBadge(order.payment_status, "payment")}
      <span class="px-2.5 py-0.5 rounded-full text-xs font-bold bg-gray-100 text-gray-700 border border-gray-200">${escapeHtml(order.payment_method)}</span>
    </div>

    ${
      order.cancel_reason
        ? `<div class="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800"><strong>Lý do hủy:</strong> ${escapeHtml(order.cancel_reason)}</div>`
        : ""
    }

    <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
      <div class="bg-gray-50 rounded-xl p-4 border border-gray-200 text-xs space-y-1">
        <div class="font-bold text-gray-800 mb-1">Địa chỉ nhận hàng</div>
        <div class="font-semibold text-gray-900">${escapeHtml(addr.recipient_name)} &bull; ${escapeHtml(addr.recipient_phone)}</div>
        <div class="text-gray-600">${escapeHtml(addr.street_address)}, ${escapeHtml(addr.ward)}, ${escapeHtml(addr.district)}, ${escapeHtml(addr.province)}</div>
      </div>
      ${paymentHtml}
    </div>

    <div class="border border-gray-200 rounded-xl overflow-hidden">
      <div class="bg-gray-50 px-4 py-2.5 text-xs font-extrabold text-gray-700 border-b border-gray-200">Sản phẩm trong đơn</div>
      <div class="divide-y divide-gray-100">
        ${order.items
          .map(
            (item) => `
          <div class="p-3.5 flex items-center gap-3">
            <img src="${escapeHtml(item.book_cover_snapshot || FALLBACK_COVER)}" alt="${escapeHtml(item.book_title_snapshot)}" data-fallback="1" class="w-11 h-14 object-contain rounded border border-gray-100 bg-gray-50 shrink-0" />
            <div class="flex-1 min-w-0">
              <div class="text-sm font-bold text-gray-900 truncate">${escapeHtml(item.book_title_snapshot)}</div>
              <div class="text-xs text-gray-500">ISBN: ${escapeHtml(item.book_isbn_snapshot)} &bull; ${formatVnd(item.unit_price)} &times; ${item.quantity}</div>
            </div>
            <div class="text-sm font-extrabold text-gray-900">${formatVnd(item.line_total)}</div>
          </div>
        `
          )
          .join("")}
      </div>
      <div class="bg-gray-50 px-4 py-3 border-t border-gray-200 text-xs space-y-1">
        <div class="flex justify-between text-gray-600"><span>Tiền sách</span><span>${formatVnd(order.subtotal)}</span></div>
        <div class="flex justify-between text-gray-600"><span>Phí vận chuyển</span><span>${formatVnd(order.shipping_fee)}</span></div>
        <div class="flex justify-between text-sm font-extrabold text-[#C92127] pt-1 border-t border-gray-200"><span>Tổng cộng</span><span>${formatVnd(order.total_amount)}</span></div>
      </div>
    </div>

    <div class="bg-gray-50 rounded-xl p-4 border border-gray-200">
      <div class="text-sm font-extrabold text-gray-900 mb-3">Theo dõi vận đơn</div>
      ${shipHtml}
    </div>
  `;

  bindFallbackImages(bodyEl);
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
  qs.set("page_size", String(state.page_size));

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
                  <img src="${escapeHtml(item.book_cover_snapshot || FALLBACK_COVER)}" alt="${escapeHtml(item.book_title_snapshot)}" data-fallback="1" class="w-12 h-16 object-contain rounded border border-gray-100 bg-gray-50 shrink-0" />
                  <div class="flex-1 min-w-0">
                    <div class="text-sm font-bold text-gray-900 truncate">${escapeHtml(item.book_title_snapshot)}</div>
                    <div class="text-xs text-gray-500">SL: ${item.quantity} &times; ${formatVnd(item.unit_price)}</div>
                  </div>
                  <div class="text-sm font-bold text-gray-800">${formatVnd(item.line_total)}</div>
                </div>
              `
                )
                .join("")}
              ${moreCount > 0 ? `<div class="text-xs text-gray-500 font-medium">+ ${moreCount} đầu sách khác trong đơn hàng này</div>` : ""}
            </div>

            <div class="px-5 py-3.5 border-t border-gray-100 flex flex-wrap items-center justify-between gap-3 bg-gray-50/50">
              <div class="text-sm">
                <span class="text-gray-500">Tổng thanh toán (${escapeHtml(order.payment_method)}):</span>
                <span class="font-black text-lg text-[#C92127] ml-1">${formatVnd(order.total_amount)}</span>
              </div>
              <div class="flex flex-wrap items-center gap-2">
                ${
                  order.status === "PENDING_PAYMENT" && order.payment_url
                    ? `<a href="${escapeHtml(order.payment_url)}" class="px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition">Thanh toán VNPay</a>`
                    : ""
                }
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

    listEl.querySelectorAll(".btn-open-detail").forEach((btn) => {
      btn.addEventListener("click", () => openOrderDetailModal(btn.dataset.detailId));
    });

    listEl.querySelectorAll(".btn-open-cancel").forEach((btn) => {
      btn.addEventListener("click", () => openCancelModal(btn.dataset.cancelId, btn.dataset.cancelCode));
    });

    renderPagination(pagEl, data.page, data.total_pages, (p) => {
      state.page = p;
      loadMyOrders();
    });
  } catch (err) {
    listEl.innerHTML = `<div class="bg-rose-50 text-rose-700 p-5 rounded-2xl border border-rose-200 text-sm">${escapeHtml(err.message || "Không thể tải đơn hàng")}</div>`;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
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
    const reason = document.getElementById("cancel-reason-input").value.trim();
    try {
      await apiFetch(`/api/v1/orders/${encodeURIComponent(orderId)}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      });
      closeCancelModal();
      showToast("Đã hủy đơn hàng và tự động hoàn tồn kho");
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
  const openOrderId = params.get("order_id");
  if (openOrderId) {
    openOrderDetailModal(openOrderId);
  }
});
