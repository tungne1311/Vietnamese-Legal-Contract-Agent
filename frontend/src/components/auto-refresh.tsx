"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Khi còn việc chạy ở máy chủ (rà soát, đọc bản scan), tải lại dữ liệu của trang mỗi `seconds` giây
 * để cập nhật trạng thái. Dừng khi tab bị ẩn; tắt hẳn khi không còn gì chạy (`active` = false).
 */
export function AutoRefresh({ active, seconds = 10 }: { active: boolean; seconds?: number }) {
  const router = useRouter();
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, seconds * 1000);
    return () => window.clearInterval(timer);
  }, [active, seconds, router]);
  return null;
}
