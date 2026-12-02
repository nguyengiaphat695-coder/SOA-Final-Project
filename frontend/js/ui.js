import { apiFetch, clearSession, getToken, getUser } from "./api.js";

export const FALLBACK_COVER =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="420" viewBox="0 0 300 420"><rect width="300" height="420" rx="12" fill="#991B1B"/><rect x="20" y="20" width="260" height="380" rx="8" fill="none" stroke="#FCA5A5" stroke-width="2"/><text x="150" y="205" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="22" font-weight="700" fill="#FFFFFF">BOOKSTORE3P</text><text x="150" y="235" text-anchor="middle" font-family="Segoe UI, sans-serif" font-size="13" fill="#FECACA">NHÀ SÁCH TRỰC TUYẾN</text></svg>'
  );

export function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function formatVnd(amount) {
  const num = Number(amount || 0);
  return `${num.toLocaleString("vi-VN")} ₫`;
}

export function formatDateTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

const ORDER_STATUS_META = {
  PENDING_PAYMENT: { label: "Chờ thanh toán VNPay", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  CONFIRMED: { label: "Đã xác nhận", cls: "bg-blue-100 text-blue-800 border-blue-200" },
  PROCESSING: { label: "Đang đóng gói", cls: "bg-indigo-100 text-indigo-800 border-indigo-200" },
  SHIPPING: { label: "Đang giao hàng", cls: "bg-cyan-100 text-cyan-800 border-cyan-200" },
  DELIVERED: { label: "Đã giao thành công", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  CANCELLED: { label: "Đã hủy", cls: "bg-rose-100 text-rose-800 border-rose-200" },
  RETURNING: { label: "Đang hoàn hàng", cls: "bg-orange-100 text-orange-800 border-orange-200" },
  RETURNED: { label: "Đã hoàn hàng", cls: "bg-orange-100 text-orange-800 border-orange-200" },
  CREATING: { label: "Đang tạo (nội bộ)", cls: "bg-gray-100 text-gray-700 border-gray-200" },
  FAILED: { label: "Tạo đơn thất bại", cls: "bg-gray-200 text-gray-700 border-gray-300" },
};

const PAYMENT_STATUS_META = {
  UNPAID: { label: "Chưa thanh toán", cls: "bg-gray-100 text-gray-700 border-gray-200" },
  PENDING: { label: "Đang chờ VNPay", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  COD_PENDING: { label: "Chờ thu hộ COD", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  PAID: { label: "Đã thanh toán", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  VOID: { label: "Không thu tiền", cls: "bg-gray-100 text-gray-600 border-gray-200" },
  REFUND_PENDING: { label: "Chờ hoàn tiền", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  REFUNDED: { label: "Đã hoàn tiền mô phỏng", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  COLLECTED: { label: "Đã thu hộ", cls: "bg-blue-100 text-blue-800 border-blue-200" },
  SETTLED: { label: "Đã đối soát COD", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  FAILED: { label: "Thanh toán lỗi", cls: "bg-rose-100 text-rose-800 border-rose-200" },
  CANCELLED: { label: "Đã hủy", cls: "bg-gray-100 text-gray-600 border-gray-200" },
};

const SHIPMENT_STATUS_META = {
  READY_TO_SHIP: { label: "Chờ lấy hàng", cls: "bg-slate-100 text-slate-800 border-slate-200" },
  PICKED_UP: { label: "Đã lấy hàng", cls: "bg-blue-100 text-blue-800 border-blue-200" },
  IN_TRANSIT: { label: "Đang trung chuyển", cls: "bg-indigo-100 text-indigo-800 border-indigo-200" },
  OUT_FOR_DELIVERY: { label: "Đang giao tới bạn", cls: "bg-cyan-100 text-cyan-800 border-cyan-200" },
  DELIVERED: { label: "Giao thành công", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  DELIVERY_FAILED: { label: "Giao thất bại", cls: "bg-orange-100 text-orange-800 border-orange-200" },
  RETURNING: { label: "Đang chuyển hoàn", cls: "bg-orange-100 text-orange-800 border-orange-200" },
  RETURNED: { label: "Cửa hàng đã nhận hàng hoàn", cls: "bg-orange-100 text-orange-800 border-orange-200" },
  CANCELLED: { label: "Đã hủy vận đơn", cls: "bg-rose-100 text-rose-800 border-rose-200" },
};

export function renderBadge(status, mapType = "order") {
  const dict =
    mapType === "payment"
      ? PAYMENT_STATUS_META
      : mapType === "shipment"
      ? SHIPMENT_STATUS_META
      : ORDER_STATUS_META;
  const meta = dict[status] || { label: status, cls: "bg-gray-100 text-gray-800 border-gray-200" };
  return `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${meta.cls}">${escapeHtml(meta.label)}</span>`;
}

export function showToast(message, type = "success") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "fixed bottom-5 right-5 z-50 flex flex-col gap-2 max-w-sm";
    document.body.appendChild(container);
  }
  const styles =
    type === "error"
      ? "bg-rose-700 text-white border-rose-800"
      : type === "warning"
      ? "bg-amber-600 text-white border-amber-700"
      : "bg-emerald-700 text-white border-emerald-800";

  const el = document.createElement("div");
  el.className = `toast-enter px-4 py-3 rounded-lg shadow-lg border text-sm font-medium flex items-center justify-between gap-3 ${styles}`;
  el.innerHTML = `<span>${escapeHtml(message)}</span><button type="button" class="text-white/80 hover:text-white font-bold">&times;</button>`;
  el.querySelector("button").addEventListener("click", () => el.remove());
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3600);
}

export async function refreshCartBadge() {
  const badge = document.getElementById("header-cart-count");
  if (!badge) return;
  if (!getToken()) {
    badge.textContent = "0";
    badge.classList.add("hidden");
    return;
  }
  try {
    const cart = await apiFetch("/api/v1/cart");
    const count = Number(cart.total_items || 0);
    badge.textContent = String(count);
    if (count > 0) {
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  } catch {
    badge.classList.add("hidden");
  }
}

export function initLayout(options = {}) {
  const headerMount = document.getElementById("app-header");
  const footerMount = document.getElementById("app-footer");
  const user = getUser();
  const initialQuery = options.searchQuery || new URLSearchParams(window.location.search).get("q") || "";

  if (headerMount) {
    const authLinks = user
      ? `
        <div class="flex items-center gap-3">
          ${
            user.role === "admin"
              ? `<a href="/admin.html" class="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-400 text-slate-900 font-bold text-xs hover:bg-amber-300 transition">
                  <span>Quản trị</span>
                </a>`
              : ""
          }
          <a href="/orders.html" class="flex flex-col items-center text-gray-700 hover:text-[#C92127] transition text-xs font-medium">
            <svg class="w-5 h-5 mb-0.5" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/></svg>
            <span class="hidden sm:inline">Đơn hàng</span>
          </a>
          <a href="/account.html" class="flex flex-col items-center text-gray-700 hover:text-[#C92127] transition text-xs font-medium">
            <svg class="w-5 h-5 mb-0.5" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/></svg>
            <span class="hidden sm:inline max-w-[100px] truncate">${escapeHtml(user.full_name)}</span>
          </a>
          <button id="btn-header-logout" type="button" class="text-xs font-semibold text-gray-500 hover:text-[#C92127] px-2 py-1 rounded border border-gray-200 hover:border-[#C92127] transition">
            Đăng xuất
          </button>
        </div>
      `
      : `
        <div class="flex items-center gap-2">
          <a href="/login.html" class="flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-semibold text-gray-700 hover:text-[#C92127] hover:bg-red-50 transition">
            <svg class="w-5 h-5" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"/></svg>
            <span>Đăng nhập / Đăng ký</span>
          </a>
        </div>
      `;

    headerMount.innerHTML = `
      <div class="bg-[#C92127] text-white text-xs py-1.5">
        <div class="max-w-7xl mx-auto px-4 flex flex-wrap items-center justify-between gap-2">
          <span class="font-medium">BookStore3P — Giao hàng toàn quốc • Miễn phí vận chuyển cho đơn từ 300.000 ₫</span>
          <div class="flex items-center gap-4">
            <a href="/orders.html" class="hover:underline">Tra cứu vận đơn</a>
            <span class="opacity-60">|</span>
            <span>Hỗ trợ VNPay &amp; COD</span>
          </div>
        </div>
      </div>
      <header class="bg-white shadow-sm sticky top-0 z-40 border-b border-gray-200">
        <div class="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center justify-between gap-4">
          <a href="/" class="flex items-center gap-2.5 shrink-0">
            <div class="w-10 h-10 rounded-xl bg-[#C92127] flex items-center justify-center text-white font-black text-lg shadow-sm">3P</div>
            <div>
              <div class="text-xl font-extrabold tracking-tight text-[#C92127] leading-none">BookStore3P</div>
              <div class="text-[11px] font-medium text-gray-500 mt-0.5">Nhà sách trực tuyến chính hãng</div>
            </div>
          </a>

          <form id="header-search-form" class="flex-1 max-w-2xl flex items-center">
            <div class="relative w-full flex">
              <input
                id="header-search-input"
                type="text"
                value="${escapeHtml(initialQuery)}"
                placeholder="Tìm kiếm tên sách, tác giả, mã ISBN..."
                class="w-full pl-4 pr-24 py-2.5 rounded-xl border-2 border-[#C92127] text-sm focus:outline-none focus:ring-2 focus:ring-red-200 bg-white"
              />
              <button
                type="submit"
                class="absolute right-1.5 top-1.5 bottom-1.5 px-4 rounded-lg bg-[#C92127] hover:bg-[#A61B20] text-white text-sm font-semibold flex items-center gap-1 transition"
              >
                <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-4.35-4.35m0 0A7.5 7.5 0 105.64 5.64a7.5 7.5 0 0011.01 11.01z"/></svg>
                <span class="hidden sm:inline">Tìm</span>
              </button>
            </div>
          </form>

          <div class="flex items-center gap-4 shrink-0">
            <a href="/cart.html" class="relative flex flex-col items-center text-gray-700 hover:text-[#C92127] transition text-xs font-medium">
              <svg class="w-6 h-6 mb-0.5" fill="none" stroke="currentColor" stroke-width="1.8" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z"/></svg>
              <span class="hidden sm:inline">Giỏ hàng</span>
              <span id="header-cart-count" class="hidden absolute -top-1.5 -right-2 bg-[#C92127] text-white text-[10px] font-bold px-1.5 py-0.5 rounded-full min-w-[18px] text-center leading-none">0</span>
            </a>
            ${authLinks}
          </div>
        </div>
      </header>
    `;

    const searchForm = document.getElementById("header-search-form");
    if (searchForm) {
      searchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const kw = document.getElementById("header-search-input").value.trim();
        if (typeof options.onSearch === "function") {
          options.onSearch(kw);
        } else {
          window.location.href = kw ? `/?q=${encodeURIComponent(kw)}` : "/";
        }
      });
    }

    const logoutBtn = document.getElementById("btn-header-logout");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", async () => {
        try {
          await apiFetch("/api/v1/auth/logout", { method: "POST" });
        } catch {
        }
        clearSession();
        window.location.href = "/login.html";
      });
    }
  }

  if (footerMount) {
    footerMount.innerHTML = `
      <footer class="bg-white border-t border-gray-200 mt-12">
        <div class="max-w-7xl mx-auto px-4 py-8 grid grid-cols-1 md:grid-cols-4 gap-6 text-sm text-gray-600">
          <div>
            <div class="text-lg font-extrabold text-[#C92127] mb-2">BookStore3P</div>
            <p class="text-xs leading-relaxed text-gray-500">
              Hệ thống nhà sách trực tuyến xây dựng trên kiến trúc Microservices, cung cấp sách bản quyền từ các nhà xuất bản uy tín tại Việt Nam.
            </p>
          </div>
          <div>
            <div class="font-bold text-gray-800 mb-2">Dịch vụ khách hàng</div>
            <ul class="space-y-1.5 text-xs">
              <li><a href="/" class="hover:text-[#C92127]">Danh mục sách mới</a></li>
              <li><a href="/cart.html" class="hover:text-[#C92127]">Giỏ hàng của tôi</a></li>
              <li><a href="/orders.html" class="hover:text-[#C92127]">Theo dõi đơn hàng &amp; Vận đơn</a></li>
              <li><a href="/account.html" class="hover:text-[#C92127]">Sổ địa chỉ giao hàng</a></li>
            </ul>
          </div>
          <div>
            <div class="font-bold text-gray-800 mb-2">Chính sách giao vận</div>
            <ul class="space-y-1.5 text-xs text-gray-500">
              <li>Nội thành TP.HCM &amp; Hà Nội: 18.000 ₫ (1–2 ngày)</li>
              <li>Tỉnh lân cận: 28.000 ₫ (2–3 ngày)</li>
              <li>Toàn quốc: 35.000 ₫ (3–5 ngày)</li>
              <li class="font-semibold text-[#C92127]">Miễn phí vận chuyển cho đơn từ 300.000 ₫</li>
            </ul>
          </div>
          <div>
            <div class="font-bold text-gray-800 mb-2">Thanh toán &amp; Tài liệu API</div>
            <ul class="space-y-1.5 text-xs">
              <li>Cổng thanh toán VNPay Sandbox &amp; COD</li>
              <li><a href="/docs/catalog" target="_blank" class="hover:text-[#C92127]">Swagger Catalog</a> • <a href="/docs/order" target="_blank" class="hover:text-[#C92127]">Order</a></li>
              <li><a href="/docs/payment" target="_blank" class="hover:text-[#C92127]">Swagger Payment</a> • <a href="/docs/shipping" target="_blank" class="hover:text-[#C92127]">Shipping</a></li>
            </ul>
          </div>
        </div>
        <div class="bg-gray-50 border-t border-gray-200 py-3 text-center text-xs text-gray-500">
          BookStore3P — Đồ án Kiến trúc Hướng Dịch vụ (SOA) • Microservices + FastAPI + PostgreSQL + Docker
        </div>
      </footer>
    `;
  }

  refreshCartBadge();
}

export function bindFallbackImages(root = document) {
  root.querySelectorAll("img[data-fallback]").forEach((img) => {
    img.addEventListener(
      "error",
      () => {
        if (img.src !== FALLBACK_COVER) {
          img.src = FALLBACK_COVER;
        }
      },
      { once: true }
    );
  });
}

// Maps the Catalog API book shape (API_SPECIFICATION 2.2) to the fields the existing templates use.
export function normalizeBook(raw) {
  if (!raw) return raw;
  const detail = raw.book ? raw : null;
  const b = detail ? { ...raw.book } : { ...raw };
  const authors = detail ? (detail.authors || []).map((a) => a.display_name) : b.authors || [];
  const translators = detail ? (detail.translators || []).map((a) => a.display_name) : [];
  return {
    ...b,
    author: authors.join(", ") || b.author_text || b.author || "",
    translator: translators.join(", "),
    _authors: detail ? detail.authors || [] : [],
    _translators: detail ? detail.translators || [] : [],
    isbn: b.isbn13 || b.isbn,
    stock_quantity: detail ? detail.available : b.available ?? b.stock_quantity,
    category_id: b.category ? b.category.id : b.category_id,
    category_name: b.category ? b.category.name : b.category_name,
    publisher_id: b.publisher ? b.publisher.id : b.publisher_id,
    publisher_name: b.publisher ? b.publisher.name : b.publisher_name,
  };
}

export function renderBookCard(rawBook, compact = false) {
  const book = normalizeBook(rawBook);
  const hasDiscount = Number(book.discount_percent || 0) > 0 && Number(book.original_price) > Number(book.sale_price);
  const outOfStock = !book.is_active || Number(book.stock_quantity || 0) <= 0;
  return `
    <div class="book-card bg-white rounded-2xl border border-gray-200 overflow-hidden flex flex-col justify-between">
      <a href="/book.html?id=${encodeURIComponent(book.id)}" class="block relative bg-gray-50 p-3 aspect-[3/4] flex items-center justify-center overflow-hidden">
        ${
          hasDiscount
            ? `<span class="absolute top-2.5 left-2.5 px-2 py-0.5 rounded-md bg-[#C92127] text-white text-[11px] font-extrabold shadow-sm">-${book.discount_percent}%</span>`
            : ""
        }
        ${
          outOfStock
            ? `<span class="absolute bottom-2.5 right-2.5 px-2 py-0.5 rounded-md bg-gray-800/85 text-white text-[10px] font-bold">Hết hàng</span>`
            : ""
        }
        <img src="${escapeHtml(book.cover_url || FALLBACK_COVER)}" alt="${escapeHtml(book.title)}" data-fallback="1" class="w-full h-full object-contain rounded-lg" />
      </a>
      <div class="p-3 flex-1 flex flex-col justify-between gap-2">
        <div>
          <a href="/book.html?id=${encodeURIComponent(book.id)}" class="text-sm font-bold text-gray-900 hover:text-[#C92127] line-clamp-2 leading-snug">
            ${escapeHtml(book.title)}
          </a>
          ${
            compact
              ? ""
              : `<div class="text-xs text-gray-500 truncate mt-1">${escapeHtml(book.author)}</div>`
          }
        </div>
        <div class="space-y-2">
          <div class="flex flex-wrap items-baseline gap-1.5">
            <span class="text-base font-extrabold text-[#C92127]">${formatVnd(book.sale_price)}</span>
            ${
              hasDiscount
                ? `<span class="text-xs text-gray-400 line-through">${formatVnd(book.original_price)}</span>`
                : ""
            }
          </div>
          ${
            compact
              ? ""
              : `<button type="button" data-quick-add="${escapeHtml(book.id)}" ${
                  outOfStock ? "disabled" : ""
                } class="btn-quick-add w-full py-2 rounded-xl text-xs font-bold border border-[#C92127] text-[#C92127] hover:bg-[#C92127] hover:text-white disabled:border-gray-200 disabled:text-gray-400 disabled:hover:bg-transparent transition">
                  ${outOfStock ? "Tạm hết hàng" : "Thêm vào giỏ"}
                </button>`
          }
        </div>
      </div>
    </div>
  `;
}

export function renderPagination(container, page, totalPages, onPageChange) {
  if (!container) return;
  if (!totalPages || totalPages <= 1) {
    container.innerHTML = "";
    return;
  }
  const items = [];
  const createBtn = (label, targetPage, active = false, disabled = false) =>
    `<button type="button" data-page="${targetPage}" ${disabled ? "disabled" : ""} class="px-3 py-1.5 rounded-xl text-xs font-bold border transition ${
      active
        ? "bg-[#C92127] text-white border-[#C92127]"
        : disabled
        ? "bg-gray-100 text-gray-400 border-gray-200 cursor-not-allowed"
        : "bg-white text-gray-700 border-gray-300 hover:border-[#C92127] hover:text-[#C92127]"
    }">${label}</button>`;

  items.push(createBtn("&laquo;", Math.max(1, page - 1), false, page <= 1));
  const start = Math.max(1, page - 2);
  const end = Math.min(totalPages, page + 2);
  for (let p = start; p <= end; p += 1) {
    items.push(createBtn(String(p), p, p === page, false));
  }
  items.push(createBtn("&raquo;", Math.min(totalPages, page + 1), false, page >= totalPages));

  container.innerHTML = items.join("");
  container.querySelectorAll("button[data-page]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.disabled) return;
      onPageChange(Number(btn.dataset.page));
    });
  });
}

