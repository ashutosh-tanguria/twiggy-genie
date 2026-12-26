import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie V3.0.1 — Agentic Food Concierge",
  description:
    "Constraint-aware Indian food concierge over MCP with deterministic SafeCart, Meal Optimizer, What-If reasoning, and ConfirmLock.",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon-192.svg", apple: "/icon-192.svg" },
};

export const viewport: Viewport = {
  themeColor: "#EA580C",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-ivory text-charcoal font-sans antialiased selection:bg-orange-200 selection:text-charcoal">
        {children}
      </body>
    </html>
  );
}
