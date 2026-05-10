import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export type AdminUserItem = {
  id: string;
  full_name: string | null;
  phone: string | null;
  username: string;
  role: string | null;
  created_at: string | null;
  expires_at: string | null;
  is_active: boolean;
  status_label: string;
};

function getAuthHeaders() {
  const token = getAccessToken();
  if (!token) {
    throw new Error("Missing access token");
  }

  return {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
}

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

export async function getAdminUsers(): Promise<{ items: AdminUserItem[] }> {
  const response = await fetch(`${API_BASE_URL}/admin/users`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không tải được danh sách tài khoản"));
  }

  return response.json();
}

export async function createAdminUser(payload: {
  full_name?: string | null;
  phone?: string | null;
  username: string;
  password: string;
  role: string;
  duration_value: number;
  duration_unit: string;
}) {
  const response = await fetch(`${API_BASE_URL}/admin/users`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không tạo được tài khoản"));
  }

  return response.json();
}

export async function updateAdminUser(
  userId: string,
  payload: {
    full_name?: string | null;
    phone?: string | null;
    role: string;
    expires_at?: string | null;
    is_active: boolean;
  }
) {
  const response = await fetch(`${API_BASE_URL}/admin/users/${userId}`, {
    method: "PATCH",
    cache: "no-store",
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không cập nhật được tài khoản"));
  }

  return response.json();
}

export async function resetAdminUserPassword(userId: string, newPassword: string) {
  const response = await fetch(`${API_BASE_URL}/admin/users/${userId}/reset-password`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
    body: JSON.stringify({ new_password: newPassword }),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không đặt lại được mật khẩu"));
  }

  return response.json();
}

export async function extendAdminUser(
  userId: string,
  payload: {
    duration_value: number;
    duration_unit: string;
  }
) {
  const response = await fetch(`${API_BASE_URL}/admin/users/${userId}/extend`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không gia hạn được tài khoản"));
  }

  return response.json();
}

export async function toggleAdminUserActive(userId: string) {
  const response = await fetch(`${API_BASE_URL}/admin/users/${userId}/toggle-active`, {
    method: "POST",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không đổi trạng thái được tài khoản"));
  }

  return response.json();
}

export async function deleteAdminUser(userId: string) {
  const response = await fetch(`${API_BASE_URL}/admin/users/${userId}`, {
    method: "DELETE",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không xóa được tài khoản"));
  }

  return response.json();
}