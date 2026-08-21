import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RazorGrowth Agent — AI Skincare Shopping",
  description:
    "Agent-driven skincare commerce with policy-gated checkout on Razorpay. Razorpay AI Buildathon — AI Growth & Agentic Commerce track.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
