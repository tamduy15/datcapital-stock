export type AppToastType = "success" | "error" | "info";

export function showAppToast(message: string, type: AppToastType = "info") {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent("app-toast", {
      detail: { message, type },
    })
  );
}