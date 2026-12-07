/**
 * Test-only resolver: the app imports `./canonical` (the way a bundler
 * expects), but Node needs a file extension. This hook retries a failed
 * relative resolution with `.ts`, so the tests exercise the exact files the
 * Next build consumes without adding extensions to app imports.
 */

import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, nextResolve) {
    try {
      return nextResolve(specifier, context);
    } catch (error) {
      const relative = specifier.startsWith("./") || specifier.startsWith("../");
      if (relative && !/\.[a-z0-9]+$/i.test(specifier)) {
        return nextResolve(`${specifier}.ts`, context);
      }
      throw error;
    }
  },
});
