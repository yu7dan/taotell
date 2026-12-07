import type { MetadataRoute } from "next";

export const dynamic = "force-static";

import { SITE_URL } from "@/lib/seo";

/** Static robots.txt. Everything is public; the sitemap carries the route list. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/" }],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
