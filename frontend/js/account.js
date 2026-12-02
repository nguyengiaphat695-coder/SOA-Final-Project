import { apiFetch, getToken, requireAuth, setSession, sessionReady } from "./api.js";
import { escapeHtml, initLayout, showToast } from "./ui.js";
import { PROVINCES } from "./provinces.js";

let addresses = [];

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

function openAddressModal(addr = null) {
  document.getElementById("addr-modal-title").textContent = addr ? "Cập nhật địa chỉ" : "Thêm địa chỉ mới";
  document.getElementById("modal-addr-id").value = addr ? addr.id : "";
  document.getElementById("modal-addr-name").value = addr ? addr.recipient_name : document.getElementById("prof-name").value;
  document.getElementById("modal-addr-phone").value = addr ? addr.recipient_phone : document.getElementById("prof-phone").value;
  const select = document.getElementById("modal-addr-province");
  const known = addr && PROVINCES.includes(addr.province);
  select.innerHTML = `<option value="">-- Chọn tỉnh/thành --</option>` +
    PROVINCES.map((p) => `<option value="${escapeHtml(p)}">${escapeHtml(p)}</option>`).join("");
  select.value = known ? addr.province : "";
  const legacy = document.getElementById("modal-addr-legacy");
  const oldParts = [];
  if (addr && !known) oldParts.push(`tỉnh/thành cũ: ${addr.province}`);
  if (addr && addr.legacy_district) oldParts.push(`quận/huyện cũ: ${addr.legacy_district}`);
  legacy.textContent = oldParts.length ? `Dữ liệu cũ (${oldParts.join("; ")}). Hãy chọn lại theo danh sách 34 tỉnh/thành hiện hành.` : "";
  legacy.classList.toggle("hidden", oldParts.length === 0);
  document.getElementById("modal-addr-ward").value = addr ? addr.ward : "";
  document.getElementById("modal-addr-street").value = addr ? addr.street_address : "";
  document.getElementById("modal-addr-default").checked = addr ? Boolean(addr.is_default) : addresses.length === 0;
  document.getElementById("addr-modal").classList.remove("hidden");
}

function closeAddressModal() {
  document.getElementById("addr-modal").classList.add("hidden");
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
  try {
    addresses = await apiFetch("/api/v1/users/me/addresses");
    renderAddresses();
  } catch (err) {
    showToast(err.message || "Không thể tải sổ địa chỉ", "error");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  await sessionReady; // access token is memory-only: restore it from the refresh cookie first
  initLayout();
  if (!requireAuth(true)) return;

  await Promise.all([loadProfile(), loadAddresses()]);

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

  document.getElementById("btn-open-add-addr").addEventListener("click", () => openAddressModal(null));
  document.getElementById("btn-close-addr-modal").addEventListener("click", closeAddressModal);
  document.getElementById("btn-cancel-addr-modal").addEventListener("click", closeAddressModal);

  document.getElementById("addr-modal-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("modal-addr-id").value;
    const payload = {
      recipient_name: document.getElementById("modal-addr-name").value.trim(),
      recipient_phone: document.getElementById("modal-addr-phone").value.trim(),
      province: document.getElementById("modal-addr-province").value,
      ward: document.getElementById("modal-addr-ward").value.trim(),
      street_address: document.getElementById("modal-addr-street").value.trim(),
      is_default: document.getElementById("modal-addr-default").checked,
    };

    try {
      if (id) {
        await apiFetch(`/api/v1/users/me/addresses/${encodeURIComponent(id)}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        });
        showToast("Đã cập nhật địa chỉ");
      } else {
        await apiFetch("/api/v1/users/me/addresses", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        showToast("Đã thêm địa chỉ mới");
      }
      closeAddressModal();
      loadAddresses();
    } catch (err) {
      showToast(err.message || "Không thể lưu địa chỉ", "error");
    }
  });
  document.getElementById("btn-open-add-addr").disabled = false;
});
