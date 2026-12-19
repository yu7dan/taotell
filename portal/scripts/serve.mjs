#!/usr/bin/env node
// Local stand-in for the deployment: serves dist/ with the SPA fallback and
// runs the functions in api/ the way the host does.
//
//   npm run build && node scripts/serve.mjs [port]
import { createReadStream, existsSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";

const root = join(import.meta.dirname, "..");
const dist = join(root, "dist");
const port = Number(process.argv[2] || 4173);
const types = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".gz": "application/gzip" };

createServer(async (req, res) => {
  const url = new URL(req.url, `http://${req.headers.host}`);
  if (url.pathname.startsWith("/api/")) {
    const name = url.pathname.slice(5).replace(/[^a-z0-9_-]/gi, "");
    const file = join(root, "api", `${name}.js`);
    if (name.startsWith("_") || !existsSync(file)) {
      res.statusCode = 404;
      return res.end("no such function");
    }
    req.query = Object.fromEntries(url.searchParams);
    req.headers["x-forwarded-proto"] = "http";
    const module = await import(`${file}?t=${statSync(file).mtimeMs}`);
    return module.default(req, res);
  }
  let file = normalize(join(dist, decodeURIComponent(url.pathname)));
  if (!file.startsWith(dist)) file = dist;
  if (!existsSync(file) || statSync(file).isDirectory()) {
    const index = join(file, "index.json");
    file = url.pathname.startsWith("/data/") ? (existsSync(index) ? index : "") : join(dist, "index.html");
  }
  if (!file || !existsSync(file)) {
    res.statusCode = 404;
    return res.end("not found");
  }
  res.setHeader("content-type", types[extname(file)] || "application/octet-stream");
  createReadStream(file).pipe(res);
}).listen(port, "127.0.0.1", () => console.log(`http://127.0.0.1:${port}`));
