import { apiFetch } from "./api.js";
import { escapeHtml, formatDateTime } from "./ui.js";

const queues = [
  ["pack", "Đơn chờ đóng gói", "/orders?queue=to_pack&size=1", "total"],
  ["ship", "Vận đơn cần cập nhật", "/shipments?page_size=1", "shipping"],
  ["uncertain", "VNPay cần đối soát", "/payments/attempts?queue=UNCERTAIN&size=1", "total"],
  ["refund", "Hoàn tiền chờ xử lý", "/refunds?status=REQUESTED&size=100", "items"],
  ["cod", "COD chờ đối soát", "/cod-records?status=COLLECTED&size=100", "items"],
  ["return", "Hàng hoàn chờ kiểm tra", "/orders?queue=returning&size=1", "total"],
  ["mail", "Email gửi lỗi", "/notifications?status=FAILED&limit=100", "items"],
  ["low", "Sách sắp hết hoặc hết hàng", "/inventory/low-stock", "low"],
];

const collections = {
  authors: { path: "/api/v1/admin/authors", label: "Thông tin phân biệt", name: "display_name", extra: "disambiguation" },
  categories: { path: "/api/v1/categories", label: "Mô tả", name: "name", extra: "description" },
  publishers: { path: "/api/v1/publishers", label: "Quốc gia", name: "name", extra: "country" },
};

const mailTypes = {
  EMAIL_VERIFICATION: "Xác minh tài khoản", PASSWORD_RESET: "Đặt lại mật khẩu",
  ORDER_PLACED: "Xác nhận đặt hàng", ORDER_CANCELLED: "Đơn đã hủy",
  PAYMENT_CONFIRMED: "Thanh toán thành công", SHIPMENT_HANDED_OVER: "Đã bàn giao",
  REFUND_REQUESTED: "Yêu cầu hoàn tiền", REFUND_COMPLETED: "Đã hoàn tiền mô phỏng",
};
const mailStatus = { FAILED: "Gửi lỗi", PENDING: "Đang chờ", SENT: "Đã gửi", SKIPPED: "Bỏ qua", CANCELLED: "Đã hủy" };
const shippingQueues = {
  READY_TO_SHIP: "Sẵn sàng bàn giao", PICKED_UP: "Đã bàn giao", IN_TRANSIT: "Đang vận chuyển",
  OUT_FOR_DELIVERY: "Đang giao", DELIVERY_FAILED: "Cần giao lại",
};

