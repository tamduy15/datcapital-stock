import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AppToastHost } from "@/components/ui/app-toast-host";

const inter = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "DatCapital Stock",
  description: "Hệ thống tín hiệu Mua đáy – Bán đỉnh",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body className={inter.variable}>
        <div className="bg-fixed-stage" />
        {children}
        <AppToastHost />
      </body>
    </html>
  );
}