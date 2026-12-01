import { apiFetch, sessionReady } from "./api.js";
import { formatVnd, initLayout, refreshCartBadge } from "./ui.js";

function renderResult(success, data) {
  document.getElementById("result-loading").classList.add("hidden");
  document.getElementById("result-card").classList.remove("hidden");

  const iconEl = document.getElementById("result-icon");
  const titleEl = document.getElementById("result-title");
  const msgEl = document.getElementById("result-message");

  if (success) {
    iconEl.className = "w-16 h-16 rounded-full mx-auto flex items-center justify-center bg-emerald-100 text-emerald-700";
    iconEl.innerHTML = `<svg class="w-9 h-9" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"/></svg>`;
    titleEl.textContent = "Thanh toán VNPay thành công!";
  } else {
    iconEl.className = "w-16 h-16 rounded-full mx-auto flex items-center justify-center bg-rose-100 text-rose-700";
    iconEl.innerHTML = `<svg class="w-9 h-9" fill="none" stroke="currentColor" stroke-width="2.2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>`;
    titleEl.textContent = "Thanh toán chưa hoàn tất";
  }

  msgEl.textContent = data.message || "Không xác định được trạng thái giao dịch.";
  document.getElementById("res-order-code").textContent = data.order_code || "—";
  document.getElementById("res-txn-ref").textContent = data.txn_ref || "—";
  document.getElementById("res-vnp-no").textContent = data.vnp_transaction_no || "—";
  document.getElementById("res-vnp-code").textContent = data.vnp_response_code || "—";
  document.getElementById("res-amount").textContent = data.amount !== undefined ? formatVnd(data.amount) : "—";
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  const qs = window.location.search;
  const params = new URLSearchParams(qs);

  if (!params.get("vnp_TxnRef")) {
    renderResult(false, {
      message: "Thiếu tham số giao dịch từ cổng VNPay.",
    });
    return;
  }

  try {
    const res = await apiFetch(`/api/v1/payments/vnpay/return${qs}`);
    renderResult(res.status === "PAID", res);
    refreshCartBadge();
  } catch (err) {
    renderResult(false, {
      txn_ref: params.get("vnp_TxnRef") || "—",
      vnp_response_code: params.get("vnp_ResponseCode") || "—",
      vnp_transaction_no: params.get("vnp_TransactionNo") || "—",
      message: err.message || "Xác thực giao dịch VNPay thất bại.",
    });
  }
});
