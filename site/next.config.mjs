/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static HTML/CSS/JS on Vercel. No server, no database, no runtime data call:
  // every page is rendered at build time from ../build/*.json.
  output: "export",
  trailingSlash: false,
  images: { unoptimized: true },
  // The local preview is opened at 127.0.0.1, not localhost; without this the
  // dev server refuses its own client resources cross-origin and the pages
  // render but never hydrate. It only affects `next dev` — the static export
  // this site ships is unaffected.
  allowedDevOrigins: ["127.0.0.1"],
  // No floating dev indicator in the preview: the badge is a Next development
  // artefact, not part of the page, and it reads as site chrome to a viewer.
  // Dev-only — the static export is unaffected.
  devIndicators: false,
  // The design system is plain CSS with a token layer (app/globals.css); there
  // is no CSS framework to configure.
};

export default nextConfig;
