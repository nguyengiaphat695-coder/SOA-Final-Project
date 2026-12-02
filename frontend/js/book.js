import { apiFetch, getToken, sessionReady } from "./api.js";
import { initBookReviews } from "./reviews.js?v=order-review-1";
import {
  bindFallbackImages,
  escapeHtml,
  formatVnd,
  initLayout,
  normalizeBook,
  refreshCartBadge,
  renderBookCard,
  showToast,
  showMissingCover,
} from "./ui.js";

let currentBook = null;

function clampQty() {
  const input = document.getElementById("qty-input");
  const maxStock = currentBook ? Math.max(1, Number(currentBook.stock_quantity || 1)) : 1;
  let val = Number(input.value || 1);
  if (Number.isNaN(val) || val < 1) val = 1;
  if (val > maxStock) val = maxStock;
  input.value = String(val);
  return val;
}

async function calculateShippingPreview() {
  if (!currentBook) return;
  const province = document.getElementById("ship-province-input").value.trim();
  const preview = document.getElementById("shipping-preview");
  if (!province) {
    preview.textContent = "Vui lòng nhập tỉnh/thành phố để tính phí.";
    return;
  }
  const qty = clampQty();
  const subtotal = Number(currentBook.sale_price) * qty;
  preview.textContent = "Đang tính cước vận chuyển...";
  try {
    // S3 display estimate (34 current provinces); the official fee is recomputed at checkout after any voucher.
    const qs = new URLSearchParams({ province, item_count: String(qty), subtotal_after_discount: String(subtotal) });
    const res = await apiFetch(`/api/v1/shipping/quote?${qs.toString()}`);
    const feeText = res.free_shipping
      ? `<span class="text-emerald-700 font-extrabold">Miễn phí (0 ₫)</span>`
      : `<span class="text-[#C92127] font-extrabold">${formatVnd(res.fee)}</span>`;
    preview.innerHTML = `Khu vực: <strong>${escapeHtml(res.zone)}</strong> &bull; Phí ship: ${feeText} &bull; Dự kiến nhận hàng: <strong>${res.eta_days.min} – ${res.eta_days.max} ngày</strong>`;
  } catch (err) {
    preview.textContent = err.message || "Không thể ước tính phí vận chuyển";
  }
}

async function handleAddCart(goCheckout = false) {
  if (!currentBook) return;
  if (!getToken()) {
    const nextUrl = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.href = `/login.html?next=${nextUrl}`;
    return;
  }
  const quantity = clampQty();
  const addBtn = document.getElementById("btn-add-cart");
  const buyBtn = document.getElementById("btn-buy-now");
  addBtn.disabled = true;
  buyBtn.disabled = true;
  try {
    await apiFetch("/api/v1/cart/items", {
      method: "POST",
      body: JSON.stringify({ book_id: currentBook.id, quantity }),
    });
    await refreshCartBadge();
    if (goCheckout) {
      window.location.href = "/checkout.html";
      return;
    }
    showToast(`Đã thêm ${quantity} quyển "${currentBook.title}" vào giỏ hàng`);
  } catch (err) {
    showToast(err.message || "Không thể thêm sách vào giỏ hàng", "error");
  } finally {
    const disabled = !currentBook.is_active || Number(currentBook.stock_quantity) <= 0;
    addBtn.disabled = disabled;
    buyBtn.disabled = disabled;
  }
}

async function loadRelatedBooks(categoryId, currentId) {
  const section = document.getElementById("related-section");
  const grid = document.getElementById("related-books");
  try {
    const data = await apiFetch(`/api/v1/books?category=${encodeURIComponent(categoryId)}&page=1&size=6`);
    const related = (data.items || []).filter((b) => b.id !== currentId).slice(0, 5);
    if (related.length === 0) return;
    section.classList.remove("hidden");
    grid.innerHTML = related.map((b) => renderBookCard(b, true)).join("");
    bindFallbackImages(grid);
  } catch {
  }
}

