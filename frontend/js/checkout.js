import { apiFetch, generateIdempotencyKey, getUser, requireAuth, sessionReady } from "./api.js";
import {
  bindFallbackImages,
  escapeHtml,
  FALLBACK_COVER,
  formatVnd,
  initLayout,
  showToast,
} from "./ui.js";

let cartData = null;
let savedAddresses = [];
let selectedAddressId = null;
let useCustomAddress = false;
let paymentMethod = "VNPAY";
let idempotencyKey = generateIdempotencyKey();
let currentShippingFee = 0;

function refreshIdempotencyKey() {
  idempotencyKey = generateIdempotencyKey();
  const display = document.getElementById("idempotency-key-display");
  if (display) display.textContent = idempotencyKey;
}

function getSelectedShippingAddress() {
  if (useCustomAddress || savedAddresses.length === 0) {
    return {
      recipient_name: document.getElementById("addr-name").value.trim(),
      recipient_phone: document.getElementById("addr-phone").value.trim(),
      province: document.getElementById("addr-province").value.trim(),
      district: document.getElementById("addr-district").value.trim(),
      ward: document.getElementById("addr-ward").value.trim(),
      street_address: document.getElementById("addr-street").value.trim(),
    };
  }
  const addr = savedAddresses.find((a) => a.id === selectedAddressId) || savedAddresses[0];
  return {
    recipient_name: addr.recipient_name,
    recipient_phone: addr.recipient_phone,
    province: addr.province,
    // Transitional (until P6-04): the baseline Order API still requires a district; two-level addresses send the
    // legacy district when one exists, otherwise a neutral placeholder.
    district: addr.legacy_district || addr.district || "Không áp dụng",
    ward: addr.ward,
    street_address: addr.street_address,
  };
}

function renderSavedAddresses() {
  const container = document.getElementById("saved-addresses");
  const form = document.getElementById("custom-address-form");
  const toggleBtn = document.getElementById("btn-toggle-custom-addr");

  if (savedAddresses.length === 0) {
    container.innerHTML = `<div class="col-span-full text-xs text-gray-500">Bạn chưa có địa chỉ đã lưu. Vui lòng nhập địa chỉ giao hàng bên dưới.</div>`;
    useCustomAddress = true;
    form.classList.remove("hidden");
    toggleBtn.classList.add("hidden");
    return;
  }

  toggleBtn.classList.remove("hidden");
  toggleBtn.textContent = useCustomAddress ? "Chọn từ sổ địa chỉ" : "+ Nhập địa chỉ khác";

  if (useCustomAddress) {
    container.classList.add("hidden");
    form.classList.remove("hidden");
  } else {
    container.classList.remove("hidden");
    form.classList.add("hidden");
  }

  container.innerHTML = savedAddresses
    .map((addr) => {
      const active = addr.id === selectedAddressId;
      return `
        <label class="border-2 rounded-2xl p-4 cursor-pointer transition flex items-start gap-3 ${
          active ? "border-[#C92127] bg-red-50/40" : "border-gray-200 hover:border-gray-300"
        }">
          <input type="radio" name="saved_addr" value="${escapeHtml(addr.id)}" ${active ? "checked" : ""} class="mt-1 text-[#C92127]" />
          <div class="text-xs space-y-1 min-w-0">
            <div class="flex flex-wrap items-center gap-2">
              <span class="font-bold text-sm text-gray-900">${escapeHtml(addr.recipient_name)}</span>
              ${addr.is_default ? `<span class="px-2 py-0.5 rounded bg-red-100 text-[#C92127] text-[10px] font-bold">Mặc định</span>` : ""}
            </div>
            <div class="text-gray-600 font-semibold">${escapeHtml(addr.recipient_phone)}</div>
            <div class="text-gray-600 leading-relaxed">
              ${escapeHtml(addr.street_address)}, ${escapeHtml(addr.ward)}, ${escapeHtml(addr.province)}
            </div>
          </div>
        </label>
      `;
    })
    .join("");

  container.querySelectorAll('input[name="saved_addr"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      selectedAddressId = radio.value;
      refreshIdempotencyKey();
      renderSavedAddresses();
      updateShippingQuote();
    });
  });
}

function renderCheckoutItems() {
  const container = document.getElementById("checkout-items");
  container.innerHTML = cartData.items
    .map(
      (item) => `
      <div class="py-3 flex items-center gap-3">
        <img src="${escapeHtml(item.cover_url || FALLBACK_COVER)}" alt="${escapeHtml(item.title)}" data-fallback="1" class="w-12 h-16 object-contain rounded border border-gray-100 bg-gray-50 shrink-0" />
        <div class="flex-1 min-w-0">
          <div class="text-sm font-bold text-gray-900 truncate">${escapeHtml(item.title)}</div>
          <div class="text-xs text-gray-500">${formatVnd(item.unit_price)} &times; ${item.quantity}</div>
        </div>
        <div class="text-sm font-extrabold text-gray-900">${formatVnd(item.line_total)}</div>
      </div>
    `
    )
    .join("");
  bindFallbackImages(container);

  document.getElementById("checkout-item-count").textContent = String(cartData.total_items);
  document.getElementById("checkout-subtotal").textContent = formatVnd(cartData.subtotal);
}

