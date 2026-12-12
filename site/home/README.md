# TaoTell landing page (Lumen template)

Static landing page for TaoTell, the forecasting competition on Bittensor
testnet NetUID 674.

In the shipped site this page is the root document. `scripts/build-home.mjs`
copies everything except `index.html` to `out/lumen/` and writes the stamped
page to `out/index.html`, so the page's absolute `/lumen/...` asset paths work
in the Next static export. To preview it, build the site and serve `out/`
(`cd site && npm run build && npx serve out`) — opening `index.html` from the
filesystem will not resolve `/lumen/...`.

## Self-hosted everything

No request leaves the origin at runtime:

| What | Version | Served from |
| --- | --- | --- |
| GSAP (+ ScrollTrigger, SplitText) | 3.13.0 | `vendor/gsap/` |
| Lenis | 1.3.4 | `vendor/lenis/` |
| Three.js (+ EffectComposer, RenderPass, UnrealBloomPass, OutputPass and their shader/pass dependencies) | 0.170.0 | `vendor/three/` |
| Geist 400/500/600, Geist Mono 400, Instrument Serif italic | Google Fonts latin + latin-ext woff2 | `fonts/`, declared by `@font-face` in `css/style.css` |

`index.html` carries an import map for `three` and `three/addons/` pointing at
`/lumen/vendor/three/`. The footer prints a small `<time datetime>` build stamp
that `build-home.mjs` fills from `build/status.json` (`__BUILD_STAMP__`).

## Credits and license

This page is built on the **Lumen** SaaS landing page template by Vantle
(https://vantle.studio), MIT licensed. The template license is retained in
[`LICENSE-LUMEN`](LICENSE-LUMEN) and applies to the design, CSS, Three.js scene
and motion code.

Changes from the template are content-only: copy, data, links, section
content and the small inline mini-UI datasets. The design, layout,
GSAP/Lenis choreography and the procedural Three.js chrome core / ring /
particle scene are unchanged. The template's visible credit badge
(`aside.promo`) has been removed; this notice and `LICENSE-LUMEN` satisfy the
MIT attribution requirement. The only structural edits for the site build are
asset/link paths (relative to `/lumen/`), the self-hosted vendor and font
files, and the footer build stamp.

## Snapshot

Figures shown on the page are the 12 Dec 2026 read-only snapshot: 30
questions, 6 miners, 80 records, 4 settled questions, 24 scored forecasts and
7 calibration bins. They are static copy, not live counters.
