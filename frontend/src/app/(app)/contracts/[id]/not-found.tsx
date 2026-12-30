import { FileQuestionIcon } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { HOME_PATH } from "@/lib/auth/paths";

/**
 * Mã hợp đồng sai, hợp đồng đã xóa, hoặc của chuyên viên khác (backend trả 404 cho cả ba, không để
 * lộ hợp đồng nào có thật) — cho cả trang so sánh phiên bản và nhật ký của hợp đồng (việc 7.3).
 */
export default function ContractNotFound() {
  return (
    <Empty className="border">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <FileQuestionIcon />
        </EmptyMedia>
        <EmptyTitle>
          <h1>Không tìm thấy hợp đồng</h1>
        </EmptyTitle>
        <EmptyDescription>
          Hợp đồng không có hoặc đã bị xóa — hoặc do chuyên viên khác phụ trách: chuyên viên chỉ mở được hợp đồng mình
          tải lên.
        </EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button render={<Link href={HOME_PATH} />} nativeButton={false} variant="outline">
          Về danh sách hợp đồng
        </Button>
      </EmptyContent>
    </Empty>
  );
}
