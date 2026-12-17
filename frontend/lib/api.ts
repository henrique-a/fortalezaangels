import { API_URL } from "./config";
import { clearToken, getToken } from "./auth";

export interface ProfileSummary {
  id: number;
  name: string;
  cover_photo_url: string;
}

export interface Photo {
  id: number;
  url: string;
  position: number;
}

export interface ProfileDetail {
  id: number;
  name: string;
  description: string;
  height: string;
  location: string;
  phone: string;
  price: number | null;
  cover_photo_url: string;
  active: boolean;
  photos: Photo[];
  created_at?: string;
  updated_at?: string;
}

export interface AdminProfileSummary extends ProfileSummary {
  active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, body: unknown, message?: string) {
    super(message ?? `Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

export interface RequestOptions {
  method?: string;
  /** JSON-serializable object or FormData (sent as multipart). */
  body?: unknown;
  /** Attach the bearer token and handle 401 as an expired session. */
  admin?: boolean;
}

export const LOGIN_PATH = "/admin/login";

function redirectToLogin(): void {
  if (typeof window !== "undefined") {
    window.location.assign(LOGIN_PATH);
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, admin = false } = options;
  const headers: Record<string, string> = {};
  let payload: BodyInit | undefined;

  if (admin) {
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }

  if (body instanceof FormData) {
    payload = body; // the browser sets the multipart boundary
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const response = await fetch(`${API_URL}${path}`, { method, headers, body: payload });

  if (admin && response.status === 401) {
    clearToken();
    redirectToLogin();
  }

  if (!response.ok) {
    let errorBody: unknown = null;
    try {
      errorBody = await response.json();
    } catch {
      errorBody = null;
    }
    throw new ApiError(response.status, errorBody);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

// Public endpoints
export const getProfiles = () => request<ProfileSummary[]>("/api/profiles");
export const getProfile = (id: number | string) => request<ProfileDetail>(`/api/profiles/${id}`);

// Auth
export const login = (username: string, password: string) =>
  request<TokenResponse>("/api/auth/login", { method: "POST", body: { username, password } });

// Admin endpoints
export const getAdminProfiles = () =>
  request<AdminProfileSummary[]>("/api/admin/profiles", { admin: true });
export const getAdminProfile = (id: number | string) =>
  request<ProfileDetail>(`/api/admin/profiles/${id}`, { admin: true });
export const createProfile = (form: FormData) =>
  request<ProfileDetail>("/api/admin/profiles", { method: "POST", body: form, admin: true });
export const updateProfile = (id: number | string, form: FormData) =>
  request<ProfileDetail>(`/api/admin/profiles/${id}`, { method: "PATCH", body: form, admin: true });
export const deleteProfile = (id: number | string) =>
  request<void>(`/api/admin/profiles/${id}`, { method: "DELETE", admin: true });
