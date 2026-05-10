"use client";

import { clearAccessToken } from "@/lib/auth-storage";
import { showAppToast } from "@/lib/app-toast";

let reauthInFlight = false;

export function isAuthExpiredMessage(message: string) {
  return (
    message.includes("Missing access token") ||
    message.includes("Missing Authorization header") ||
    message.includes("Invalid Authorization header") ||
    message.includes("Invalid or expired token") ||
    message.includes("Session has been logged out") ||
    message.includes("Missing session") ||
    message.includes("Session user mismatch") ||
    message.includes("Account is inactive") ||
    message.includes("Account has expired")
  );
}

function buildReauthMessage(message?: string) {
  if (!message) return "Phiên đăng nhập đã hết hiệu lực. Vui lòng đăng nhập lại.";

  if (message.includes("Session has been logged out")) {
    return "Phát hiện tài khoản đã đăng nhập ở nơi khác. Vui lòng đăng nhập lại.";
  }
  
  if (message.includes("Account is inactive")) {
    return "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ admin.";
  }

  if (message.includes("Account has expired")) {
    return "Tài khoản của bạn đã hết hạn. Vui lòng liên hệ admin để gia hạn.";
  }
  if (
    message.includes("Invalid or expired token") ||
    message.includes("Missing session") ||
    message.includes("Session user mismatch")
  ) {
    return "Phiên đăng nhập đã hết hiệu lực. Vui lòng đăng nhập lại.";
  }

  return "Bạn cần đăng nhập lại để tiếp tục.";
}

export function handleExpiredSession(nextHref?: string, reason?: string) {
  if (typeof window === "undefined") return;

  if (reauthInFlight) return;
  reauthInFlight = true;

  clearAccessToken();

  const toastMessage = buildReauthMessage(reason);
  showAppToast(toastMessage, "error");

  const next = nextHref ? encodeURIComponent(nextHref) : encodeURIComponent("/");
  const target = `/?login=1&next=${next}&reason=session-expired`;

  window.setTimeout(() => {
    window.location.href = target;
  }, 250);
}

export function resetReauthState() {
  reauthInFlight = false;
}