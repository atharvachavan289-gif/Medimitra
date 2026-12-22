// All network access goes through here.
//  - Relative URLs: in development Vite proxies /api to the backend, so the browser
//    sees one origin and the session cookie never has to cross sites.
//  - The session lives in an HttpOnly cookie that JavaScript cannot read, so an XSS
//    bug cannot steal it. Nothing secret is kept in localStorage.
//  - Every request carries X-Requested-With, which the server requires on writes (CSRF).

const BASE = "/api";
const HEADERS = { "X-Requested-With": "MediMitra" };

export class ApiError extends Error {
  constructor(status, message, fields = []) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

function messageFrom(data, status) {
  if (data && typeof data.detail === "string") {
    const extra = Array.isArray(data.errors) && data.errors.length
      ? " " + data.errors.map((e) => e.message).join(" ")
      : "";
    return data.detail + extra;
  }
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  if (status >= 500) return "Something went wrong on our side. Please try again.";
  return "Request failed.";
}

async function request(path, { method = "GET", json, form, blob = false, quiet401 = false } = {}) {
  const headers = { ...HEADERS };
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // the browser sets the multipart boundary itself
  }
  let res;
  try {
    res = await fetch(BASE + path, { method, headers, body, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Check that the backend is running.");
  }
  if (res.ok) {
    if (blob) return res.blob();
    return res.json().catch(() => null);
  }
  const data = await res.json().catch(() => null);
  if (res.status === 401 && !quiet401) onUnauthorized();
  throw new ApiError(res.status, messageFrom(data, res.status), data?.errors || []);
}

const q = (params) => {
  const s = new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== ""));
  const str = s.toString();
  return str ? "?" + str : "";
};

export const api = {
  meta: () => request("/meta"),
  me: () => request("/auth/me", { quiet401: true }),
  register: (email, password) => request("/auth/register", { method: "POST", json: { email, password } }),
  login: (email, password) => request("/auth/login", { method: "POST", json: { email, password }, quiet401: true }),
  logout: () => request("/auth/logout", { method: "POST" }),
  logoutAll: () => request("/auth/logout-all", { method: "POST" }),
  deleteAccount: (password) => request("/account", { method: "DELETE", json: { password } }),
  exportData: () => request("/account/export", { blob: true }),

  profiles: () => request("/profiles"),
  createProfile: (p) => request("/profiles", { method: "POST", json: p }),
  updateProfile: (id, p) => request(`/profiles/${id}`, { method: "PUT", json: p }),
  deleteProfile: (id) => request(`/profiles/${id}`, { method: "DELETE" }),

  upload: (file, profileId, language, title) => {
    const form = new FormData();
    form.append("file", file);
    form.append("profile_id", profileId);
    form.append("language", language);
    if (title) form.append("title", title);
    return request("/documents", { method: "POST", form });
  },
  records: (profileId) => request("/records" + q({ profile_id: profileId })),
  record: (id, language) => request(`/records/${id}` + q({ language })),
  saveRecord: (id, body, language) => request(`/records/${id}` + q({ language }), { method: "PUT", json: body }),
  deleteRecord: (id) => request(`/records/${id}`, { method: "DELETE" }),
  trends: (profileId) => request(`/profiles/${profileId}/trends`),

  demo: (language, sex) => request("/demo" + q({ language, sex }), { method: "POST" }),
  analyze: (body) => request("/analyze", { method: "POST", json: body }),
  testReminders: (body) => request("/calendar/tests", { method: "POST", json: body, blob: true }),
  calendar: (body) => request("/calendar", { method: "POST", json: body, blob: true }),
};
