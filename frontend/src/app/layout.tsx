import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro, Noto_Serif } from "next/font/google";

import { cn } from "@/lib/utils";

import "./globals.css";

// Be Vietnam Pro: thiết kế cho tiếng Việt, dấu chồng (ệ, ở, ữ) cân và rõ ở cỡ chữ nhỏ.
const sans = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
  display: "swap",
});

// Nguyên văn hợp đồng hiện bằng chữ có chân, như văn bản in.
const serif = Noto_Serif({
  subsets: ["latin", "vietnamese"],
  variable: "--font-serif",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "Rà soát hợp đồng", template: "%s | Rà soát hợp đồng" },
  description: "Rà soát rủi ro hợp đồng cho Phòng Pháp chế, Tập đoàn X.",
  robots: { index: false, follow: false },
};

// Màu thanh trình duyệt trên điện thoại = màu nền (--background trong globals.css).
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f8f9fa" },
    { media: "(prefers-color-scheme: dark)", color: "#111419" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={cn(sans.variable, serif.variable)}>
      <body>{children}</body>
    </html>
  );
}
