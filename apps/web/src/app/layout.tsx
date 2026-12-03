import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ArchMind",
  description: "First-draft house layouts with basic rule checks and an indicative partial estimate. Concept only, not for construction.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