export function bindAdminWork({ navigate, reloadMeta }) {
  const grid = document.getElementById("admin-queues");
  const lowPanel = document.getElementById("admin-low-stock");
  let shippingCounts = [];
  let queueRun = 0;

  async function loadQueues() {
    const run = ++queueRun;
    grid.innerHTML = '<p class="text-sm">Đang tải hàng đợi…</p>';
    const results = await Promise.allSettled(queues.map(async ([key, , path, kind]) => {
      if (kind === "shipping") {
        const states = Object.keys(shippingQueues);
        const groups = await Promise.all(states.map((status) => apiFetch(`/api/v1/admin${path}&status=${status}`)));
        if (run === queueRun) shippingCounts = states.map((status, index) => [status, groups[index].total]);
        return groups.reduce((count, group) => count + group.total, 0);
      }
      const data = await apiFetch("/api/v1/admin" + path);
      if (kind === "total") return data.total;
      return kind === "items" && data.items.length === 100 ? "≥100" : data.items.length;
    }));
    if (run !== queueRun) return;
    grid.innerHTML = queues.map(([key, label], index) => `<button type="button" data-queue="${key}">
      <strong>${results[index].status === "fulfilled" ? results[index].value : "Chưa tải được"}</strong>
      <span class="text-sm">${label}</span></button>`).join("");
  }

  grid.addEventListener("click", async (event) => {
    const key = event.target.closest("[data-queue]")?.dataset.queue;
    if (!key) return;
    if (key === "ship") {
      lowPanel.innerHTML = '<h3 class="font-bold mb-2">Vận đơn theo chặng</h3>' + (shippingCounts.length
        ? shippingCounts.map(([state, total]) => `<button type="button" data-shipping-state="${state}" class="store-text-link block py-2">
            ${shippingQueues[state]} · ${total}</button>`).join("")
        : '<p class="text-sm">Tải lại hàng đợi để xem vận đơn.</p>');
      lowPanel.classList.remove("hidden");
      return;
    }
    if (key !== "low") {
      navigate(key);
      return;
    }
    try {
      const lowItems = (await apiFetch("/api/v1/admin/inventory/low-stock")).items;
      lowPanel.innerHTML = '<h3 class="font-bold mb-2">Cảnh báo tồn khả dụng</h3>' + (lowItems.length
        ? lowItems.map((item) => `<div class="py-2 text-sm border-b">${escapeHtml(item.title)} · Còn ${item.available} cuốn</div>`).join("")
        : '<p class="text-sm">Chưa có sách cần bổ sung tồn.</p>');
    } catch (err) {
      lowPanel.textContent = err.message;
    }
    lowPanel.classList.remove("hidden");
  });
  lowPanel.addEventListener("click", (event) => {
    const state = event.target.closest("[data-shipping-state]")?.dataset.shippingState;
    if (state) navigate("ship:" + state);
  });
  document.getElementById("btn-refresh-queues").addEventListener("click", loadQueues);

  const form = document.getElementById("admin-catalog-form");
  const kind = document.getElementById("admin-catalog-kind");
  const list = document.getElementById("admin-catalog-items");
  const feedback = document.getElementById("admin-catalog-feedback");
  let editing = null;
  let items = [];
  let collectionRun = 0;

  function clear() {
    editing = null;
    form.elements.name.value = "";
    form.elements.extra.value = kind.value === "publishers" ? "Việt Nam" : "";
    document.getElementById("admin-catalog-extra").textContent = collections[kind.value].label;
    feedback.textContent = "";
  }

  async function loadCollections() {
    const run = ++collectionRun;
    const section = collections[kind.value];
    list.textContent = "Đang tải danh mục…";
    try {
      const result = await apiFetch(section.path);
      if (run !== collectionRun) return;
      items = result;
      list.innerHTML = items.map((item) => `<div class="flex items-center justify-between gap-3 py-3 text-sm">
        <div class="min-w-0"><strong>${escapeHtml(item[section.name])}</strong>
          <p class="text-gray-600 break-words">${escapeHtml(item[section.extra] || "")}</p></div>
        <div class="flex gap-3 shrink-0">
          <button type="button" class="store-text-link" data-edit="${escapeHtml(item.id)}">Sửa</button>
          <button type="button" class="store-text-link" data-remove="${escapeHtml(item.id)}">Xóa</button>
        </div></div>`).join("") || "Chưa có mục nào.";
    } catch (err) {
      if (run === collectionRun) list.textContent = err.message;
    }
  }

  kind.addEventListener("change", () => { clear(); loadCollections(); });
  document.getElementById("admin-catalog-clear").addEventListener("click", clear);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const group = kind.value;
    const section = collections[group];
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      await apiFetch(`/api/v1/admin/${group}${editing ? "/" + editing : ""}`, {
        method: editing ? "PUT" : "POST",
        body: JSON.stringify({ [section.name]: form.elements.name.value.trim(), [section.extra]: form.elements.extra.value.trim() }),
      });
      if (kind.value === group) clear();
      feedback.textContent = "Đã lưu danh mục.";
      await Promise.all([loadCollections(), reloadMeta()]);
    } catch (err) {
      feedback.textContent = err.message;
    } finally {
      submit.disabled = false;
    }
  });
  list.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    const section = collections[kind.value];
    const row = items.find((item) => item.id === (button.dataset.edit || button.dataset.remove));
    if (!row) return;
    if (button.dataset.edit) {
      editing = row.id;
      form.elements.name.value = row[section.name];
      form.elements.extra.value = row[section.extra] || "";
      form.elements.name.focus();
      feedback.textContent = "Đang sửa mục đã chọn.";
      return;
    }
    if (!window.confirm(`Xóa “${row[section.name]}” khỏi danh mục?`)) return;
    button.disabled = true;
    try {
      await apiFetch(`/api/v1/admin/${kind.value}/${row.id}`, { method: "DELETE" });
      if (editing === row.id) clear();
      feedback.textContent = "Đã xóa khỏi danh mục.";
      await Promise.all([loadCollections(), reloadMeta()]);
    } catch (err) {
      feedback.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  });

  const mailList = document.getElementById("admin-mail-items");
  const mailFilter = document.getElementById("admin-mail-status");
  const mailFeedback = document.getElementById("admin-mail-feedback");
  let mailRun = 0;
  async function loadMail() {
    const run = ++mailRun;
    mailList.textContent = "Đang tải thông báo…";
    const params = new URLSearchParams({ limit: 100 });
    if (mailFilter.value) params.set("status", mailFilter.value);
    try {
      const data = await apiFetch(`/api/v1/admin/notifications?${params}`);
      if (run !== mailRun) return;
      mailList.innerHTML = data.items.map((item) => `<div class="py-3 flex flex-wrap gap-3 items-center justify-between text-sm">
        <div><strong>${escapeHtml(mailTypes[item.type] || item.type)}</strong>
          <p class="text-gray-600">${escapeHtml(mailStatus[item.status])} · ${item.attempt_count} lần thử · ${escapeHtml(formatDateTime(item.updated_at))}</p></div>
        ${item.resendable ? `<button type="button" data-resend="${escapeHtml(item.id)}" class="store-text-link">Đưa vào hàng đợi gửi lại</button>` : ""}
      </div>`).join("") || "Không có email ở trạng thái này.";
    } catch (err) {
      if (run === mailRun) mailList.textContent = err.message;
    }
  }
  mailFilter.addEventListener("change", loadMail);
  mailList.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-resend]");
    if (!button) return;
    button.disabled = true;
    try {
      await apiFetch(`/api/v1/admin/notifications/${button.dataset.resend}/resend`, { method: "POST" });
      mailFeedback.textContent = "Đã đưa email vào hàng đợi.";
      await loadMail();
    } catch (err) {
      mailFeedback.textContent = err.message;
    } finally {
      button.disabled = false;
    }
  });
  return { loadQueues, loadCollections, loadMail };
}
