import { fileURLToPath, URL } from "node:url";

import { defineConfig } from "vitest/config";

/**
 * Vitest configuration per ADR-0006 (frontend test stack).
 *
 * Two projects mirror the two TypeScript programs:
 * - `renderer`: React/renderer code under `src/`, tested in jsdom with
 *   React Testing Library (tsconfig.app.json).
 * - `electron-main`: Electron main-process modules under `electron/`,
 *   tested in the node environment with the `electron` module mocked
 *   (electron/tsconfig.json; typechecked by tsconfig.test.json).
 *
 * `npm test` runs `vitest run`: a single headless pass, no watch mode.
 */
export default defineConfig({
  test: {
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/**/*.test.{ts,tsx}",
        "src/main.tsx",
        "src/vite-env.d.ts",
      ],
      thresholds: {
        lines: 70,
        functions: 70,
        branches: 70,
        statements: 70,
      },
    },
    projects: [
      {
        resolve: {
          alias: {
            "@": fileURLToPath(new URL("./src", import.meta.url)),
          },
        },
        test: {
          name: "renderer",
          environment: "jsdom",
          include: ["src/**/*.test.{ts,tsx}"],
        },
      },
      {
        test: {
          name: "electron-main",
          environment: "node",
          include: ["electron/**/*.test.ts"],
          exclude: ["electron/dist/**"],
        },
      },
    ],
  },
});
