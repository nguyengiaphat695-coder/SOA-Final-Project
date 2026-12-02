import { apiFetch, generateIdempotencyKey, getUser, requireAuth, sessionReady } from "./api.js";
import { createAddressForm } from "./address-form.js?v=address-init-2";
import { bindFallbackImages, escapeHtml, FALLBACK_COVER, formatVnd, initLayout, refreshCartBadge, showToast } from "./ui.js";

// The server is the only source of prices, discount and fee (BR-PRC-01). The page shows the preview and sends back
// exactly what the customer saw; a change answers 409 CHECKOUT_CHANGED and the customer confirms with a NEW key.
let addresses = [];
let selectedAddressId = null;
let preview = null;
let idempotencyKey = generateIdempotencyKey();
let placing = false;
let previewRequest = 0;
let appliedVoucher = null;

function renderAddresses() {
  const box = document.getElementById("saved-addresses");
  if (!addresses.length) {
    box.innerHTML = `<div class="md:col-span-2 text-sm text-gray-600 p-4 border border-dashed rounded-xl">Bạn chưa có địa chỉ giao hàng. Hãy thêm địa chỉ để tính phí vận chuyển.</div>`;
    return;
  }
  box.innerHTML = addresses
    .map(
      (a) => `<label class="border-2 rounded-2xl p-4 cursor-pointer ${a.id === selectedAddressId ? "border-[#C92127] bg-red-50/40" : "border-gray-200"}">
        <input type="radio" name="addr" value="${escapeHtml(a.id)}" ${a.id === selectedAddressId ? "checked" : ""} class="sr-only peer" />
        <div class="font-bold text-sm">${escapeHtml(a.recipient_name)} · ${escapeHtml(a.recipient_phone)} ${a.is_default ? '<span class="ml-1 px-2 rounded-full bg-[#C92127] text-white text-[10px]">Mặc định</span>' : ""}</div>
        <div class="text-xs text-gray-600 mt-1">${escapeHtml(a.street_address)}, ${escapeHtml(a.ward)}, ${escapeHtml(a.province)}</div>
      </label>`
    )
    .join("");
  box.querySelectorAll("input[name=addr]").forEach((r) =>
    r.addEventListener("change", () => {
      selectedAddressId = r.value;
      renderAddresses();
      loadPreview();
    })
  );
}

function renderPreview() {
  const p = preview;
  document.getElementById("checkout-item-count").textContent = String(p.lines.reduce((n, l) => n + l.quantity, 0));
  document.getElementById("checkout-subtotal").textContent = formatVnd(p.subtotal);
  document.getElementById("checkout-discount").textContent = p.discount ? `− ${formatVnd(p.discount)}` : formatVnd(0);
  document.getElementById("checkout-shipping-fee").textContent = p.shipping_fee ? formatVnd(p.shipping_fee) : "Miễn phí";
  document.getElementById("checkout-shipping-zone").textContent = p.shipping.zone;
  document.getElementById("checkout-shipping-days").textContent = `${p.shipping.eta_days.min} – ${p.shipping.eta_days.max} ngày`;
  document.getElementById("checkout-total").textContent = formatVnd(p.total);
  const vs = document.getElementById("voucher-status");
  vs.className = "text-xs";
  vs.textContent = "";
  if (p.voucher_status) {
    vs.className = `text-xs font-semibold ${p.voucher_status.applied ? "text-emerald-700" : "text-amber-700"}`;
    vs.textContent = `${p.voucher_status.code}: ${p.voucher_status.message}`;
  }
  const current = document.querySelector("input[name=payment_method]:checked")?.value;
  document.getElementById("payment-methods").innerHTML = p.allowed_methods
    .map(
      (m) => `<label class="border-2 rounded-2xl p-4 flex items-start gap-3 ${m.allowed ? "cursor-pointer border-gray-200" : "opacity-60 border-gray-100"}">
        <input type="radio" name="payment_method" value="${m.method}" ${m.allowed ? "" : "disabled"}
          ${(current === m.method && m.allowed) || (!current && m.method === "COD") ? "checked" : ""} class="mt-1" />
        <div><div class="font-bold text-sm">${m.method === "COD" ? "Thanh toán khi nhận hàng (COD)" : "VNPay"}</div>
        <p class="text-xs text-gray-500 mt-1">${escapeHtml(m.message || (m.method === "COD" ? "Trả tiền mặt cho người giao hàng khi nhận sách." : "Thanh toán trực tuyến qua VNPay."))}</p></div>
      </label>`
    )
    .join("");
  const list = document.getElementById("checkout-items");
  list.innerHTML = p.lines
    .map(
      (l) => `<div class="py-3 flex gap-3 items-center">
        <img src="${escapeHtml(l.cover_url || FALLBACK_COVER)}" data-fallback="1" class="w-12 h-16 object-contain rounded border" alt="" />
        <div class="flex-1 min-w-0"><div class="font-semibold text-sm truncate">${escapeHtml(l.title)}</div>
          <div class="text-xs text-gray-500">${formatVnd(l.unit_price)} × ${l.quantity}</div></div>
        <div class="font-bold text-sm">${formatVnd(l.line_total)}</div></div>`
    )
    .join("");
  bindFallbackImages(list);
}

