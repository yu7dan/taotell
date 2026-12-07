import type { Metadata } from "next";

import { SiteFooter } from "@/components/footer";
import { SiteHeader } from "@/components/site-header";

import "./globals.css";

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
      { url: "/assets/logo.svg", type: "image/svg+xml" },
      { url: "/assets/logo.png", sizes: "512x512", type: "image/png" },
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
        <div className="page">
          <SiteHeader />
          <main className="main" id="main">
            <div className="wrap">{children}</div>
          </main>
          <SiteFooter />
        </div>
      </body>
    </html>
  );
}
