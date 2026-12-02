import { apiFetch, getUser } from "./api.js";
import { escapeHtml, formatDateTime } from "./ui.js";

function pageControls(container, { page, has_more }, load) {
  container.replaceChildren();
  for (const [number, label, available] of [[page - 1, "Trang trước", page > 1], [page + 1, "Trang sau", has_more]]) {
    if (!available) continue;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "text-sm underline";
    button.textContent = label;
    button.addEventListener("click", () => load(number));
    container.append(button);
  }
}

function reviewText(review) {
  return `<div class="text-sm font-semibold">${escapeHtml(review.reviewer_display_name)}
    <span class="text-amber-700">${review.rating}/5 sao</span>
    ${review.verified_purchase ? '<span class="text-emerald-700">Đã mua hàng</span>' : ""}</div>
    <div class="text-xs text-gray-600">${escapeHtml(formatDateTime(review.created_at))}
    ${review.edited_at ? " · Đã chỉnh sửa" : ""}</div>
    <p class="text-sm whitespace-pre-wrap break-words">${escapeHtml(review.comment || "")}</p>`;
}

const reviewEndpoint = (bookId) => `/api/v1/books/${encodeURIComponent(bookId)}/reviews`;

export async function loadMyReview(bookId) {
  const { review } = await apiFetch(`${reviewEndpoint(bookId)}/me`);
  return review;
}

function bindCustomerReviewForm(bookId, form, feedback, { onLoaded, onChanged } = {}) {
  form.innerHTML = `
    <label class="block text-sm">Số sao
      <select name="rating" required class="border rounded-lg p-2">
        <option value="5">5 sao</option><option value="4">4 sao</option><option value="3">3 sao</option>
        <option value="2">2 sao</option><option value="1">1 sao</option>
      </select>
    </label>
    <label class="block text-sm">Nhận xét (tùy chọn)
      <textarea name="comment" maxlength="1000" rows="3" class="block w-full border rounded-lg p-2"></textarea>
    </label>
    <p id="my-review-state" class="text-sm text-gray-600"></p>
    <button type="submit" class="bg-[#C92127] text-white rounded-lg px-4 py-2 font-bold">Đăng đánh giá</button>
    <button type="button" id="delete-review" class="hidden border rounded-lg px-4 py-2">Xóa đánh giá</button>`;
  const submit = form.querySelector('[type="submit"]');
  const remove = form.querySelector("#delete-review");
  let mine = null;

  function renderMine(review) {
    mine = review;
    form.elements.rating.value = String(mine?.rating || 5);
    form.elements.comment.value = mine?.comment || "";
    submit.textContent = mine ? "Lưu chỉnh sửa" : "Đăng đánh giá";
    remove.classList.toggle("hidden", mine?.status !== "VISIBLE");
    form.querySelector("#my-review-state").textContent = mine?.status === "HIDDEN"
      ? "Quản trị viên đã ẩn đánh giá này. Bạn vẫn có thể sửa nội dung."
      : "";
    form.classList.remove("hidden");
  }

  async function loadMine() {
    renderMine(await loadMyReview(bookId));
    onLoaded?.(mine);
  }

  async function submitChange(method) {
    submit.disabled = remove.disabled = true;
    try {
      const url = mine ? `/api/v1/reviews/${encodeURIComponent(mine.id)}` : reviewEndpoint(bookId);
      const payload = { rating: Number(form.elements.rating.value), comment: form.elements.comment.value || null };
      const review = await apiFetch(url, { method, body: method === "DELETE" ? undefined : JSON.stringify(payload) });
      renderMine(review);
      feedback.textContent = method === "DELETE" ? "Đã xóa đánh giá." : "Đã lưu đánh giá.";
      onChanged?.(mine);
    } catch (err) {
      feedback.textContent = err.message;
      if (err.code === "REVIEW_EXISTS") loadMine().catch(() => {});
    } finally {
      submit.disabled = remove.disabled = false;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!submit.disabled) submitChange(mine ? "PUT" : "POST");
  });
  remove.addEventListener("click", () => {
    if (window.confirm("Xóa đánh giá của bạn?")) submitChange("DELETE");
  });
  loadMine().catch((err) => { feedback.textContent = err.message; });
  return () => submit.disabled;
}

export function openOrderReview(bookId, title, updateStatus) {
  const dialog = document.createElement("dialog");
  dialog.className = "bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl space-y-4";
  dialog.setAttribute("aria-labelledby", "order-review-title");
  dialog.innerHTML = `
    <h3 id="order-review-title" class="text-base font-extrabold"></h3>
    <form class="hidden space-y-3 border-t pt-4"></form>
    <p class="text-sm" role="status">Đang tải đánh giá…</p>
    <button type="button" class="border rounded-lg px-4 py-2 text-sm">Đóng</button>`;
  dialog.querySelector("h3").textContent = title;
  const feedback = dialog.querySelector('[role="status"]');
  const isSaving = bindCustomerReviewForm(bookId, dialog.querySelector("form"), feedback, {
    onLoaded(review) { feedback.textContent = ""; updateStatus(review); },
    onChanged: updateStatus,
  });
  dialog.lastElementChild.addEventListener("click", () => { if (!isSaving()) dialog.close(); });
  dialog.addEventListener("cancel", (event) => { if (isSaving()) event.preventDefault(); });
  dialog.addEventListener("close", () => dialog.remove(), { once: true });
  document.body.append(dialog);
  dialog.showModal();
}

