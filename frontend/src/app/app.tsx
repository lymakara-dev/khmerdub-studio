import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";

import { queryClient } from "@/app/query-client";
import { router } from "@/app/router";
import { useThemeEffect } from "@/hooks/use-theme";

/** Application root. Mounts global providers and the router. */
export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeEffect />
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

/**
 * Applies the ADR-0019 `ui_theme` setting as a `dark` class on the
 * document root for the whole app's lifetime, not only while the
 * Settings page is mounted. A separate component (rather than calling
 * `useThemeEffect` directly in `App`) because it needs the
 * `QueryClientProvider` context above it — a provider's own component body
 * renders outside the context it establishes.
 */
function ThemeEffect() {
  useThemeEffect();
  return null;
}
