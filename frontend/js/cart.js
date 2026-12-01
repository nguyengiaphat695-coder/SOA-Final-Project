import { apiFetch, requireAuth, sessionReady } from "./api.js";
import {
  bindFallbackImages,
  escapeHtml,
  FALLBACK_COVER,
  formatVnd,
  initLayout,
  refreshCartBadge,
  showToast,
} from "./ui.js";

const FREE_SHIPPING_THRESHOLD = 300000;

function renderCart(cart) {
  const loadingEl = document.getElementById("cart-loading");
  const emptyEl = document.getElementById("cart-empty");
  const contentEl = document.getElementById("cart-content");
  const clearBtn = document.getElementById("btn-clear-cart");

  loadingEl.classList.add("hidden");

  if (!cart.items || cart.items.length === 0) {
    emptyEl.classList.remove("hidden");
    contentEl.classList.add("hidden");
    clearBtn.classList.add("hidden");
    refreshCartBadge();
    return;
  }

  emptyEl.classList.add("hidden");
  contentEl.classList.remove("hidden");
  clearBtn.classList.remove("hidden");

  const itemsContainer = document.getElementById("cart-items");
  let hasStockIssue = false;

  const STATUS = {
    INACTIVE: "Sách đã ngừng kinh doanh — hãy xóa dòng này để đặt hàng",
    OUT_OF_STOCK: "Sách tạm hết hàng — hãy xóa dòng này để đặt hàng",
    INSUFFICIENT: "Vượt số lượng còn — hãy giảm số lượng",
  };
  itemsContainer.innerHTML = cart.items
    .map((raw) => {
      // BR-CART-03: a line that is not OK stays visible with its reason, is excluded from the subtotal and blocks checkout
      const item = { ...raw, title: raw.book ? raw.book.title : "Sách không còn trong danh mục", cover_url: raw.book ? raw.book.cover_url : null,
        stock_quantity: raw.available };
      const insufficient = item.line_status !== "OK";
      if (insufficient) hasStockIssue = true;
      return `
        <div class="bg-white rounded-2xl p-4 sm:p-5 border border-gray-200 shadow-sm flex flex-col sm:flex-row sm:items-center gap-4">
          <a href="/book.html?id=${encodeURIComponent(item.book_id)}" class="w-20 h-28 bg-gray-50 rounded-xl border border-gray-100 p-1.5 flex items-center justify-center shrink-0">
            <img src="${escapeHtml(item.cover_url || FALLBACK_COVER)}" alt="${escapeHtml(item.title)}" data-fallback="1" class="w-full h-full object-contain rounded" />
          </a>

          <div class="flex-1 min-w-0 space-y-1.5">
            <a href="/book.html?id=${encodeURIComponent(item.book_id)}" class="font-bold text-sm sm:text-base text-gray-900 hover:text-[#C92127] line-clamp-2">
              ${escapeHtml(item.title)}
            </a>
            <div class="text-sm font-extrabold text-[#C92127]">${item.unit_price != null ? formatVnd(item.unit_price) : "—"}</div>
            <div class="text-xs ${insufficient ? "text-rose-700 font-bold" : "text-gray-500"}">
              ${insufficient ? escapeHtml(STATUS[item.line_status] || item.line_status) : `Còn ${item.stock_quantity} quyển`}
            </div>
          </div>

          <div class="flex items-center justify-between sm:justify-end gap-4 pt-2 sm:pt-0 border-t sm:border-t-0 border-gray-100">
            <div class="inline-flex items-center border border-gray-300 rounded-xl bg-white overflow-hidden">
              <button type="button" data-qty-step="-1" data-book-id="${escapeHtml(item.book_id)}" data-current="${item.quantity}" class="btn-qty w-8 h-9 font-bold text-gray-600 hover:bg-gray-100">&minus;</button>
              <input type="number" min="1" max="${Math.max(1, Math.min(99, item.stock_quantity))}" value="${item.quantity}" data-book-id="${escapeHtml(item.book_id)}" class="input-qty w-12 h-9 text-center text-sm font-bold border-x border-gray-200 focus:outline-none" />
              <button type="button" data-qty-step="1" data-book-id="${escapeHtml(item.book_id)}" data-current="${item.quantity}" class="btn-qty w-8 h-9 font-bold text-gray-600 hover:bg-gray-100">+</button>
            </div>

            <div class="text-right min-w-[95px]">
              <div class="text-xs text-gray-400">Thành tiền</div>
              <div class="text-sm font-extrabold text-gray-900">${formatVnd(item.line_total)}</div>
            </div>

            <button type="button" data-remove-id="${escapeHtml(item.book_id)}" title="Xóa khỏi giỏ" class="btn-remove p-2 rounded-lg text-gray-400 hover:text-rose-700 hover:bg-rose-50 transition">
              <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"/></svg>
            </button>
          </div>
        </div>
      `;
    })
    .join("");

  bindFallbackImages(itemsContainer);

  document.getElementById("summary-count").textContent = `${cart.total_items} quyển`;
  document.getElementById("summary-subtotal").textContent = formatVnd(cart.subtotal);

  const subtotal = Number(cart.subtotal || 0);
  const progress = Math.min(100, Math.round((subtotal / FREE_SHIPPING_THRESHOLD) * 100));
  document.getElementById("freeship-bar").style.width = `${progress}%`;
  const freeshipText = document.getElementById("freeship-text");
  if (subtotal >= FREE_SHIPPING_THRESHOLD) {
    freeshipText.innerHTML = `<span class="text-emerald-700">Đơn hàng đã đạt điều kiện Miễn phí vận chuyển toàn quốc!</span>`;
  } else {
    const remaining = FREE_SHIPPING_THRESHOLD - subtotal;
    freeshipText.innerHTML = `Mua thêm <span class="text-[#C92127] font-extrabold">${formatVnd(remaining)}</span> để được miễn phí vận chuyển.`;
  }

  const checkoutBtn = document.getElementById("btn-go-checkout");
  if (hasStockIssue) {
    checkoutBtn.classList.add("opacity-50", "pointer-events-none");
  } else {
    checkoutBtn.classList.remove("opacity-50", "pointer-events-none");
  }

  itemsContainer.querySelectorAll(".btn-qty").forEach((btn) => {
    btn.addEventListener("click", () => {
      const bookId = btn.dataset.bookId;
      const nextQty = Number(btn.dataset.current) + Number(btn.dataset.qtyStep);
      if (nextQty <= 0) {
        removeItem(bookId);
      } else {
        updateItemQty(bookId, nextQty);
      }
    });
  });

  itemsContainer.querySelectorAll(".input-qty").forEach((inp) => {
    inp.addEventListener("change", () => {
      const val = Math.max(1, Number(inp.value || 1));
      updateItemQty(inp.dataset.bookId, val);
    });
  });

  itemsContainer.querySelectorAll(".btn-remove").forEach((btn) => {
    btn.addEventListener("click", () => removeItem(btn.dataset.removeId));
  });

  refreshCartBadge();
}

