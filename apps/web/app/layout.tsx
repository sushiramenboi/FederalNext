import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Govtracts | Federal contract intelligence",
  description: "Find federal Cyber/IT opportunities from SAM.gov, research awards from USAspending.gov and track contracts nearing their end dates.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
