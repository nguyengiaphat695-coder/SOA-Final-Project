import { apiFetch, clearSession, sessionReady } from "./api.js";
import { show, takeTokenFromFragment } from "./token-page.js";
import { initLayout } from "./ui.js";

const MESSAGES = {
  TOKEN_EXPIRED: "Liên kết đặt lại mật khẩu đã hết hạn (30 phút). Hãy yêu cầu liên kết mới.",
  TOKEN_INVALID: "Liên kết không hợp lệ, đã được dùng hoặc đã được thay bằng yêu cầu mới hơn.",
  WEAK_PASSWORD: "Mật khẩu cần ít nhất 8 ký tự, gồm cả chữ và số.",
};

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  const token = takeTokenFromFragment();
  const form = document.getElementById("reset-form");
  const submit = form.querySelector("button[type=submit]");
  if (!token) {
    show("reset-status", "Không tìm thấy mã đặt lại trong liên kết. Hãy mở lại liên kết trong email.", "error");
    submit.disabled = true;
    return;
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = document.getElementById("reset-password").value;
    if (password !== document.getElementById("reset-confirm").value) {
      show("reset-status", "Mật khẩu xác nhận không khớp.", "error");
      return;
    }
    submit.disabled = true;
    try {
      await apiFetch("/api/v1/auth/password/reset", { method: "POST", body: JSON.stringify({ token, new_password: password }) });
      clearSession(); // the server revoked every session (BR-AUTH-09)
      show("reset-status", "Đã đặt lại mật khẩu. Mọi phiên đăng nhập cũ đã bị thu hồi; hãy đăng nhập lại.", "ok");
      form.classList.add("hidden");
      document.getElementById("reset-next").classList.remove("hidden");
    } catch (err) {
      show("reset-status", MESSAGES[err.code] || err.message || "Không thể đặt lại mật khẩu", "error");
      submit.disabled = false;
    }
  });
});
