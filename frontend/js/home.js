import { apiFetch, getToken, sessionReady } from "./api.js";
import {
  bindFallbackImages,
  escapeHtml,
  initLayout,
  refreshCartBadge,
  renderBookCard,
  renderPagination,
  showToast,
} from "./ui.js";

const params = new URLSearchParams(window.location.search);
const state = {
  q: params.get("q") || "",
  category_id: params.get("category_id") || "",
  publisher_id: params.get("publisher_id") || "",
  min_price: params.get("min_price") || "",
  max_price: params.get("max_price") || "",
  featured: params.get("featured") === "true",
  in_stock: params.get("in_stock") === "true",
  sort: params.get("sort") || "newest",
  page: Math.max(1, Number(params.get("page") || 1)),
  page_size: 12,
};

let categories = [];
let publishers = [];
let catalogRequest = 0;

function syncInputsFromState() {
  document.getElementById("filter-q").value = state.q;
  document.getElementById("filter-category").value = state.category_id;
  document.getElementById("filter-publisher").value = state.publisher_id;
  document.getElementById("filter-min-price").value = state.min_price;
  document.getElementById("filter-max-price").value = state.max_price;
  document.getElementById("filter-featured").checked = state.featured;
  document.getElementById("filter-sort").value = state.sort;
  const inStockBox = document.getElementById("filter-in-stock");
  if (inStockBox) inStockBox.checked = state.in_stock;
  const headerSearch = document.getElementById("header-search-input");
  if (headerSearch) headerSearch.value = state.q;
}

function renderCategoryPills() {
  const mount = document.getElementById("category-pills");
  if (!mount) return;
  const allBtn = `
    <button type="button" data-cat="" class="cat-pill px-4 py-1.5 rounded-full text-xs font-bold border transition ${
      !state.category_id
        ? "bg-[#C92127] text-white border-[#C92127]"
        : "bg-gray-50 text-gray-700 border-gray-200 hover:border-[#C92127] hover:text-[#C92127]"
    }">Tất cả sách</button>
  `;
  const catBtns = categories
    .map(
      (cat) => `
      <button type="button" data-cat="${escapeHtml(cat.id)}" class="cat-pill px-4 py-1.5 rounded-full text-xs font-bold border transition ${
        state.category_id === cat.id
          ? "bg-[#C92127] text-white border-[#C92127]"
          : "bg-gray-50 text-gray-700 border-gray-200 hover:border-[#C92127] hover:text-[#C92127]"
      }">${escapeHtml(cat.name)}</button>
    `
    )
    .join("");
  mount.innerHTML = allBtn + catBtns;

  mount.querySelectorAll(".cat-pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.category_id = btn.dataset.cat;
      state.page = 1;
      syncInputsFromState();
      renderCategoryPills();
      loadBooks();
    });
  });
}

function renderActiveFilters() {
  const container = document.getElementById("active-filters");
  if (!container) return;
  const chips = [];
  if (state.q) chips.push({ key: "q", label: `Từ khóa: "${state.q}"` });
  if (state.category_id) {
    const c = categories.find((x) => x.id === state.category_id);
    chips.push({ key: "category_id", label: `Thể loại: ${c ? c.name : state.category_id}` });
  }
  if (state.publisher_id) {
    const p = publishers.find((x) => x.id === state.publisher_id);
    chips.push({ key: "publisher_id", label: `NXB: ${p ? p.name : state.publisher_id}` });
  }
  if (state.min_price) chips.push({ key: "min_price", label: `Giá từ: ${Number(state.min_price).toLocaleString("vi-VN")} ₫` });
  if (state.max_price) chips.push({ key: "max_price", label: `Giá đến: ${Number(state.max_price).toLocaleString("vi-VN")} ₫` });
  if (state.featured) chips.push({ key: "featured", label: "Chỉ sách nổi bật" });

  if (chips.length === 0) {
    container.classList.add("hidden");
    container.classList.remove("flex");
    container.innerHTML = "";
    return;
  }

  container.classList.remove("hidden");
  container.classList.add("flex");
  container.innerHTML = chips
    .map(
      (chip) => `
      <span class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-50 text-[#C92127] border border-red-200 text-xs font-semibold">
        <span>${escapeHtml(chip.label)}</span>
        <button type="button" data-clear-key="${chip.key}" class="font-bold hover:text-black">&times;</button>
      </span>
    `
    )
    .join("");

  container.querySelectorAll("button[data-clear-key]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const k = btn.dataset.clearKey;
      if (k === "featured") state.featured = false;
      else state[k] = "";
      state.page = 1;
      syncInputsFromState();
      renderCategoryPills();
      loadBooks();
    });
  });
}

