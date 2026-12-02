import { apiFetch } from "./api.js";
import { showToast } from "./ui.js";

let directory;
const fieldStyle = "w-full px-3 py-2 rounded-xl border border-gray-300 text-sm bg-white";
const directoryError = "Không tải được danh mục địa chỉ. Vui lòng thử lại.";

async function fetchDirectory() {
  const response = await fetch("/assets/administrative-units.json", { cache: "no-cache" });
  if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) {
    throw new Error(directoryError);
  }
  const { provinces } = await response.json();
  if (!Array.isArray(provinces) || !provinces.length || provinces.some((unit) => !Array.isArray(unit?.wards))) {
    throw new Error(directoryError);
  }
  return provinces;
}

function loadDirectory() {
  directory ??= fetchDirectory().catch((error) => {
    directory = undefined;
    throw error;
  });
  return directory;
}

function searchKey(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replaceAll("đ", "d").trim();
}

function renderOptions(select, options, query, selected, placeholder) {
  const search = searchKey(query);
  const matches = options.filter(({ label, value }) => value === selected || searchKey(label).includes(search));
  select.replaceChildren(new Option(matches.length || !search ? placeholder : "Không tìm thấy kết quả", ""),
    ...matches.map(({ label, value }) => new Option(label, value)));
  select.value = matches.some(({ value }) => value === selected) ? selected : "";
}

