import { apiFetch, getToken, sessionReady } from "./api.js";
import { show, takeTokenFromFragment } from "./token-page.js";
import { initLayout } from "./ui.js";

const MESSAGES = {
  TOKEN_EXPIRED: "Liên kết đã hết hạn. Hãy đăng nhập và bấm \"Gửi lại thư xác minh\" trong trang Tài khoản.",
  TOKEN_SUPERSEDED: "Liên kết này đã được thay bằng một thư mới hơn. Hãy dùng liên kết trong thư gần nhất.",
  TOKEN_INVALID: "Liên kết không hợp lệ hoặc đã được sử dụng.",
};

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  const token = takeTokenFromFragment();
  const btn = document.getElementById("btn-verify");
  if (!token) {
    show("verify-status", "Không tìm thấy mã xác minh trong liên kết. Hãy mở lại liên kết trong email.", "error");
    btn.disabled = true;
    return;
  }
  // Verification happens only when the person clicks: a link scanner that merely opens the page changes nothing.
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    try {
      const res = await apiFetch("/api/v1/auth/verify-email", { method: "POST", body: JSON.stringify({ token }) });
      show("verify-status", res.already_verified ? "Email của bạn đã được xác minh trước đó." : "Xác minh email thành công!", "ok");
      const next = document.getElementById("verify-next");
      next.href = getToken() ? "/account.html" : "/login.html";
      next.classList.remove("hidden");
      btn.classList.add("hidden");
    } catch (err) {
      show("verify-status", MESSAGES[err.code] || err.message || "Không thể xác minh email", "error");
    }
  });
});
