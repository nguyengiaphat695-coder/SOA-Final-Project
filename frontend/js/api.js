// Session handling (AD-11):
//  - the access token (15 min) lives ONLY in this module's memory: never in localStorage/sessionStorage;
//  - the refresh token lives ONLY in an HttpOnly, Secure, SameSite=Strict cookie scoped to /api/v1/auth (JS never sees it);
//  - every page load restores the session with POST /api/v1/auth/refresh (await `sessionReady` before using the session);
//  - refreshes are single-flight inside a tab and serialised across tabs (Web Locks), so two tabs never present the same
//    refresh token at once (the server rotates it and would refuse the second one).
// The only thing kept in localStorage is a non-secret hint "a session probably exists" to avoid a useless refresh call
// for anonymous visitors.
const HINT_KEY = "bookstore3p_session_hint";
const LOCK_NAME = "bookstore3p-refresh";

let accessToken = null;
let claims = null;
let profile = null; // optional fresher profile (after the customer edits their name), memory only

try {
  // remove values written by older versions of this file
  localStorage.removeItem("bookstore3p_token");
  localStorage.removeItem("bookstore3p_user");
} catch {
  /* storage unavailable */
}

const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel("bookstore3p-auth") : null;
if (channel) {
  channel.onmessage = (e) => {
    if (e.data === "logout") {
      forget();
    }
  };
}

function decodeClaims(token) {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const json = decodeURIComponent(
      Array.from(atob(part.padEnd(part.length + ((4 - (part.length % 4)) % 4), "=")), (c) =>
        `%${c.charCodeAt(0).toString(16).padStart(2, "0")}`
      ).join("")
    );
    return JSON.parse(json);
  } catch {
    return null;
  }
}

function setHint(on) {
  try {
    if (on) localStorage.setItem(HINT_KEY, "1");
    else localStorage.removeItem(HINT_KEY);
  } catch {
    /* ignore */
  }
}

function hasHint() {
  try {
    return localStorage.getItem(HINT_KEY) === "1";
  } catch {
    return true;
  }
}

function forget() {
  accessToken = null;
  claims = null;
  profile = null;
}

export function getToken() {
  return accessToken;
}

export function getUser() {
  if (!claims) return null;
  const base = {
    id: claims.sub,
    full_name: claims.name,
    email: claims.email,
    role: claims.role,
    email_verified: Boolean(claims.email_verified),
  };
  return profile ? { ...base, ...profile } : base;
}

export function setSession(token, user = null) {
  accessToken = token;
  claims = decodeClaims(token);
  if (user) profile = { full_name: user.full_name, phone: user.phone, email_verified: user.email_verified };
  setHint(true);
}

export function clearSession() {
  forget();
  setHint(false);
  if (channel) channel.postMessage("logout");
}

export function isAdmin() {
  const user = getUser();
  return Boolean(user && user.role === "admin");
}

export function requireAuth(redirectBack = true) {
  if (!accessToken) {
    const next = redirectBack ? `?next=${encodeURIComponent(window.location.pathname + window.location.search)}` : "";
    window.location.href = `/login.html${next}`;
    return false;
  }
  return true;
}

async function callRefresh() {
  const r = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    credentials: "same-origin",
    headers: { "X-Requested-With": "XMLHttpRequest" },
  });
  if (!r.ok) return false;
  const data = await r.json();
  setSession(data.access_token);
  return true;
}

async function refreshAcrossTabs() {
  const attempt = async () => {
    if (await callRefresh()) return true;
    // Without Web Locks another tab may have rotated the cookie a moment ago: one late retry uses the new cookie.
    await new Promise((res) => setTimeout(res, 400));
    return callRefresh();
  };
  if (navigator.locks && typeof navigator.locks.request === "function") {
    return navigator.locks.request(LOCK_NAME, () => callRefresh());
  }
  return attempt();
}

let refreshInFlight = null;

export function refreshSession() {
  if (!refreshInFlight) {
    refreshInFlight = refreshAcrossTabs()
      .catch(() => false)
      .then((ok) => {
        if (!ok) {
          forget();
          setHint(false);
        }
        return ok;
      })
      .finally(() => {
        refreshInFlight = null;
      });
  }
  return refreshInFlight;
}

// Await this before reading getToken()/getUser() on page start.
export const sessionReady = hasHint() ? refreshSession() : Promise.resolve(false);

function expiresSoon() {
  return Boolean(claims && claims.exp && claims.exp * 1000 - Date.now() < 30000);
}

export function generateIdempotencyKey() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return window.crypto.randomUUID();
  }
  const bytes = new Uint8Array(16);
  if (window.crypto && window.crypto.getRandomValues) {
    window.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < 16; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const NO_REFRESH = ["/api/v1/auth/login", "/api/v1/auth/refresh", "/api/v1/auth/register", "/api/v1/auth/password/reset",
  "/api/v1/auth/password/forgot"];

export async function apiFetch(path, options = {}, retried = false) {
  const skip = NO_REFRESH.some((p) => path.startsWith(p)) || path === "/api/v1/auth/verify-email";
  if (!skip && accessToken && expiresSoon()) {
    await refreshSession();
  }
  const headers = new Headers(options.headers || {});
  if (accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const sentToken = accessToken;
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers,
  });

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && !skip && sentToken && !retried) {
      if (await refreshSession()) {
        return apiFetch(path, options, true);
      }
    }
    const errObj = data && data.error ? data.error : null;
    const msg =
      (errObj && errObj.message) ||
      (data && typeof data.detail === "string" && data.detail) ||
      `Lỗi hệ thống (HTTP ${response.status})`;
    const code = (errObj && errObj.code) || `HTTP_${response.status}`;
    throw new ApiError(response.status, code, msg, errObj ? errObj.details : null);
  }

  return data;
}
