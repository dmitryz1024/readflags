import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "@fontsource-variable/unbounded";
import "@fontsource-variable/literata/standard.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Read Flags — книги по настроению",
  description: "Три книги под настроение и их сигналы до чтения: тон, темп, напряжение.",
};

export const viewport: Viewport = {
  themeColor: "#1E4A3B",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body>
        <header className="masthead">
          <Link href="/" className="brand">
            <span className="brand-flag" aria-hidden="true" />
            Read Flags
          </Link>
        </header>
        <main className="page">{children}</main>
      </body>
    </html>
  );
}
