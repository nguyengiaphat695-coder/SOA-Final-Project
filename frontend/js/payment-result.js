import { apiFetch, getToken, sessionReady } from "./api.js";
import { initLayout, refreshCartBadge } from "./ui.js";

const resultViews = {
  PAID: ["Đã xác nhận thanh toán", "BookStore3P đã ghi nhận tiền từ VNPay.", "text-emerald-700"],
  PENDING: ["Đang xác nhận thanh toán", "Trạng thái sẽ được cập nhật sau khi BookStore3P nhận kết quả từ VNPay.", "text-amber-700"],
  UNCERTAIN: ["Đang đối soát thanh toán", "Vui lòng kiểm tra lại trạng thái đơn hàng.", "text-amber-700"],
  FAILED: ["Thanh toán chưa thành công", "Mở chi tiết đơn để thử lại nếu còn thời gian thanh toán.", "text-rose-700"],
  EXPIRED: ["Liên kết đã hết hạn", "Kiểm tra chi tiết đơn hàng để biết trạng thái hiện tại.", "text-rose-700"],
  REFUND_PENDING: ["Đã yêu cầu hoàn tiền", "Yêu cầu hoàn tiền mô phỏng đang chờ xử lý.", "text-amber-700"],
  REFUNDED: ["Đã ghi nhận hoàn tiền", "Khoản thanh toán đã được xử lý theo quy trình hoàn tiền mô phỏng.", "text-emerald-700"],
};

function renderResult(status, orderId, error) {
  const [title, message, color] = resultViews[status]
    || ["Không xác minh được kết quả", error || "Vui lòng xem trạng thái trong đơn hàng.", "text-rose-700"];
  document.getElementById("result-loading").classList.add("hidden");
  document.getElementById("result-card").classList.remove("hidden");
  const titleEl = document.getElementById("result-title");
  titleEl.textContent = title;
  titleEl.className = `text-2xl font-extrabold ${color}`;
  document.getElementById("result-message").textContent = message;
  if (orderId) {
    document.getElementById("result-order-link").href = `/orders.html?id=${encodeURIComponent(orderId)}`;
  }
}

async function poll(attemptId, orderId, remaining = 6) {
  if (!getToken() || remaining === 0) return;
  try {
    const result = await apiFetch(`/api/v1/payments/attempts/${encodeURIComponent(attemptId)}`, { cache: "no-store" });
    renderResult(result.status, orderId);
    if (result.status !== "PENDING") return;
  } catch (err) {
    if (err.status === 401 || err.status === 404) return;
  }
  window.setTimeout(() => poll(attemptId, orderId, remaining - 1), 5000);
}

document.addEventListener("DOMContentLoaded", async () => {
  const query = window.location.search;
  if (query) window.history.replaceState(null, "", window.location.pathname);
  await sessionReady;
  initLayout();
  if (!new URLSearchParams(query).has("vnp_TxnRef")) {
    renderResult(null, null, "Thiếu tham số giao dịch từ VNPay.");
    return;
  }
  try {
    const result = await apiFetch(`/api/v1/payments/vnpay/return${query}`, { cache: "no-store" });
    renderResult(result.status, result.order_id);
    refreshCartBadge();
    if (result.status === "PENDING") {
      window.setTimeout(() => poll(result.attempt_id, result.order_id), 5000);
    }
  } catch (err) {
    renderResult(null, null, err.message);
  }
});
