// Thin wrapper around fetch: adds the JWT, builds query strings and turns every failure
// (network, 4xx, 5xx, FastAPI validation errors) into one ApiError with a readable message.
const BASE = import.meta.env.VITE_API_URL || "";
const TOKEN_KEY = "qc_token";

let token = localStorage.getItem(TOKEN_KEY);

export function setToken(value) {
  token = value;
  if (value) localStorage.setItem(TOKEN_KEY, value);
  else localStorage.removeItem(TOKEN_KEY);
}

export const getToken = () => token;

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function describe(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: ["body","price"], msg: "..."}]
    return detail
      .map((d) => `${(d.loc || []).filter((p) => p !== "body" && p !== "query").join(".")}: ${d.msg}`)
      .join("; ");
  }
  if (detail && typeof detail === "object" && detail.message) return detail.message;
  return `Request failed (${status})`;
}

export async function api(path, { method = "GET", body, params, signal } = {}) {
  let url = BASE + path;
  if (params) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "" && v !== false) qs.set(k, String(v));
    });
    const s = qs.toString();
    if (s) url += "?" + s;
  }
  let res;
  try {
    res = await fetch(url, {
      method,
      signal,
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError(0, "Cannot reach the server. Is the backend running?");
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    if (res.status === 401 && token) window.dispatchEvent(new Event("qc:unauthorized"));
    throw new ApiError(res.status, describe(data?.detail, res.status));
  }
  return data;
}

// Product pictures from the API are relative (/api/placeholder.svg?...); point them at the API origin.
export const imgSrc = (url) => (url && url.startsWith("/api") ? BASE + url : url);