function renderBookDetail(book) {
  currentBook = book;
  document.title = `${book.title} — BookStore3P`;

  document.getElementById("book-breadcrumb").innerHTML = `
    <a href="/" class="hover:text-[#C92127] font-medium">Trang chủ</a>
    <span>/</span>
    <a href="/?category_id=${encodeURIComponent(book.category_id)}" class="hover:text-[#C92127] font-medium">${escapeHtml(book.category_name)}</a>
    <span>/</span>
    <span class="text-gray-800 font-semibold truncate max-w-xs">${escapeHtml(book.title)}</span>
  `;

  const coverImg = document.getElementById("detail-cover");
  coverImg.alt = book.title;
  if (book.cover_url) {
    coverImg.addEventListener("error", () => showMissingCover(coverImg, true), { once: true });
    coverImg.src = book.cover_url;
    if (book.cover_url.startsWith("https://covers.openlibrary.org/")) {
      const credit = document.getElementById("detail-cover-credit");
      const link = document.createElement("a");
      link.href = `https://openlibrary.org/isbn/${encodeURIComponent(book.isbn)}`;
      link.rel = "noreferrer";
      link.className = "underline";
      link.textContent = "Bìa từ Open Library";
      credit.append(link);
      credit.classList.remove("hidden");
    }
  } else {
    showMissingCover(coverImg);
  }
  bindFallbackImages(document);

  const discountBadge = document.getElementById("detail-discount-badge");
  const origPriceEl = document.getElementById("detail-original-price");
  const savingEl = document.getElementById("detail-saving");
  if (Number(book.discount_percent) > 0 && Number(book.original_price) > Number(book.sale_price)) {
    discountBadge.textContent = `-${book.discount_percent}%`;
    discountBadge.classList.remove("hidden");
    origPriceEl.textContent = formatVnd(book.original_price);
    origPriceEl.classList.remove("hidden");
    savingEl.textContent = `Tiết kiệm ${formatVnd(Number(book.original_price) - Number(book.sale_price))}`;
    savingEl.classList.remove("hidden");
  }

  document.getElementById("detail-category").textContent = book.category_name;
  if (book.is_featured) {
    document.getElementById("detail-featured-badge").classList.remove("hidden");
  }

  const stockBadge = document.getElementById("detail-stock-badge");
  const stockText = document.getElementById("detail-stock-text");
  const outOfStock = !book.is_active || Number(book.stock_quantity) <= 0;
  if (!book.is_active) {
    stockBadge.textContent = "Ngừng kinh doanh";
    stockBadge.className = "px-3 py-1 rounded-full text-xs font-bold bg-gray-200 text-gray-700";
    stockText.textContent = "Sản phẩm tạm ngừng bán";
  } else if (Number(book.stock_quantity) <= 0) {
    stockBadge.textContent = "Tạm hết hàng";
    stockBadge.className = "px-3 py-1 rounded-full text-xs font-bold bg-rose-100 text-rose-800";
    stockText.textContent = "0 quyển khả dụng";
  } else {
    stockBadge.textContent = `Còn hàng (${book.stock_quantity} quyển)`;
    stockBadge.className = "px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800";
    stockText.textContent = `Sẵn sàng giao (${book.stock_quantity} quyển tại kho)`;
  }

  document.getElementById("detail-title").textContent = book.title;
  document.getElementById("detail-author").textContent = book.author;
  document.getElementById("detail-publisher").textContent = book.publisher_name;
  document.getElementById("detail-isbn").textContent = book.isbn;
  document.getElementById("detail-year").textContent = String(book.publish_year);
  document.getElementById("detail-sale-price").textContent = formatVnd(book.sale_price);

  const qtyInput = document.getElementById("qty-input");
  qtyInput.max = String(Math.max(1, Number(book.stock_quantity || 1)));

  const addBtn = document.getElementById("btn-add-cart");
  const buyBtn = document.getElementById("btn-buy-now");
  addBtn.disabled = outOfStock;
  buyBtn.disabled = outOfStock;
  if (outOfStock) {
    addBtn.classList.add("opacity-50", "cursor-not-allowed");
    buyBtn.classList.add("opacity-50", "cursor-not-allowed");
  }
  if (!book.is_active) {
    // BR-CAT-11: an INACTIVE book keeps its page (old orders link to it) but cannot be bought
    addBtn.classList.add("hidden");
    buyBtn.classList.add("hidden");
  }

  document.getElementById("book-description").textContent =
    book.description || "Chưa có bài giới thiệu cho ấn bản này.";

  const specs = [
    ["Mã ISBN", book.isbn],
    ["Tác giả", book.author],
    ...(book.translator ? [["Người dịch", book.translator]] : []),
    ["Thể loại", book.category_name],
    ["Nhà xuất bản", book.publisher_name],
    ["Năm xuất bản", String(book.publish_year)],
    ["Số trang", `${book.pages} trang`],
    ["Trọng lượng tính phí (demo)", `${book.weight_grams} gram`],
    ["Giá bìa", formatVnd(book.original_price)],
  ];
  document.getElementById("book-specs").innerHTML = specs
    .map(
      ([label, value]) => `
      <tr>
        <td class="py-2.5 text-gray-500 w-40">${escapeHtml(label)}</td>
        <td class="py-2.5 font-semibold text-gray-900">${escapeHtml(value)}</td>
      </tr>
    `
    )
    .join("");

  document.getElementById("book-loading").classList.add("hidden");
  document.getElementById("book-detail").classList.remove("hidden");

  calculateShippingPreview();
  loadRelatedBooks(book.category_id, book.id);
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  const bookId = new URLSearchParams(window.location.search).get("id");
  const loadingEl = document.getElementById("book-loading");
  const errorEl = document.getElementById("book-error");

  if (!bookId) {
    loadingEl.classList.add("hidden");
    errorEl.classList.remove("hidden");
    return;
  }

  document.getElementById("qty-minus").addEventListener("click", () => {
    const input = document.getElementById("qty-input");
    input.value = String(Math.max(1, Number(input.value || 1) - 1));
    clampQty();
    calculateShippingPreview();
  });
  document.getElementById("qty-plus").addEventListener("click", () => {
    const input = document.getElementById("qty-input");
    input.value = String(Number(input.value || 1) + 1);
    clampQty();
    calculateShippingPreview();
  });
  document.getElementById("qty-input").addEventListener("change", () => {
    clampQty();
    calculateShippingPreview();
  });

  document.getElementById("btn-calc-ship").addEventListener("click", calculateShippingPreview);
  document.getElementById("btn-add-cart").addEventListener("click", () => handleAddCart(false));
  document.getElementById("btn-buy-now").addEventListener("click", () => handleAddCart(true));

  try {
    const book = normalizeBook(await apiFetch(`/api/v1/books/${encodeURIComponent(bookId)}`));
    renderBookDetail(book);
    initBookReviews(book);
  } catch (err) {
    loadingEl.classList.add("hidden");
    errorEl.classList.remove("hidden");
    document.getElementById("book-error-msg").textContent = err.message || "Không thể tải thông tin sách.";
  }
});