async function updateShippingQuote() {
  if (!cartData) return;
  const addr = getSelectedShippingAddress();
  const feeEl = document.getElementById("checkout-shipping-fee");
  const zoneEl = document.getElementById("checkout-shipping-zone");
  const daysEl = document.getElementById("checkout-shipping-days");
  const totalEl = document.getElementById("checkout-total");

  if (!addr.province) {
    currentShippingFee = 0;
    feeEl.textContent = "Nhập tỉnh/thành để tính";
    zoneEl.textContent = "—";
    daysEl.textContent = "—";
    totalEl.textContent = formatVnd(cartData.subtotal);
    return;
  }

  try {
    const res = await apiFetch("/api/v1/shipping/calculate", {
      method: "POST",
      body: JSON.stringify({
        province: addr.province,
        item_count: cartData.total_items,
        subtotal: cartData.subtotal,
      }),
    });
    currentShippingFee = Number(res.shipping_fee || 0);
    feeEl.innerHTML = res.is_free_shipping
      ? `<span class="text-emerald-700 font-bold">Miễn phí (0 ₫)</span>`
      : formatVnd(currentShippingFee);
    zoneEl.textContent = res.zone;
    daysEl.textContent = res.estimated_days;
    totalEl.textContent = formatVnd(Number(cartData.subtotal) + currentShippingFee);
  } catch {
    feeEl.textContent = "Chưa tính được";
  }
}

async function handlePlaceOrder() {
  const addr = getSelectedShippingAddress();
  if (
    addr.recipient_name.length < 2 ||
    addr.recipient_phone.length < 9 ||
    addr.province.length < 2 ||
    addr.district.length < 2 ||
    addr.ward.length < 2 ||
    addr.street_address.length < 3
  ) {
    showToast("Vui lòng điền đầy đủ và hợp lệ thông tin địa chỉ giao hàng", "warning");
    return;
  }

  const btn = document.getElementById("btn-place-order");
  btn.disabled = true;
  btn.textContent = "Đang xử lý đơn hàng...";

  try {
    if (useCustomAddress && document.getElementById("addr-save-book").checked) {
      try {
        await apiFetch("/api/v1/users/me/addresses", {
          method: "POST",
          body: JSON.stringify({ ...addr, is_default: savedAddresses.length === 0 }),
        });
        document.getElementById("addr-save-book").checked = false;
      } catch {
      }
    }

    const order = await apiFetch("/api/v1/orders", {
      method: "POST",
      headers: {
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify({
        shipping_address: addr,
        payment_method: paymentMethod,
      }),
    });

    if (order.payment_method === "VNPAY" && order.payment_url) {
      showToast("Đơn hàng đã được tạo. Đang chuyển hướng sang cổng VNPay...");
      window.location.href = order.payment_url;
      return;
    }

    showToast(`Đặt hàng thành công! Mã đơn: ${order.order_code}`);
    window.location.href = `/orders.html?order_id=${encodeURIComponent(order.id)}`;
  } catch (err) {
    if (err.code === "IDEMPOTENCY_CONFLICT") {
      refreshIdempotencyKey();
    }
    showToast(err.message || "Đặt hàng thất bại, vui lòng thử lại", "error");
    btn.disabled = false;
    btn.textContent = "Xác nhận đặt hàng";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;

  const user = getUser();
  if (user) {
    document.getElementById("addr-name").value = user.full_name || "";
    document.getElementById("addr-phone").value = user.phone || "";
  }
  refreshIdempotencyKey();

  try {
    const [cart, addresses] = await Promise.all([
      apiFetch("/api/v1/cart"),
      apiFetch("/api/v1/users/me/addresses"),
    ]);

    if (!cart.items || cart.items.length === 0) {
      showToast("Giỏ hàng đang trống, vui lòng chọn sách trước khi thanh toán", "warning");
      window.location.href = "/cart.html";
      return;
    }

    cartData = cart;
    savedAddresses = addresses || [];
    const defaultAddr = savedAddresses.find((a) => a.is_default) || savedAddresses[0];
    selectedAddressId = defaultAddr ? defaultAddr.id : null;

    document.getElementById("checkout-loading").classList.add("hidden");
    document.getElementById("checkout-content").classList.remove("hidden");

    renderSavedAddresses();
    renderCheckoutItems();
    await updateShippingQuote();
  } catch (err) {
    document.getElementById("checkout-loading").textContent = err.message || "Không thể tải dữ liệu thanh toán.";
  }

  document.getElementById("btn-toggle-custom-addr").addEventListener("click", () => {
    useCustomAddress = !useCustomAddress;
    refreshIdempotencyKey();
    renderSavedAddresses();
    updateShippingQuote();
  });

  ["addr-name", "addr-phone", "addr-province", "addr-district", "addr-ward", "addr-street"].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener("input", () => {
      refreshIdempotencyKey();
    });
    if (id === "addr-province") {
      el.addEventListener("change", updateShippingQuote);
      el.addEventListener("blur", updateShippingQuote);
    }
  });

  document.querySelectorAll('input[name="payment_method"]').forEach((radio) => {
    radio.addEventListener("change", () => {
      paymentMethod = radio.value;
      refreshIdempotencyKey();
      document.querySelectorAll(".payment-option").forEach((card) => {
        const active = card.dataset.method === paymentMethod;
        card.className = `payment-option border-2 rounded-2xl p-4 cursor-pointer flex items-start gap-3 transition ${
          active ? "border-[#C92127] bg-red-50/40" : "border-gray-200 hover:border-gray-300"
        }`;
      });
    });
  });

  document.getElementById("btn-place-order").addEventListener("click", handlePlaceOrder);
});