export function createAddressForm(onSaved) {
  const dialog = document.createElement("dialog");
  dialog.id = "addr-modal";
  dialog.className = "bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl";
  dialog.setAttribute("aria-labelledby", "addr-modal-title");
  dialog.innerHTML = `
    <h3 id="addr-modal-title" class="text-base font-extrabold mb-4"></h3>
    <form id="addr-modal-form" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <label class="text-sm">Người nhận<input id="modal-addr-name" class="${fieldStyle}" required minlength="2" maxlength="120"></label>
      <label class="text-sm">Số điện thoại<input id="modal-addr-phone" class="${fieldStyle}" type="tel" required pattern="0[0-9]{9}" maxlength="10"></label>
      <div class="space-y-1">
        <label for="modal-addr-province" class="text-sm">Tỉnh / Thành phố</label>
        <input id="modal-addr-province-search" class="${fieldStyle}" type="search" aria-label="Tìm tỉnh hoặc thành phố" placeholder="Tìm tỉnh/thành phố" autocomplete="off">
        <select id="modal-addr-province" class="${fieldStyle}" required></select>
      </div>
      <div class="space-y-1">
        <label for="modal-addr-ward" class="text-sm">Phường / Xã / Đặc khu</label>
        <input id="modal-addr-ward-search" class="${fieldStyle}" type="search" aria-label="Tìm phường, xã hoặc đặc khu" placeholder="Tìm phường/xã/đặc khu" autocomplete="off">
        <select id="modal-addr-ward" class="${fieldStyle}" required></select>
      </div>
      <p id="modal-addr-legacy" class="sm:col-span-2 text-xs text-gray-600" hidden></p>
      <label class="sm:col-span-2 text-sm">Số nhà, tên đường<input id="modal-addr-street" class="${fieldStyle}" required minlength="3" maxlength="255"></label>
      <label class="sm:col-span-2 text-sm"><input id="modal-addr-default" type="checkbox"> Đặt làm địa chỉ giao hàng mặc định</label>
      <div class="sm:col-span-2 flex justify-end gap-2 pt-2">
        <button type="button" id="btn-cancel-addr-modal" class="border rounded-xl px-4 py-2 text-sm">Hủy</button>
        <button type="submit" class="bg-[#C92127] text-white rounded-xl px-4 py-2 text-sm font-bold">Lưu địa chỉ</button>
      </div>
    </form>`;
  document.body.append(dialog);

  const el = (id) => dialog.querySelector(`#${id}`);
  const province = el("modal-addr-province");
  const ward = el("modal-addr-ward");
  const provinceSearch = el("modal-addr-province-search");
  const wardSearch = el("modal-addr-ward-search");
  const form = el("addr-modal-form");
  const save = form.querySelector('button[type="submit"]');
  let provinces = [];
  let existing;
  let preserveLegacy = false;

  function renderProvinces(selected = province.value) {
    const options = provinces.map(({ name }) => ({ label: name, value: name }));
    if (preserveLegacy && !options.some(({ value }) => value === existing.province)) {
      options.unshift({ label: `${existing.province} (đã lưu)`, value: existing.province });
    }
    renderOptions(province, options, provinceSearch.value, selected, "Chọn tỉnh/thành phố");
  }

  function renderWards(selected = ward.value) {
    const unit = provinces.find(({ name }) => name === province.value);
    const options = (unit?.wards ?? []).map(([, name]) => ({ label: name, value: name }));
    if (preserveLegacy && province.value === existing.province && !options.some(({ value }) => value === existing.ward)) {
      options.unshift({ label: `${existing.ward} (đã lưu)`, value: existing.ward });
    }
    ward.disabled = wardSearch.disabled = !province.value;
    renderOptions(ward, options, wardSearch.value, selected, province.value ? "Chọn phường/xã/đặc khu" : "Chọn tỉnh/thành phố trước");
  }

  provinceSearch.addEventListener("input", () => renderProvinces());
  wardSearch.addEventListener("input", () => renderWards());
  for (const search of [provinceSearch, wardSearch]) {
    search.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
  }
  province.addEventListener("change", () => {
    preserveLegacy = false;
    el("modal-addr-legacy").hidden = true;
    wardSearch.value = "";
    renderProvinces();
    renderWards("");
  });
  el("btn-cancel-addr-modal").addEventListener("click", () => { if (!save.disabled) dialog.close(); });
  dialog.addEventListener("cancel", (event) => { if (save.disabled) event.preventDefault(); });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    save.disabled = true;
    try {
      const path = "/api/v1/users/me/addresses";
      const address = await apiFetch(existing ? `${path}/${encodeURIComponent(existing.id)}` : path, {
        method: existing ? "PUT" : "POST",
        body: JSON.stringify({
          recipient_name: el("modal-addr-name").value.trim(),
          recipient_phone: el("modal-addr-phone").value.trim(),
          province: province.value,
          ward: ward.value,
          street_address: el("modal-addr-street").value.trim(),
          is_default: el("modal-addr-default").checked,
        }),
      });
      dialog.close();
      showToast(existing ? "Đã cập nhật địa chỉ" : "Đã thêm địa chỉ mới");
      await onSaved(address);
    } catch (error) {
      showToast(error.message || "Không thể lưu địa chỉ", "error");
    } finally {
      save.disabled = false;
    }
  });

  return async function open(address, defaults = {}) {
    try {
      provinces = await loadDirectory();
    } catch {
      showToast(directoryError, "error");
      return;
    }
    if (dialog.open || save.disabled) return;
    existing = address;
    const unit = provinces.find(({ name }) => name === address?.province);
    preserveLegacy = Boolean(address && !unit?.wards.some(([, name]) => name === address.ward));
    const note = el("modal-addr-legacy");
    note.hidden = !(preserveLegacy || address?.legacy_district);
    note.textContent = preserveLegacy
      ? "Bạn có thể giữ dữ liệu đã lưu. Nếu đổi nơi giao hoặc chưa tính được phí, hãy chọn lại đơn vị hành chính hiện hành."
      : address?.legacy_district ? `Quận/huyện lưu từ địa chỉ cũ: ${address.legacy_district}` : "";
    el("addr-modal-title").textContent = address ? "Cập nhật địa chỉ" : "Thêm địa chỉ mới";
    el("modal-addr-name").value = address?.recipient_name ?? defaults.name ?? "";
    el("modal-addr-phone").value = address?.recipient_phone ?? defaults.phone ?? "";
    el("modal-addr-street").value = address?.street_address ?? "";
    el("modal-addr-default").checked = Boolean(address?.is_default ?? defaults.isDefault);
    provinceSearch.value = wardSearch.value = "";
    renderProvinces(address?.province ?? "");
    renderWards(address?.ward ?? "");
    dialog.showModal();
  };
}