export function renderTrackingTimeline(events) {
  if (!events || events.length === 0) {
    return `<div class="text-xs text-gray-500">Chưa có sự kiện vận chuyển nào được ghi nhận.</div>`;
  }
  const sorted = [...events].reverse().sort((a, b) => new Date(b.created_at || b.at) - new Date(a.created_at || a.at));
  return `
    <div class="relative space-y-4 pl-7 timeline-line">
      ${sorted
        .map(
          (ev, idx) => `
          <div class="relative">
            <span class="absolute -left-7 top-1 w-5 h-5 rounded-full flex items-center justify-center ${
              idx === 0 ? "bg-[#C92127] ring-4 ring-red-100" : "bg-gray-300"
            }">
              <span class="w-2 h-2 rounded-full bg-white"></span>
            </span>
            <div class="bg-white rounded-xl p-3 border ${idx === 0 ? "border-red-200" : "border-gray-200"}">
              <div class="flex flex-wrap items-center justify-between gap-2">
                ${renderBadge(ev.status, "shipment")}
                <span class="text-[11px] text-gray-500 font-medium">${formatDateTime(ev.created_at || ev.at)}</span>
              </div>
              ${ev.location ? `<div class="text-xs font-bold text-gray-900 mt-1.5">${escapeHtml(ev.location)}</div>` : ""}
              <div class="text-xs text-gray-600 mt-0.5">${escapeHtml(ev.public_description || ev.description)}${ev.delivery_attempt_no ? ` (lần ${ev.delivery_attempt_no})` : ""}</div>
            </div>
          </div>
        `
        )
        .join("")}
    </div>
  `;
}
