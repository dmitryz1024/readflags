import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/manrope";
import "./globals.css";

export const metadata: Metadata = {
  title: "Read Flags",
  description: "Подбор книг по настроению",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body>
        <main className="mx-auto w-full max-w-5xl px-5 pb-16 sm:px-8">
          <div className="brand"><span aria-hidden="true" />Read Flags</div>
          {children}
        </main>
      </body>
    </html>
  );
}
