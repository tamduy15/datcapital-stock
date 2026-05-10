import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export type AuthUser = {
  id: string;
  full_name: string | null;
  phone: string | null;
  username: string;
  role: string | null;
  expires_at: string | null;
  is_active: boolean;
};

export type LoginResponse = {
  access_token: string;
  token_type: string;
  user: AuthUser;
};

async function extractApiError(response: Response, fallback: string) {
  const text = await response.text();

  try {
    const parsed = JSON.parse(text);
    if (parsed?.detail && typeof parsed.detail === "string") {
      return parsed.detail;
    }
  } catch {}

  return text || fallback;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const response = await fetch(`${API_BASE_URL}/auth/login`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    cache: "no-store",
    body: JSON.stringify({ username, password }),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Đăng nhập thất bại"));
  }

  return response.json();
}

export async function getMe(): Promise<AuthUser> {
  const token = getAccessToken();
  if (!token) {
    throw new Error("Missing access token");
  }

  const response = await fetch(`${API_BASE_URL}/auth/me`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không lấy được thông tin tài khoản"));
  }

  return response.json();
}

export async function changePassword(currentPassword: string, newPassword: string) {
  const token = getAccessToken();
  if (!token) {
    throw new Error("Missing access token");
  }

  const response = await fetch(`${API_BASE_URL}/auth/change-password`, {
    method: "POST",
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Đổi mật khẩu thất bại"));
  }

  return response.json();
}

export async function logout() {
  const token = getAccessToken();
  if (!token) {
    return { ok: true };
  }

  const response = await fetch(`${API_BASE_URL}/auth/logout`, {
    method: "POST",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Đăng xuất thất bại"));
  }

  return response.json();
}