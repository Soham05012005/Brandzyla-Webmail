import type { Metadata, Viewport } from "next";
import { PwaRuntime } from "@/features/pwa/PwaRuntime";
import { themeBootstrap } from "@/features/preferences/model";
import "./theme.css";
import "./globals.css";
import "./workspace.css";

export const metadata: Metadata = {
  title: "Brandzyla Mail",
  description: "Your Brandzyla Mail inbox and workspace.",
  icons: { apple: { url: "/pwa/apple-touch-icon.png", sizes: "180x180", type: "image/png" } },
  appleWebApp: { capable: true, title: "Brandzyla Mail", statusBarStyle: "default" },
};

export const viewport: Viewport = {
  interactiveWidget: "resizes-content",
  themeColor: "#101d30",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="antialiased" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: themeBootstrap }} /></head>
      <body><PwaRuntime>{children}</PwaRuntime></body>
    </html>
  );
}
