// Shared by verify-email.html and reset-password.html (BR-AUTH-03, BR-NTF-15).
// The token arrives in the URL fragment (#token=...), which browsers never send to a server, so it does not reach
// the Nginx/ngrok access log or a Referer header. It is read once, removed from the address bar, and sent in a POST body.
export function takeTokenFromFragment() {
  const params = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const token = params.get("token");
  if (window.location.hash) {
    history.replaceState(null, "", window.location.pathname);
  }
  return token && /^[A-Za-z0-9_-]{16,200}$/.test(token) ? token : null;
}

export function show(id, text, kind = "info") {
  const el = document.getElementById(id);
  const styles = {
    info: "bg-sky-50 border-sky-200 text-sky-800",
    ok: "bg-emerald-50 border-emerald-200 text-emerald-800",
    error: "bg-rose-50 border-rose-200 text-rose-700",
  };
  el.className = `p-3 rounded-xl border text-sm font-semibold ${styles[kind]}`;
  el.textContent = text;
}
