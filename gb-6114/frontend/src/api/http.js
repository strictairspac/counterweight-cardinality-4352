import { clearSession, session } from "../stores/session.js";

export class ApiError extends Error {
  constructor(message, data = {}) {
    super(message);
    this.name = "ApiError";
    this.status = data.status;
    this.code = data.code;
    this.detail = data.detail;
    this.problems = data.problems || data.detail?.problems || [];
    this.conflicts = data.conflicts || data.detail?.conflicts || [];
    Object.assign(this, data);
  }
}

export async function request(path, {method = "GET", data, raw = false, signal} = {}) {
  const headers = new Headers();
  const current = session();
  if (current) headers.set("Authorization", `Bearer ${current.token}`);
  if (data !== undefined) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api${path}`, {method, headers, signal, body: JSON.stringify(data)});
  if (response.ok) return raw ? response : response.json();
  const error = await response.json().catch(() => ({}));
  if (response.status === 401 && current) {
    clearSession();
    window.dispatchEvent(new Event("sessionchange"));
  }
  const detail = error.detail;
  let message;
  if (Array.isArray(detail)) {
    message = detail.map(entry => entry.msg).join("；");
  } else if (detail && typeof detail === "object") {
    message = detail.message || detail.msg || JSON.stringify(detail);
  } else {
    message = detail || `请求失败（${response.status}）`;
  }
  throw new ApiError(message, {
    status: response.status,
    code: error.code || (detail && typeof detail === "object" ? detail.code : undefined),
    detail,
    problems: error.problems,
    conflicts: error.conflicts,
  });
}
