import { apiFetch, getToken, getUser, requireAuth, setSession, sessionReady } from "./api.js";
import { escapeHtml, initLayout, showToast } from "./ui.js";
import { createAddressForm } from "./address-form.js?v=address-init-2";

let addresses;
let addressesRequest = 0;
let openAddressForm;

function renderProfile(user) {
  document.getElementById("prof-email").value = user.email || "";
  document.getElementById("prof-role").value = user.role === "admin" ? "Quản trị viên (Admin)" : "Khách hàng";
  document.getElementById("prof-name").value = user.full_name || "";
  document.getElementById("prof-phone").value = user.phone || "";

  document.getElementById("account-sidebar-name").textContent = user.full_name || "Người dùng";
  document.getElementById("account-sidebar-role").textContent = user.role === "admin" ? "Quản trị viên" : "Khách hàng";
  document.getElementById("account-avatar").textContent = (user.full_name || "U").trim().charAt(0).toUpperCase();
  document.getElementById("verify-banner").classList.toggle("hidden", Boolean(user.email_verified));
}

function addressLine(addr) {
  // Two-level address (BR-AUTH-12); a legacy district is shown only as old data.
  const parts = [addr.street_address, addr.ward, addr.province].map(escapeHtml).join(", ");
  return addr.legacy_district ? `${parts} <span class="text-gray-400">(quận/huyện cũ: ${escapeHtml(addr.legacy_district)})</span>` : parts;
}

function renderAddresses() {
  const list = document.getElementById("addresses-list");
  if (!addresses || addresses.length === 0) {
    list.innerHTML = `<div class="text-sm text-gray-500 py-6 text-center border border-dashed border-gray-200 rounded-xl">Chưa có địa chỉ giao hàng nào trong sổ địa chỉ.</div>`;
    return;
  }

  list.innerHTML = addresses
    .map(
      (addr) => `
      <div class="rounded-2xl border ${addr.is_default ? "border-[#C92127] bg-red-50/30" : "border-gray-200"} p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div class="space-y-1 text-sm">
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-bold text-gray-900">${escapeHtml(addr.recipient_name)}</span>
            <span class="text-gray-300">|</span>
            <span class="font-semibold text-gray-700">${escapeHtml(addr.recipient_phone)}</span>
            ${addr.is_default ? `<span class="px-2 py-0.5 rounded-full bg-[#C92127] text-white text-[11px] font-bold">Mặc định</span>` : ""}
          </div>
          <div class="text-xs text-gray-600">
            ${addressLine(addr)}
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-2 shrink-0">
          ${
            addr.is_default
              ? ""
              : `<button type="button" data-default-id="${escapeHtml(addr.id)}" class="btn-set-default px-3 py-1.5 rounded-xl border border-gray-300 hover:border-[#C92127] hover:text-[#C92127] text-xs font-bold">Đặt mặc định</button>`
          }
          <button type="button" data-edit-id="${escapeHtml(addr.id)}" class="btn-edit-addr px-3 py-1.5 rounded-xl border border-gray-300 hover:bg-gray-50 text-xs font-bold">Sửa</button>
          <button type="button" data-del-id="${escapeHtml(addr.id)}" class="btn-del-addr px-3 py-1.5 rounded-xl border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-bold">Xóa</button>
        </div>
      </div>
    `
    )
    .join("");

  list.querySelectorAll(".btn-set-default").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const addr = addresses.find((a) => a.id === btn.dataset.defaultId);
      if (!addr) return;
      try {
        await apiFetch(`/api/v1/users/me/addresses/${encodeURIComponent(addr.id)}/default`, { method: "POST" });
        showToast("Đã đặt làm địa chỉ mặc định");
        loadAddresses();
      } catch (err) {
        showToast(err.message || "Không thể cập nhật địa chỉ", "error");
      }
    });
  });

  list.querySelectorAll(".btn-edit-addr").forEach((btn) => {
    btn.addEventListener("click", () => {
      const addr = addresses.find((a) => a.id === btn.dataset.editId);
      if (addr) openAddressModal(addr);
    });
  });

  list.querySelectorAll(".btn-del-addr").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await apiFetch(`/api/v1/users/me/addresses/${encodeURIComponent(btn.dataset.delId)}`, {
          method: "DELETE",
        });
        showToast("Đã xóa địa chỉ");
        loadAddresses();
      } catch (err) {
        showToast(err.message || "Không thể xóa địa chỉ", "error");
      }
    });
  });
}

function openAddressModal(address) {
  return openAddressForm(address, {
    name: document.getElementById("prof-name").value || getUser()?.full_name,
    phone: document.getElementById("prof-phone").value || getUser()?.phone,
    isDefault: addresses?.length === 0,
  });
}

async function loadProfile() {
  try {
    const user = await apiFetch("/api/v1/users/me");
    setSession(getToken(), user);
    renderProfile(user);
  } catch (err) {
    showToast(err.message || "Không thể tải hồ sơ cá nhân", "error");
  }
}

async function loadAddresses() {
  const request = ++addressesRequest;
  try {
    const savedAddresses = await apiFetch("/api/v1/users/me/addresses");
    if (request !== addressesRequest) return;
    addresses = savedAddresses;
    renderAddresses();
  } catch (err) {
    if (request === addressesRequest) showToast(err.message || "Không thể tải sổ địa chỉ", "error");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;

  openAddressForm = createAddressForm(loadAddresses);
  const addAddress = document.getElementById("btn-open-add-addr");
  addAddress.addEventListener("click", () => openAddressModal(null));
  addAddress.disabled = false;

  document.getElementById("btn-resend-verify").addEventListener("click", async () => {
    const btn = document.getElementById("btn-resend-verify");
    btn.disabled = true;
    try {
      await apiFetch("/api/v1/auth/verify-email/resend", { method: "POST" });
      showToast("Đã gửi lại thư xác minh. Thư cũ (nếu chưa gửi) sẽ bị hủy; chỉ dùng liên kết trong thư mới nhất.");
    } catch (err) {
      if (err.code === "ALREADY_VERIFIED") {
        document.getElementById("verify-banner").classList.add("hidden");
      }
      showToast(err.message || "Không thể gửi lại thư xác minh", "error");
    } finally {
      setTimeout(() => {
        btn.disabled = false;
      }, 60000);
    }
  });

  document.getElementById("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const updated = await apiFetch("/api/v1/users/me", {
        method: "PUT",
        body: JSON.stringify({
          full_name: document.getElementById("prof-name").value.trim(),
          phone: document.getElementById("prof-phone").value.trim(),
        }),
      });
      setSession(getToken(), updated);
      renderProfile(updated);
      initLayout();
      showToast("Đã cập nhật thông tin cá nhân");
    } catch (err) {
      showToast(err.message || "Không thể cập nhật hồ sơ", "error");
    }
  });

  await Promise.all([loadProfile(), loadAddresses()]);
});
