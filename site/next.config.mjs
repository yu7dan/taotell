/** @type {import('next').NextConfig} */
const nextConfig = {
  // Static HTML/CSS/JS on Vercel. No server, no database, no runtime data call:
  // every page is rendered at build time from ../build/*.json.
  output: "export",
  trailingSlash: false,
  images: { unoptimized: true },
  // The design system is plain CSS with a token layer (app/globals.css); there
  // is no CSS framework to configure.
};

export default nextConfig;
