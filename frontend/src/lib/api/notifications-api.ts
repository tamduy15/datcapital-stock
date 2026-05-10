import { getAccessToken } from "@/lib/auth-storage";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://api.datcap.com.vn/api/v1";

export type NotificationItem = {
  id: string;
  type:
    | "admin_message"
    | "account_expiry"
    | "account_extended"
    | "account_status"
    | "account_security"
    | "watchlist_signal"
    | "watchlist_target"
    | "watchlist_risk"
    | "market_index"
    | "market_view"
    | "market_breadth"
    | "market_sector"
    | "session";
  title: string;
  message: string;
  href: string | null;
  level: "info" | "success" | "warning" | "danger";
  is_read: boolean;
  created_at: string;
  created_by: string | null;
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

export async function getNotifications(limit = 20): Promise<{
  items: NotificationItem[];
  unread_count: number;
}> {
  const response = await fetch(`${API_BASE_URL}/notifications?limit=${limit}`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không tải được thông báo"));
  }

  return response.json();
}

export async function getUnreadNotificationCount(): Promise<{
  unread_count: number;
}> {
  const response = await fetch(`${API_BASE_URL}/notifications/unread-count`, {
    method: "GET",
    cache: "no-store",
    headers: {
      Authorization: `Bearer ${getAccessToken()}`,
    },
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không tải được số thông báo chưa đọc"));
  }

  return response.json();
}

export async function markNotificationRead(notificationId: string) {
  const response = await fetch(`${API_BASE_URL}/notifications/${notificationId}/read`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không đánh dấu đã đọc được"));
  }

  return response.json();
}

export async function markAllNotificationsRead() {
  const response = await fetch(`${API_BASE_URL}/notifications/read-all`, {
    method: "POST",
    cache: "no-store",
    headers: getAuthHeaders(),
  });

  if (!response.ok) {
    throw new Error(await extractApiError(response, "Không đánh dấu tất cả đã đọc được"));
  }

  return response.json();
}