function bindQuickAddButtons(root) {
  root.querySelectorAll(".btn-quick-add").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!getToken()) {
        const nextUrl = encodeURIComponent(window.location.pathname + window.location.search);
        window.location.href = `/login.html?next=${nextUrl}`;
        return;
      }
      const bookId = btn.dataset.quickAdd;
      btn.disabled = true;
      const oldText = btn.textContent;
      btn.textContent = "Đang thêm...";
      try {
        await apiFetch("/api/v1/cart/items", {
          method: "POST",
          body: JSON.stringify({ book_id: bookId, quantity: 1 }),
        });
        await refreshCartBadge();
        showToast("Đã thêm sách vào giỏ hàng");
      } catch (err) {
        showToast(err.message || "Không thể thêm vào giỏ hàng", "error");
      } finally {
        btn.disabled = false;
        btn.textContent = oldText;
      }
    });
  });
}

async function loadMetadata() {
  try {
    const [cats, pubs] = await Promise.all([
      apiFetch("/api/v1/categories"),
      apiFetch("/api/v1/publishers"),
    ]);
    categories = cats;
    publishers = pubs;

    const catSelect = document.getElementById("filter-category");
    catSelect.innerHTML =
      `<option value="">Tất cả thể loại</option>` +
      categories.map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`).join("");

    const pubSelect = document.getElementById("filter-publisher");
    pubSelect.innerHTML =
      `<option value="">Tất cả NXB</option>` +
      publishers.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join("");

    syncInputsFromState();
    renderCategoryPills();
  } catch (err) {
    showToast(err.message || "Không thể tải danh mục và nhà xuất bản", "error");
  }
}

async function bindHomeShelf() {
  const grid = document.getElementById("featured-grid");
  const buttons = [...document.querySelectorAll("[data-shelf]")];
  const browse = document.getElementById("btn-view-featured");
  let selected = "featured";
  let source;
  let rated;

  async function select(name) {
    selected = name;
    buttons.forEach((button) => button.setAttribute("aria-pressed", String(button.dataset.shelf === name)));
    grid.innerHTML = '<p class="col-span-full text-sm">Đang tải sách…</p>';
    try {
      if (name === "rating") {
        rated ||= (await apiFetch("/api/v1/books?sort=rating&size=6")).items.filter((book) => book.rating_count > 0);
      } else {
        source ||= await apiFetch("/api/v1/books/home");
      }
      if (selected !== name) return;
      const items = name === "rating" ? rated : source[name].slice(0, 6);
      grid.innerHTML = items.map((book) => renderBookCard(book, true)).join("")
        || '<p class="col-span-full text-sm text-gray-600">Chưa có sách trong mục này.</p>';
      bindFallbackImages(grid);
    } catch (err) {
      if (selected === name) grid.textContent = err.message || "Chưa tải được sách.";
    }
  }
  buttons.forEach((button) => button.addEventListener("click", () => select(button.dataset.shelf)));
  browse.addEventListener("click", () => {
    state.featured = selected === "featured";
    state.sort = selected === "bestsellers" ? "bestseller" : selected === "rating" ? "rating" : "newest";
    state.page = 1;
    syncInputsFromState();
    loadBooks();
    document.getElementById("catalog-section").scrollIntoView();
  });
  await select(selected);
}

async function loadBooks() {
  const request = ++catalogRequest;
  const grid = document.getElementById("books-grid");
  const countEl = document.getElementById("books-count");
  const pagEl = document.getElementById("pagination");
  grid.innerHTML = `<div class="col-span-full bg-white rounded-2xl p-10 text-center text-sm text-gray-500 border border-gray-200">Đang tải danh sách sách...</div>`;

  const qs = new URLSearchParams();
  if (state.q) qs.set("q", state.q);
  if (state.category_id) qs.set("category_id", state.category_id);
  if (state.publisher_id) qs.set("publisher_id", state.publisher_id);
  if (state.min_price !== "") qs.set("min_price", state.min_price);
  if (state.max_price !== "") qs.set("max_price", state.max_price);
  if (state.featured) qs.set("featured", "true");
  if (state.in_stock) qs.set("in_stock", "true");
  qs.set("sort", state.sort);
  qs.set("page", String(state.page));
  qs.set("page_size", String(state.page_size));

  const displayUrl = new URL(window.location.href);
  displayUrl.search = qs.toString();
  window.history.replaceState({}, "", displayUrl.toString());

  // API names (API_SPECIFICATION 2.2); the page keeps its own names in the address bar
  const api = new URLSearchParams();
  if (state.q) api.set("q", state.q);
  if (state.category_id) api.set("category", state.category_id);
  if (state.publisher_id) api.set("publisher", state.publisher_id);
  if (state.min_price !== "") api.set("price_min", state.min_price);
  if (state.max_price !== "") api.set("price_max", state.max_price);
  if (state.featured) api.set("featured", "true");
  if (state.in_stock) api.set("in_stock", "true");
  api.set("sort", state.sort);
  api.set("page", String(state.page));
  api.set("size", String(state.page_size));

  renderActiveFilters();

  try {
    const data = await apiFetch(`/api/v1/books?${api.toString()}`);
    if (request !== catalogRequest) return;
    countEl.textContent = `Hiển thị ${data.items.length} / ${data.total} tựa sách`;
    if (!data.items || data.items.length === 0) {
      grid.innerHTML = `
        <div class="col-span-full bg-white rounded-2xl p-10 text-center border border-gray-200 space-y-3">
          <div class="text-base font-bold text-gray-800">Không tìm thấy cuốn sách phù hợp</div>
          <p class="text-xs text-gray-500">Thử thay đổi từ khóa hoặc xóa bớt tiêu chí lọc.</p>
          <button id="btn-empty-reset" type="button" class="px-4 py-2 rounded-xl bg-[#C92127] text-white text-xs font-bold">Xem tất cả sách</button>
        </div>
      `;
      document.getElementById("btn-empty-reset")?.addEventListener("click", resetFilters);
      pagEl.innerHTML = "";
      return;
    }

    grid.innerHTML = data.items.map((book) => renderBookCard(book, false)).join("");
    bindFallbackImages(grid);
    bindQuickAddButtons(grid);
    renderPagination(pagEl, data.page, Math.max(1, Math.ceil(data.total / data.size)), (nextPage) => {
      state.page = nextPage;
      loadBooks();
      document.getElementById("catalog-section")?.scrollIntoView({ behavior: "smooth" });
    });
  } catch (err) {
    if (request !== catalogRequest) return;
    countEl.textContent = "Lỗi tải dữ liệu";
    grid.innerHTML = `<div class="col-span-full bg-rose-50 text-rose-700 p-6 rounded-2xl border border-rose-200 text-sm">${escapeHtml(err.message || "Không thể kết nối Catalog Service")}</div>`;
    pagEl.innerHTML = "";
  }
}

function resetFilters() {
  state.q = "";
  state.category_id = "";
  state.publisher_id = "";
  state.min_price = "";
  state.max_price = "";
  state.featured = false;
  state.sort = "newest";
  state.page = 1;
  syncInputsFromState();
  renderCategoryPills();
  loadBooks();
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout({
    searchQuery: state.q,
    onSearch: (kw) => {
      state.q = kw;
      state.page = 1;
      syncInputsFromState();
      loadBooks();
      document.getElementById("catalog-section")?.scrollIntoView({ behavior: "smooth" });
    },
  });

  document.getElementById("filter-form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.q = document.getElementById("filter-q").value.trim();
    state.category_id = document.getElementById("filter-category").value;
    state.publisher_id = document.getElementById("filter-publisher").value;
    state.min_price = document.getElementById("filter-min-price").value.trim();
    state.max_price = document.getElementById("filter-max-price").value.trim();
    state.featured = document.getElementById("filter-featured").checked;
    state.in_stock = document.getElementById("filter-in-stock").checked;
    state.page = 1;
    syncInputsFromState();
    renderCategoryPills();
    loadBooks();
  });

  document.getElementById("filter-sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    state.page = 1;
    loadBooks();
  });

  document.getElementById("btn-reset-filters").addEventListener("click", resetFilters);

  document.querySelectorAll(".price-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [minP, maxP] = btn.dataset.priceRange.split("-");
      state.min_price = minP || "";
      state.max_price = maxP || "";
      state.page = 1;
      syncInputsFromState();
      loadBooks();
    });
  });

  await loadMetadata();
  await Promise.all([bindHomeShelf(), loadBooks()]);
});
