import { apiFetch, getToken, setSession, sessionReady } from "./api.js";
import { initLayout, showToast } from "./ui.js";

function showAuthError(msg) {
  const el = document.getElementById("auth-error");
  if (!msg) {
    el.classList.add("hidden");
    el.textContent = "";
    return;
  }
  el.textContent = msg;
  el.classList.remove("hidden");
}

function switchTab(mode) {
  showAuthError("");
  const isLogin = mode === "login";
  const tabLogin = document.getElementById("tab-login");
  const tabRegister = document.getElementById("tab-register");
  const loginForm = document.getElementById("login-form");
  const registerForm = document.getElementById("register-form");
  document.getElementById("forgot-form").classList.add("hidden");

  tabLogin.className = isLogin
    ? "py-3.5 text-sm font-extrabold border-b-2 border-[#C92127] text-[#C92127] bg-white"
    : "py-3.5 text-sm font-bold border-b-2 border-transparent text-gray-500 hover:text-gray-800";
  tabRegister.className = !isLogin
    ? "py-3.5 text-sm font-extrabold border-b-2 border-[#C92127] text-[#C92127] bg-white"
    : "py-3.5 text-sm font-bold border-b-2 border-transparent text-gray-500 hover:text-gray-800";

  if (isLogin) {
    loginForm.classList.remove("hidden");
    registerForm.classList.add("hidden");
  } else {
    loginForm.classList.add("hidden");
    registerForm.classList.remove("hidden");
  }
}

function redirectAfterAuth(user) {
  const nextUrl = new URLSearchParams(window.location.search).get("next");
  if (nextUrl && nextUrl.startsWith("/")) {
    window.location.href = nextUrl;
    return;
  }
  if (user && user.role === "admin") {
    window.location.href = "/admin.html";
    return;
  }
  window.location.href = "/";
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (getToken()) {
    window.location.href = "/";
    return;
  }

  document.getElementById("tab-login").addEventListener("click", () => switchTab("login"));
  document.getElementById("tab-register").addEventListener("click", () => switchTab("register"));

  document.getElementById("btn-demo-customer").addEventListener("click", () => {
    document.getElementById("login-email").value = "khachhang@bookstore3p.vn";
    document.getElementById("login-password").value = "";
    document.getElementById("login-password").focus();
    showAuthError("");
  });

  document.getElementById("btn-show-forgot").addEventListener("click", () => {
    showAuthError("");
    document.getElementById("login-form").classList.add("hidden");
    document.getElementById("forgot-form").classList.remove("hidden");
    document.getElementById("forgot-email").value = document.getElementById("login-email").value.trim();
  });
  document.getElementById("btn-back-login").addEventListener("click", () => switchTab("login"));

  document.getElementById("forgot-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    const btn = document.getElementById("btn-forgot-submit");
    btn.disabled = true;
    try {
      const res = await apiFetch("/api/v1/auth/password/forgot", {
        method: "POST",
        body: JSON.stringify({ email: document.getElementById("forgot-email").value.trim() }),
      });
      const done = document.getElementById("forgot-done");
      done.textContent = res.message || "Nếu email đã đăng ký, chúng tôi đã gửi hướng dẫn đặt lại mật khẩu.";
      done.classList.remove("hidden");
    } catch (err) {
      showAuthError(err.message || "Không thể gửi yêu cầu");
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById("btn-demo-admin").addEventListener("click", () => {
    document.getElementById("login-email").value = "admin@bookstore3p.vn";
    document.getElementById("login-password").value = "";
    document.getElementById("login-password").focus();
    showAuthError("");
  });

  document.getElementById("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    const btn = document.getElementById("btn-login-submit");
    btn.disabled = true;
    btn.textContent = "Đang đăng nhập...";
    try {
      const res = await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: document.getElementById("login-email").value.trim(),
          password: document.getElementById("login-password").value,
        }),
      });
      setSession(res.access_token, res.user);
      showToast(`Chào mừng ${res.user.full_name}!`);
      redirectAfterAuth(res.user);
    } catch (err) {
      showAuthError(err.message || "Sai email hoặc mật khẩu");
      btn.disabled = false;
      btn.textContent = "Đăng nhập";
    }
  });

  document.getElementById("register-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    showAuthError("");
    const password = document.getElementById("reg-password").value;
    const confirm = document.getElementById("reg-confirm").value;
    if (password !== confirm) {
      showAuthError("Mật khẩu xác nhận không khớp.");
      return;
    }

    const email = document.getElementById("reg-email").value.trim();
    const btn = document.getElementById("btn-register-submit");
    btn.disabled = true;
    btn.textContent = "Đang tạo tài khoản...";

    try {
      await apiFetch("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: document.getElementById("reg-name").value.trim(),
          email,
          phone: document.getElementById("reg-phone").value.trim(),
          password,
        }),
      });

      const loginRes = await apiFetch("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setSession(loginRes.access_token, loginRes.user);
      showToast("Đăng ký thành công! Vui lòng kiểm tra email để xác minh tài khoản.");
      window.location.href = "/account.html?registered=1";
    } catch (err) {
      showAuthError(err.message || "Không thể tạo tài khoản");
      btn.disabled = false;
      btn.textContent = "Tạo tài khoản mới";
    }
  });
});
