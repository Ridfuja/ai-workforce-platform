import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Workforce Platform",
  description: "Manage your organisation's digital workforce.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
