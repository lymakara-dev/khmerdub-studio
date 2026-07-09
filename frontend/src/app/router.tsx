import { createHashRouter, Navigate } from "react-router-dom";

import { NAVIGATION_ITEMS } from "@/app/navigation";
import { AppLayout } from "@/components/layout/app-layout";

const INITIAL_STATUS_MESSAGE = "Ready";

/**
 * Application route table. Pages are lazy-loaded per Engineering Handbook
 * part 06 (Performance). Hash-based routing is required because the
 * production Electron shell serves the app from file://, which cannot
 * resolve history-API paths.
 */
export const router = createHashRouter([
  {
    path: "/",
    element: (
      <AppLayout
        navigationItems={NAVIGATION_ITEMS}
        statusMessage={INITIAL_STATUS_MESSAGE}
      />
    ),
    children: [
      {
        index: true,
        lazy: async () => ({
          Component: (await import("@/pages/dashboard-page")).DashboardPage,
        }),
      },
      {
        path: "queue",
        lazy: async () => ({
          Component: (await import("@/pages/queue-page")).QueuePage,
        }),
      },
      {
        path: "projects",
        lazy: async () => ({
          Component: (await import("@/pages/projects-page")).ProjectsPage,
        }),
      },
      {
        path: "videos",
        lazy: async () => ({
          Component: (await import("@/pages/videos-page")).VideosPage,
        }),
      },
      {
        path: "timeline",
        lazy: async () => ({
          Component: (await import("@/pages/timeline-page")).TimelinePage,
        }),
      },
      {
        path: "timeline/:videoId",
        lazy: async () => ({
          Component: (await import("@/pages/timeline-video-page")).TimelineVideoPage,
        }),
      },
      {
        path: "export",
        lazy: async () => ({
          Component: (await import("@/pages/export-page")).ExportPage,
        }),
      },
      {
        path: "settings",
        lazy: async () => ({
          Component: (await import("@/pages/settings-page")).SettingsPage,
        }),
      },
      {
        path: "logs",
        lazy: async () => ({
          Component: (await import("@/pages/logs-page")).LogsPage,
        }),
      },
      {
        path: "*",
        element: <Navigate to="/" replace />,
      },
    ],
  },
]);
