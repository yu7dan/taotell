import type { MetadataRoute } from "next";

export const dynamic = "force-static";

import { getQuestions, getStatus } from "@/lib/data";
import { PAGE_ROUTES } from "@/lib/routes";
import { SITE_URL } from "@/lib/seo";

/** Static sitemap: every top-level page plus every question detail page. */
export default function sitemap(): MetadataRoute.Sitemap {
  const status = getStatus();
  const lastModified = status.generated_at;
  const pages = PAGE_ROUTES.map((route) => ({
    // cleanUrls in vercel.json: no trailing slash except the root
    url: `${SITE_URL}${route}`,
    lastModified,
    changeFrequency: "weekly" as const,
    priority: route === "/" ? 1 : route.startsWith("/docs") ? 0.7 : 0.8,
  }));
  const questions = getQuestions().questions.map((question) => ({
    url: `${SITE_URL}/questions/${question.id}`,
    lastModified,
    changeFrequency: "weekly" as const,
    priority: 0.6,
  }));
  return [...pages, ...questions];
}
