import type { Metadata } from "next";

import "./globals.css";
// The Lumen theme is scoped to `.lumen-theme` (the board and docs route
// groups), so this import cannot change a page that keeps the legacy shell.
import "./lumen.css";

export const metadata: Metadata = {
  title: {
    default: "TaoTell — a public forecast record for Bittensor",
    template: "%s · TaoTell",
  },
  description:
    "TaoTell is a Bittensor subnet where miners forecast concrete, dated facts and every forecast is scored against a pinned block or a closed candle. Testnet NetUID 674, no funds.",
  metadataBase: new URL("https://taotell-site.vercel.app"),
  applicationName: "TaoTell",
  // The logo stays at /assets/logo.png (and the SVG next to it): old pages,
  // shared links and the HackQuest draft all point at that exact path.
  icons: {
    icon: [
      { url: "/assets/logo.svg?v=3", type: "image/svg+xml" },
      { url: "/assets/logo-16.png?v=3", sizes: "16x16", type: "image/png" },
      { url: "/assets/logo-32.png?v=3", sizes: "32x32", type: "image/png" },
      { url: "/assets/logo-48.png?v=3", sizes: "48x48", type: "image/png" },
      { url: "/assets/logo.png?v=3", sizes: "512x512", type: "image/png" },
    ],
  },
  openGraph: {
    siteName: "TaoTell",
    locale: "en_GB",
    type: "website",
    title: "TaoTell — a public forecast record for Bittensor",
    description:
      "TaoTell is a Bittensor subnet where miners forecast concrete, dated facts and every forecast is scored against a pinned block or a closed candle. Testnet NetUID 674, no funds.",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a className="sr-only" href="#main">
          Skip to content
        </a>
        {children}
      </body>
    </html>
  );
}
