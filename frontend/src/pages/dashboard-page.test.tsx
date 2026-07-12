/**
 * Dashboard page tests (ADR-0006: jsdom + React Testing Library; ADR-0020
 * WP-3). The service layer is mocked; the TanStack Query hooks run for
 * real, covering the three panels (recent projects, queue activity,
 * system health) — each metric they render, and each panel's own
 * loading/error state. This codebase has no `@testing-library/jest-dom`,
 * so assertions use native DOM reads (`getAttribute`, `textContent`)
 * instead of `toHaveAttribute`/`toBeInTheDocument`.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DashboardPage } from "@/pages/dashboard-page";
import { ApiError } from "@/services/api-error";
import { listProjectRecords } from "@/services/project-service";
import { getQueueStatus } from "@/services/queue-service";
import { getSystemMetrics } from "@/services/system-service";
import type { Project } from "@/types/project";
import type { QueueStatus } from "@/types/queue";
import type { SystemMetrics } from "@/types/system";

vi.mock("@/services/project-service", () => ({
  listProjectRecords: vi.fn(),
}));

vi.mock("@/services/queue-service", () => ({
  getQueueStatus: vi.fn(),
}));

vi.mock("@/services/system-service", () => ({
  getSystemMetrics: vi.fn(),
}));

const listProjectRecordsMock = vi.mocked(listProjectRecords);
const getQueueStatusMock = vi.mocked(getQueueStatus);
const getSystemMetricsMock = vi.mocked(getSystemMetrics);

function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: "project-1",
    name: "Demo Project",
    rootPath: "/media/demo",
    description: null,
    thumbnailPath: null,
    lastOpenedAt: "2026-07-10T09:00:00Z",
    createdAt: "2026-07-01T09:00:00Z",
    updatedAt: "2026-07-10T09:00:00Z",
    ...overrides,
  };
}

const emptyQueueStatus: QueueStatus = {
  countsByStatus: {},
  runningJobIds: {},
  waitingCount: 0,
};

function makeMetrics(overrides: Partial<SystemMetrics> = {}): SystemMetrics {
  return {
    cpuLoadRatio: 0.42,
    ramFreeBytes: 2 * 1024 ** 3,
    diskFreeBytes: 100 * 1024 ** 3,
    diskTotalBytes: 500 * 1024 ** 3,
    gpuAvailable: true,
    vramFreeBytes: 3 * 1024 ** 3,
    vramTotalBytes: 8 * 1024 ** 3,
    queueCountsByStatus: { waiting: 2, running: 1 },
    queueRunningJobIds: { ai: ["job-1"] },
    queueWaitingCount: 2,
    providerLatency: [
      {
        providerId: "faster-whisper",
        stage: "speech_recognition",
        averageDurationMs: 1234.5,
        sampleCount: 7,
      },
    ],
    ...overrides,
  };
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("loading states", () => {
  it("shows a loading placeholder for each panel before data arrives", () => {
    listProjectRecordsMock.mockReturnValue(new Promise(() => undefined));
    getQueueStatusMock.mockReturnValue(new Promise(() => undefined));
    getSystemMetricsMock.mockReturnValue(new Promise(() => undefined));

    renderPage();

    const statuses = screen.getAllByRole("status");
    expect(statuses).toHaveLength(3);
    expect(screen.getByText("Loading recent projects…")).not.toBeNull();
    expect(screen.getByText("Loading queue activity…")).not.toBeNull();
    expect(screen.getByText("Loading system health…")).not.toBeNull();
  });
});

describe("error states", () => {
  it("shows a retry action when the recent projects panel fails to load", async () => {
    listProjectRecordsMock
      .mockRejectedValueOnce(
        new ApiError({
          code: "BACKEND_UNREACHABLE",
          message: "The backend could not be reached.",
          recoverable: true,
        }),
      )
      .mockResolvedValueOnce([makeProject()]);
    getQueueStatusMock.mockResolvedValue(emptyQueueStatus);
    getSystemMetricsMock.mockResolvedValue(makeMetrics());

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("recent projects could not be loaded");

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await screen.findByText("Demo Project");
  });

  it("shows a retry action when the queue activity panel fails to load", async () => {
    listProjectRecordsMock.mockResolvedValue([]);
    getQueueStatusMock.mockRejectedValueOnce(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    getSystemMetricsMock.mockResolvedValue(makeMetrics());

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("queue status could not be loaded");
  });

  it("shows a retry action when the system health panel fails to load", async () => {
    listProjectRecordsMock.mockResolvedValue([]);
    getQueueStatusMock.mockResolvedValue(emptyQueueStatus);
    getSystemMetricsMock.mockRejectedValueOnce(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );

    renderPage();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("System health could not be loaded");
  });
});

describe("recent projects panel", () => {
  beforeEach(() => {
    getQueueStatusMock.mockResolvedValue(emptyQueueStatus);
    getSystemMetricsMock.mockResolvedValue(makeMetrics());
  });

  it("renders the most recently opened projects with a link to the full list", async () => {
    listProjectRecordsMock.mockResolvedValue([makeProject()]);

    renderPage();

    await screen.findByText("Demo Project");
    const link = screen.getByRole("link", { name: "View all projects" });
    expect(link.getAttribute("href")).toBe("/projects");
  });

  it("shows an empty state with a create-project link when there are no projects", async () => {
    listProjectRecordsMock.mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText("No projects yet")).not.toBeNull();
    const link = screen.getByRole("link", { name: "Create your first project" });
    expect(link.getAttribute("href")).toBe("/projects");
  });
});

describe("queue activity panel", () => {
  beforeEach(() => {
    listProjectRecordsMock.mockResolvedValue([]);
    getSystemMetricsMock.mockResolvedValue(makeMetrics());
  });

  it("renders queue occupancy and links to the full queue page", async () => {
    getQueueStatusMock.mockResolvedValue({
      countsByStatus: { waiting: 2, running: 1 },
      runningJobIds: { ai: ["job-1"] },
      waitingCount: 2,
    });

    renderPage();

    // Scoped to this panel's region: the System health panel also reports
    // a "waiting to run" figure (from the metrics payload's own queue
    // throughput fields), so an unscoped query would be ambiguous.
    const region = await screen.findByRole("region", { name: "Queue activity" });
    await waitFor(() => {
      expect(region.textContent).toContain("2 waiting to run");
    });
    expect(region.textContent).toContain("ai pipeline: 1 running");
    const link = screen.getByRole("link", { name: "View queue" });
    expect(link.getAttribute("href")).toBe("/queue");
  });
});

describe("system health panel", () => {
  beforeEach(() => {
    listProjectRecordsMock.mockResolvedValue([]);
    getQueueStatusMock.mockResolvedValue(emptyQueueStatus);
  });

  it("renders CPU load, RAM, disk, GPU/VRAM, queue throughput, and provider latency", async () => {
    getSystemMetricsMock.mockResolvedValue(makeMetrics());

    renderPage();

    const region = await screen.findByRole("region", { name: "System health" });
    await waitFor(() => {
      expect(region.textContent).toContain("42%");
    });
    expect(region.textContent).toContain("2.0 GB");
    expect(region.textContent).toContain("100.0 GB");
    expect(region.textContent).toContain("500.0 GB");
    expect(region.textContent).toContain("3.0 GB VRAM free of 8.0 GB");
    expect(region.textContent).toContain("2 waiting to run");
    expect(region.textContent).toContain("faster-whisper");
    expect(region.textContent).toContain("speech_recognition");
    expect(region.textContent).toContain("1235 ms avg");
    expect(region.textContent).toContain("7 samples");
  });

  it("shows an unavailable caption for null CPU/RAM readings", async () => {
    getSystemMetricsMock.mockResolvedValue(
      makeMetrics({ cpuLoadRatio: null, ramFreeBytes: null }),
    );

    renderPage();

    const region = await screen.findByRole("region", { name: "System health" });
    await waitFor(() => {
      const occurrences = region.textContent?.match(
        /Unavailable on this platform/g,
      );
      expect(occurrences).toHaveLength(2);
    });
  });

  it("shows 'No GPU detected' when no GPU is available", async () => {
    getSystemMetricsMock.mockResolvedValue(
      makeMetrics({
        gpuAvailable: false,
        vramFreeBytes: null,
        vramTotalBytes: null,
      }),
    );

    renderPage();

    await waitFor(() => {
      expect(screen.getByText("No GPU detected")).not.toBeNull();
    });
  });

  it("shows a no-activity caption when no provider latency data exists yet", async () => {
    getSystemMetricsMock.mockResolvedValue(
      makeMetrics({ providerLatency: [] }),
    );

    renderPage();

    expect(await screen.findByText("No provider activity yet.")).not.toBeNull();
  });
});