async function loadPreview() {
  const request = ++previewRequest;
  const button = document.getElementById("btn-place-order");
  button.disabled = true;
  preview = null;
  if (!selectedAddressId) return;
  const code = document.getElementById("voucher-code").value.trim();
  try {
    const result = await apiFetch("/api/v1/checkout/preview", {
      method: "POST",
      body: JSON.stringify({ address_id: selectedAddressId, voucher_code: code || null }),
    });
    if (request !== previewRequest) return;
    preview = result;
    appliedVoucher = code;
    if (result.address) {
      addresses = addresses.map((address) => address.id === selectedAddressId ? { ...address, ...result.address } : address);
      renderAddresses();
    }
    idempotencyKey = generateIdempotencyKey(); // new preview = new attempt (BR-PRC-03)
    document.getElementById("checkout-changes").classList.add("hidden");
    renderPreview();
    button.disabled = false;
  } catch (err) {
    if (request !== previewRequest) return;
    if (err.code === "CART_NOT_READY") {
      showToast("Có dòng trong giỏ cần xử lý trước khi đặt hàng", "error");
      setTimeout(() => (window.location.href = "/cart.html"), 1200);
    } else if (err.code === "VOUCHER_INVALID") {
      const vs = document.getElementById("voucher-status");
      vs.className = "text-xs font-semibold text-rose-700";
      vs.textContent = err.message;
    } else {
      showToast(err.message || "Không tính được đơn hàng", "error");
    }
  }
}

function describeChanges(details) {
  const parts = [];
  if (!details) return "Thông tin đơn hàng đã thay đổi.";
  if ((details.changes || []).includes("address")) parts.push("địa chỉ giao hàng");
  if ((details.changes || []).includes("cart")) parts.push("giỏ hàng");
  if ((details.changes || []).includes("price")) parts.push("giá sách");
  if ((details.changes || []).includes("discount")) parts.push("mức giảm giá");
  if ((details.changes || []).includes("shipping_fee")) parts.push("phí vận chuyển");
  if (!parts.length) parts.push("thông tin đơn hàng");
  const total = details.total ? ` Tổng mới: ${formatVnd(details.total)}.` : "";
  return `Đã thay đổi: ${parts.join(", ")}.${total} Vui lòng xem lại trước khi đặt.`;
}

async function placeOrder() {
  if (placing || !preview) return;
  const method = document.querySelector("input[name=payment_method]:checked")?.value;
  if (!method) {
    showToast("Chọn phương thức thanh toán", "error");
    return;
  }
  placing = true;
  const btn = document.getElementById("btn-place-order");
  btn.disabled = true;
  btn.textContent = "Đang đặt hàng...";
  try {
    const order = await apiFetch("/api/v1/orders", {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify({
        address_id: selectedAddressId,
        address_version: preview.address_version,
        payment_method: method,
        voucher_code: appliedVoucher || null,
        seen: {
          lines: preview.lines.map((l) => ({ book_id: l.book_id, quantity: l.quantity, unit_price: l.unit_price })),
          discount: preview.discount,
          shipping_fee: preview.shipping_fee,
        },
      }),
    });
    refreshCartBadge();
    showToast(`Đặt hàng thành công: ${order.order_code}`);
    if (order.payment_url) {
      window.location.href = order.payment_url;
    } else {
      window.location.href = `/orders.html?id=${encodeURIComponent(order.order_id)}`;
    }
  } catch (err) {
    if (err.code === "CHECKOUT_CHANGED") {
      preview = null;
      document.getElementById("checkout-changes-text").textContent = describeChanges(err.details);
      document.getElementById("checkout-changes").classList.remove("hidden");
    } else if (err.code === "CHECKOUT_IN_PROGRESS") {
      showToast("Đơn hàng đang được xử lý, vui lòng chờ trong giây lát", "error");
    } else {
      showToast(err.message || "Không thể đặt hàng", "error");
      if (err.status >= 400 && err.status < 500 && err.status !== 408 && err.status !== 429) {
        idempotencyKey = generateIdempotencyKey();
      }
    }
    btn.disabled = preview === null;
  } finally {
    placing = false;
    btn.textContent = "Xác nhận đặt hàng";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;
  const openAddressForm = createAddressForm(async (address) => {
    addresses = [address, ...addresses.map((saved) => address.is_default ? { ...saved, is_default: false } : saved)];
    selectedAddressId = address.id;
    renderAddresses();
    await loadPreview();
  });
  document.getElementById("btn-checkout-add-address").addEventListener("click", () => {
    const user = getUser();
    openAddressForm(null, { name: user?.full_name, phone: user?.phone, isDefault: addresses.length === 0 });
  });
  try {
    addresses = await apiFetch("/api/v1/users/me/addresses");
  } catch (err) {
    showToast(err.message || "Không tải được sổ địa chỉ", "error");
  }
  const def = addresses.find((a) => a.is_default) || addresses[0];
  selectedAddressId = def ? def.id : null;
  document.getElementById("checkout-loading").classList.add("hidden");
  document.getElementById("checkout-content").classList.remove("hidden");
  renderAddresses();
  document.getElementById("btn-place-order").disabled = true;
  document.getElementById("btn-apply-voucher").addEventListener("click", loadPreview);
  document.getElementById("voucher-code").addEventListener("input", () => {
    ++previewRequest;
    preview = null;
    document.getElementById("btn-place-order").disabled = true;
    document.getElementById("voucher-status").textContent = "Bấm Áp dụng để cập nhật tổng tiền.";
  });
  document.getElementById("btn-clear-voucher").addEventListener("click", () => {
    document.getElementById("voucher-code").value = "";
    loadPreview();
  });
  document.getElementById("btn-accept-changes").addEventListener("click", loadPreview);
  document.getElementById("btn-place-order").addEventListener("click", placeOrder);
  await loadPreview();
});
