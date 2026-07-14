import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";

import { queryClient } from "@/app/query-client";
import { router } from "@/app/router";
import { useBackendConnectionEvents } from "@/hooks/use-backend-health";
import { useThemeEffect } from "@/hooks/use-theme";

/** Application root. Mounts global providers and the router. */
export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeEffect />
      <BackendConnectionEffect />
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

/**
 * Invalidates the whole query cache on `backend.connected` for the app's
 * entire lifetime, not only while one particular page happens to be
 * mounted (Phase 25 QA fix — see `useBackendConnectionEvents`'s own
 * docstring). Same "needs `QueryClientProvider` context, mounted
 * globally, renders nothing" shape as `ThemeEffect` above.
 */
function BackendConnectionEffect() {
  useBackendConnectionEvents();
  return null;
}