async function loadCart() {
  try {
    const cart = await apiFetch("/api/v1/cart");
    renderCart(cart);
  } catch (err) {
    if (err.code === "CATALOG_UNAVAILABLE" && err.details) {
      showToast("Không lấy được giá hiện hành; tạm thời chưa thể đặt hàng", "error");
    }
    document.getElementById("cart-loading").textContent = err.message || "Không thể tải giỏ hàng.";
  }
}

async function updateItemQty(bookId, quantity) {
  try {
    const cart = await apiFetch(`/api/v1/cart/items/${encodeURIComponent(bookId)}`, {
      method: "PUT",
      body: JSON.stringify({ quantity }),
    });
    renderCart(cart);
  } catch (err) {
    showToast(err.message || "Không thể cập nhật số lượng", "error");
    loadCart();
  }
}

async function removeItem(bookId) {
  try {
    await apiFetch(`/api/v1/cart/items/${encodeURIComponent(bookId)}`, { method: "DELETE" });
    showToast("Đã xóa sản phẩm khỏi giỏ hàng");
    loadCart();
  } catch (err) {
    showToast(err.message || "Không thể xóa sản phẩm", "error");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;

  document.getElementById("btn-clear-cart").addEventListener("click", async () => {
    try {
      const cart = await apiFetch("/api/v1/cart");
      for (const item of cart.items || []) {
        await apiFetch(`/api/v1/cart/items/${encodeURIComponent(item.book_id)}`, { method: "DELETE" });
      }
      showToast("Đã làm trống giỏ hàng");
      loadCart();
    } catch (err) {
      showToast(err.message || "Không thể xóa giỏ hàng", "error");
    }
  });

  await loadCart();
});
