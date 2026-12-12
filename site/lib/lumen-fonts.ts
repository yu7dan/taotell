/** The Lumen type stack: Geist for UI, Geist Mono for ids, dates and tables,
 * Instrument Serif for the italic accents.
 *
 * `next/font` fetches and self-hosts the three families at build time, so the
 * exported site serves them from `/_next/static/media` and no page loads a
 * third-party font stylesheet at runtime. Each face exposes a CSS variable;
 * `lumenFontClass` puts all three on the `.lumen-theme` wrapper, and
 * `app/lumen.css` reads them for `--font`, `--mono` and `--serif`.
 */

import { Geist, Geist_Mono, Instrument_Serif } from "next/font/google";

export const lumenSans = Geist({
  subsets: ["latin"],
  display: "swap",
  variable: "--lumen-sans",
});

export const lumenMono = Geist_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--lumen-mono",
});

export const lumenSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
  display: "swap",
  variable: "--lumen-serif",
});

/** Every generated font class, for the theme wrapper. */
export const lumenFontClass = [
  lumenSans.variable,
  lumenMono.variable,
  lumenSerif.variable,
].join(" ");