export function initBookReviews(book) {
  const bookURL = `/api/v1/books/${encodeURIComponent(book.id)}`;
  const endpoint = reviewEndpoint(book.id);
  const summary = document.getElementById("book-rating-summary");
  const list = document.getElementById("public-reviews");
  const pages = document.getElementById("review-pages");

  function showRating(data) {
    summary.textContent = data.rating_count
      ? `${Number(data.rating_avg).toFixed(1)} / 5 · ${data.rating_count} lượt đánh giá`
      : "Chưa có lượt đánh giá";
  }

  async function loadPage(page = 1) {
    try {
      const data = await apiFetch(`${endpoint}?page=${page}`);
      list.innerHTML = data.items.map((item) => `<article class="py-3 space-y-1">${reviewText(item)}</article>`).join("")
        || '<p class="text-sm text-gray-600">Chưa có đánh giá công khai.</p>';
      pageControls(pages, data, loadPage);
    } catch (err) {
      list.textContent = err.message;
    }
  }

  showRating(book);
  loadPage();
  if (!getUser()) {
    const signIn = document.getElementById("review-signin");
    signIn.querySelector("a").href = `/login.html?next=${encodeURIComponent(location.pathname + location.search)}`;
    signIn.classList.remove("hidden");
  }
  if (getUser()?.role !== "customer") return;
  const feedback = document.getElementById("review-feedback");
  bindCustomerReviewForm(book.id, document.getElementById("book-review-form"), feedback, {
    onChanged() {
      loadPage();
      apiFetch(bookURL).then(showRating).catch(() => {});
    },
  });
}

const reviewStatus = { VISIBLE: "Đang hiển thị", HIDDEN: "Đã ẩn", DELETED: "Đã xóa" };

export function bindAdminReviews() {
  const filter = document.getElementById("review-filter");
  const list = document.getElementById("admin-reviews");
  const pages = document.getElementById("admin-review-pages");
  const feedback = document.getElementById("admin-review-feedback");
  let page = 1;

  async function load(number = 1) {
    page = number;
    const params = new URLSearchParams({ page });
    for (const [name, value] of new FormData(filter)) if (value) params.set(name, value);
    try {
      const data = await apiFetch(`/api/v1/admin/reviews?${params}`);
      const options = filter.elements.book_id.options;
      for (const item of data.items) {
        if (!Array.from(options).some((option) => option.value === item.book_id)) {
          filter.elements.book_id.add(new Option(item.book_title, item.book_id));
        }
      }
      list.innerHTML = data.items.map((item) => `<article data-review="${escapeHtml(item.id)}" class="border rounded-xl p-4 space-y-2">
        <h3 class="font-bold">${escapeHtml(item.book_title)} · ${reviewStatus[item.status]}</h3>
        ${reviewText(item)}
        ${item.status === "DELETED" ? "" : `<form data-action="${item.status === "VISIBLE" ? "hide" : "unhide"}" class="flex flex-wrap items-end gap-2">
          <label class="text-sm">Lý do${item.status === "HIDDEN" ? " (tùy chọn)" : ""}
            <input name="reason" maxlength="255" ${item.status === "VISIBLE" ? "required" : ""} class="block border rounded-lg p-2" />
          </label>
          <button type="submit" class="border rounded-lg px-3 py-2">${item.status === "VISIBLE" ? "Ẩn" : "Hiện lại"}</button>
        </form>`}
        <button type="button" data-history class="text-sm underline">Lịch sử kiểm duyệt</button>
        <div data-history-result class="text-sm" aria-live="polite"></div>
      </article>`).join("") || '<p class="text-sm">Không có đánh giá phù hợp.</p>';
      pageControls(pages, data, load);
    } catch (err) {
      list.textContent = err.message;
    }
  }

  filter.addEventListener("submit", (event) => { event.preventDefault(); load(); });
  list.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    const id = form.closest("[data-review]").dataset.review;
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const reason = form.elements.reason.value.trim();
      await apiFetch(`/api/v1/admin/reviews/${id}/${form.dataset.action}`,
        { method: "POST", body: JSON.stringify(reason ? { reason } : {}) });
      feedback.textContent = "Đã cập nhật trạng thái đánh giá.";
      await load(page);
    } catch (err) {
      feedback.textContent = err.message;
    } finally {
      submit.disabled = false;
    }
  });
  list.addEventListener("click", async (event) => {
    if (!event.target.closest("[data-history]")) return;
    const card = event.target.closest("[data-review]");
    const output = card.querySelector("[data-history-result]");
    try {
      const data = await apiFetch(`/api/v1/admin/reviews/${card.dataset.review}/moderations`);
      output.innerHTML = data.items.map((item) => `<div>${item.action === "HIDE" ? "Ẩn" : "Hiện lại"}
        · ${escapeHtml(formatDateTime(item.created_at))} · Admin ${escapeHtml(item.admin_id)}
        ${item.reason ? `· ${escapeHtml(item.reason)}` : ""}</div>`).join("") || "Chưa có thao tác kiểm duyệt.";
    } catch (err) {
      output.textContent = err.message;
    }
  });
  return load;
}
