import type { Metadata } from "next";
import type { ReactNode } from "react";
import Footer from "@/components/Footer";
import "./globals.css";

export const metadata: Metadata = {
  title: "Model Listing Site",
  description: "Browse models and contact them through WhatsApp.",
};

export const viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-screen flex-col overflow-x-hidden bg-white text-gray-900">
        <main className="flex-1">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
