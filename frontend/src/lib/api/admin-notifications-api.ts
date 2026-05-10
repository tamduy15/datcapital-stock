import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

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

export async function sendAdminNotification(payload: {
  recipient_mode: "single" | "all";
  user_id?: string | null;
  title: string;
  message: string;
  href?: string | null;
  level: "info" | "success" | "warning" | "danger";
}) {
  const response = await fetch(`${API_BASE_URL}/admin/notifications/send`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không gửi được thông báo"));
  }

  return response.json();
}

export type AdminSentNotificationItem = {
  id: string;
  type: "admin_message" | "account_expiry" | "account_extended" | "session";
  title: string;
  message: string;
  href: string | null;
  level: "info" | "success" | "warning" | "danger";
  is_read: boolean;
  created_at: string;
  created_by: string | null;
};

export async function getAdminNotificationHistory(limit = 50): Promise<{
  items: AdminSentNotificationItem[];
}> {
  const response = await fetch(`${API_BASE_URL}/admin/notifications/history?limit=${limit}`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không tải được lịch sử thông báo"));
  }

  return response.json();
}