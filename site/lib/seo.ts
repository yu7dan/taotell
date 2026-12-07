import type { Metadata } from "next";

export const SITE_URL = "https://taotell-site.vercel.app";

/** Per-page metadata: one title, one description, one canonical URL, OG/Twitter
 * labels. The root layout supplies the "%s · TaoTell" title template. */
export function pageMetadata({
  title,
  description,
  path,
  type = "website",
}: {
  title: string;
  description: string;
  path: string;
  type?: "website" | "article";
}): Metadata {
  return {
    title,
    description,
    alternates: { canonical: path },
    openGraph: {
      title,
      description,
      url: path,
      siteName: "TaoTell",
      locale: "en_GB",
      type,
    },
    twitter: {
      card: "summary",
      title,
      description,
    },
  };
}
