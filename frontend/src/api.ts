import type { User } from "./types";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api";
const TOKEN_KEY = "school_token";

export const getToken = (): string | null => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null): void => {
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
};

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

function detailToMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join("; ");
  }
  if (detail && typeof detail === "object") {
    const o = detail as { message?: unknown; errors?: { row: number; message: string }[] };
    const head = typeof o.message === "string" ? o.message : "Có lỗi xảy ra";
    if (Array.isArray(o.errors) && o.errors.length > 0) {
      return `${head}: ` + o.errors.slice(0, 5).map((e) => `dòng ${e.row}: ${e.message}`).join("; ");
    }
    return head;
  }
  return "Có lỗi xảy ra";
}

async function request<T>(
  method: string,
  path: string,
  options: { json?: unknown; body?: BodyInit } = {},
): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined = options.body;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { method, headers, body });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ. Hãy kiểm tra backend đã chạy chưa.");
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && token) {
      setToken(null);
      window.dispatchEvent(new Event("auth:logout"));
    }
    throw new ApiError(res.status, detailToMessage(data?.detail), data?.detail);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, json?: unknown) => request<T>("POST", path, { json }),
  put: <T>(path: string, json?: unknown) => request<T>("PUT", path, { json }),
  patch: <T>(path: string, json?: unknown) => request<T>("PATCH", path, { json }),
  del: <T = void>(path: string) => request<T>("DELETE", path),

  login: (email: string, password: string) =>
    request<{ access_token: string; user: User }>("POST", "/auth/login", {
      body: new URLSearchParams({ username: email, password }),
    }),

  upload: <T>(path: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<T>("POST", path, { body: form });
  },

  async download(path: string, filename: string): Promise<void> {
    const token = getToken();
    const res = await fetch(`${API_URL}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, "Không tải được file");
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};
