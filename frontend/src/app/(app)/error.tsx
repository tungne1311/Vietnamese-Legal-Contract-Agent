"use client";

import { AlertCircleIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";

/**
 * Lỗi khi dựng trang (thường là backend không trả lời). Không hiện chi tiết lỗi: thông điệp có thể
 * chứa nội dung hợp đồng; chi tiết nằm trong log máy chủ, tra theo mã `digest`.
 */
export default function AppError({ error, retry }: { error: unknown; retry: () => void }) {
  const digest =
    error && typeof error === "object" && "digest" in error && typeof error.digest === "string"
      ? error.digest
      : null;
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <AlertCircleIcon />
        </EmptyMedia>
        <EmptyTitle>Không tải được trang</EmptyTitle>
        <EmptyDescription>
          Máy chủ không trả lời hoặc đang lỗi. Thử lại sau ít phút; vẫn lỗi thì báo quản trị
          {digest ? ` kèm mã ${digest}` : ""}.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button variant="outline" onClick={() => retry()}>
          Thử lại
        </Button>
      </EmptyContent>
    </Empty>
  );
}
