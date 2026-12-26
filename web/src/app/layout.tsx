import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Twiggy Genie — AI Food Concierge",
  description:
    "Order food naturally in English or Hinglish with deterministic allergy, diet, budget, and confirmation guardrails over MCP.",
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
