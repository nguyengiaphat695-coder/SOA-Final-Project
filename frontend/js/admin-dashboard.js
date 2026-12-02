import { apiFetch } from "./api.js";
import { escapeHtml, formatVnd } from "./ui.js";

const counts = new Intl.NumberFormat("vi-VN");
const statuses = {
  CREATING: "Đang tạo", FAILED: "Tạo thất bại", PENDING_PAYMENT: "Chờ thanh toán", CONFIRMED: "Đã xác nhận",
  PROCESSING: "Đang xử lý", SHIPPING: "Đang giao", DELIVERED: "Đã giao", CANCELLED: "Đã hủy",
  RETURNING: "Đang chuyển hoàn", RETURNED: "Đã hoàn hàng",
};
const sources = [
  ["Đơn hàng và doanh thu", "orders", [
    ["delivered_revenue", "Doanh thu đơn đã giao", true],
    ["delivered_goods", "Tiền hàng sau giảm", true], ["delivered_shipping", "Phí vận chuyển", true],
  ]],
  ["Thu tiền, đối soát và hoàn tiền", "payments", [
    ["total_received", "Tổng tiền đã thu", true], ["vnpay_received", "Đã thu qua VNPay Sandbox", true],
    ["cod_settled", "COD đã đối soát (mô phỏng)", true], ["cod_unsettled", "COD chưa đối soát (mô phỏng)", true],
    ["refund_requested", "Hoàn tiền đang chờ (mô phỏng)", true], ["refunded", "Đã hoàn tiền (mô phỏng)", true],
    ["net_received", "Tiền thu ròng", true],
  ]],
  ["Tồn kho hiện tại", "catalog", [
    ["active", "Đầu sách đang bán"], ["low_stock", "Đầu sách sắp hết"], ["out_of_stock", "Đầu sách hết hàng"],
    ["available_units", "Số cuốn khả dụng"], ["stock_list_value", "Giá trị tồn theo giá bìa", true],
  ]],
];

function metric(label, value) {
  return `<div class="rounded-lg border p-3"><dt class="text-sm text-gray-600">${label}</dt><dd class="font-bold">${value}</dd></div>`;
}

function orderDetails(data) {
  const summary = Object.entries(statuses).map(([key, label]) => metric(label, counts.format(data.orders_by_status[key] || 0)));
  const days = Object.entries(data.orders_by_day).map(([day, states]) =>
    `<li class="py-2"><time class="font-bold">${escapeHtml(day)}</time> · ${Object.entries(states)
      .map(([key, count]) => `${escapeHtml(statuses[key] || key)} ${counts.format(count)}`).join(", ")}</li>`);
  return `<h4 class="font-bold mt-4">Đơn theo trạng thái hiện tại</h4>
    <dl class="grid sm:grid-cols-3 gap-2 mt-2">${summary.join("")}</dl>
    <details class="mt-4"><summary class="store-text-link">Đơn theo ngày tạo</summary>
      ${days.length ? `<ul class="divide-y">${days.join("")}</ul>` : '<p class="text-sm">Không có đơn trong khoảng ngày này.</p>'}
    </details>`;
}

export function bindAdminDashboard() {
  const form = document.getElementById("admin-report-period");
  const note = document.getElementById("admin-report-note");
  const content = document.getElementById("admin-report-sections");
  let generation = 0;
  async function load() {
    const run = ++generation;
    const { date_from: from, date_to: to } = Object.fromEntries(new FormData(form));
    if (from && to && from > to) {
      note.textContent = "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.";
      content.replaceChildren();
      return;
    }
    note.textContent = "Giờ Việt Nam. Khoảng ngày áp dụng cho đơn và tiền. Tồn kho là số liệu hiện tại.";
    const query = new URLSearchParams();
    if (from) query.set("date_from", from);
    if (to) query.set("date_to", to);
    content.innerHTML = sources.map(([title, path]) => `<section class="rounded-xl border p-4">
      <h3 class="font-bold mb-3">${title}</h3><div id="report-${path}" class="text-sm">Đang tải…</div>
    </section>`).join("");
    await Promise.all(sources.map(async ([, path, metrics]) => {
      try {
        const suffix = path !== "catalog" && query.size ? "?" + query : "";
        const data = await apiFetch(`/api/v1/admin/${path}/summary${suffix}`);
        if (run !== generation) return;
        const grid = metrics.map(([key, label, money]) => metric(label, money ? formatVnd(data[key]) : counts.format(data[key])));
        document.getElementById("report-" + path).innerHTML = `<dl class="grid sm:grid-cols-3 gap-2">${grid.join("")}</dl>
          ${path === "orders" ? orderDetails(data) : ""}`;
      } catch {
        if (run === generation) document.getElementById("report-" + path).textContent = "Không có dữ liệu từ dịch vụ.";
      }
    }));
  }
  form.addEventListener("submit", event => { event.preventDefault(); load(); });
  return load;
}
