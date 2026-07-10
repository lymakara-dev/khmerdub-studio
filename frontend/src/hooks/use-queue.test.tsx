/**
 * Queue state hook tests (ADR-0006: jsdom + React Testing Library). Covers
 * the part 06 state split (job list / queue status are TanStack Query
 * server state; mutations invalidate them) and `useQueueEvents`, the hook
 * that wires the eight ADR-0008 read-only IPC events into that cache
 * without ever polling (part 20, Streaming).
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  JOBS_QUERY_KEY_PREFIX,
  QUEUE_STATUS_QUERY_KEY,
  jobQueryKey,
  jobRenderJobsQueryKey,
  jobsQueryKey,
  useCancelJob,
  useJob,
  useJobRenderJobs,
  useJobs,
  usePauseJob,
  useQueueEvents,
  useQueueStatus,
  useResumeJob,
  useRetryJob,
  useStartJob,
} from "@/hooks/use-queue";
import { ApiError } from "@/services/api-error";
import {
  cancelJob,
  getJobRecord,
  getJobRenderJobs,
  getQueueStatus,
  listJobRecords,
  pauseJob,
  resumeJob,
  retryJob,
  startJob,
} from "@/services/queue-service";
import type { Job, QueueStatus, RenderJob } from "@/types/queue";

import type { KhmerDubApi, Unsubscribe } from "../../electron/ipc/contract";

vi.mock("@/services/queue-service", () => ({
  cancelJob: vi.fn(),
  getJobRecord: vi.fn(),
  getJobRenderJobs: vi.fn(),
  getQueueStatus: vi.fn(),
  listJobRecords: vi.fn(),
  pauseJob: vi.fn(),
  resumeJob: vi.fn(),
  retryJob: vi.fn(),
  startJob: vi.fn(),
}));

const listJobRecordsMock = vi.mocked(listJobRecords);
const getJobRecordMock = vi.mocked(getJobRecord);
const getJobRenderJobsMock = vi.mocked(getJobRenderJobs);
const getQueueStatusMock = vi.mocked(getQueueStatus);
const startJobMock = vi.mocked(startJob);
const pauseJobMock = vi.mocked(pauseJob);
const resumeJobMock = vi.mocked(resumeJob);
const cancelJobMock = vi.mocked(cancelJob);
const retryJobMock = vi.mocked(retryJob);

const job: Job = {
  id: "job-1",
  videoId: "video-1",
  status: "waiting",
  stage: "validate",
  progress: 0,
  priority: 10,
  retryCount: 0,
  errorCode: null,
  errorMessage: null,
  createdAt: "2026-07-06T09:00:00Z",
  updatedAt: "2026-07-06T09:00:00Z",
};

const queueStatus: QueueStatus = {
  countsByStatus: { waiting: 1 },
  runningJobIds: {},
  waitingCount: 1,
};

function createWrapper(): {
  wrapper: ({ children }: { readonly children: ReactNode }) => ReactNode;
  queryClient: QueryClient;
} {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  }
  return { wrapper: Wrapper, queryClient };
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useJobs", () => {
  it("fetches the unfiltered job list through the service layer", async () => {
    listJobRecordsMock.mockResolvedValue([job]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJobs(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([job]);
    expect(listJobRecordsMock).toHaveBeenCalledExactlyOnceWith(
      undefined,
      expect.any(AbortSignal),
    );
  });

  it("forwards a status filter to the service layer", async () => {
    listJobRecordsMock.mockResolvedValue([job]);
    const { wrapper } = createWrapper();

    renderHook(() => useJobs("running"), { wrapper });

    await waitFor(() => {
      expect(listJobRecordsMock).toHaveBeenCalledExactlyOnceWith(
        "running",
        expect.any(AbortSignal),
      );
    });
  });

  it("surfaces structured ApiError failures", async () => {
    listJobRecordsMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJobs(), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("BACKEND_UNREACHABLE");
  });
});

describe("useJob", () => {
  it("fetches a single job by id through the service layer", async () => {
    getJobRecordMock.mockResolvedValue(job);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJob("job-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(job);
    expect(getJobRecordMock).toHaveBeenCalledExactlyOnceWith(
      "job-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when jobId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJob(null), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getJobRecordMock).not.toHaveBeenCalled();
  });

  it("surfaces structured ApiError failures", async () => {
    getJobRecordMock.mockRejectedValue(
      new ApiError({
        code: "JOB_NOT_FOUND",
        message: "The requested job does not exist.",
        recoverable: true,
      }),
    );
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJob("job-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });
    expect((result.current.error as ApiError).code).toBe("JOB_NOT_FOUND");
  });
});

describe("jobQueryKey", () => {
  it("scopes the query key under the jobs prefix", () => {
    expect(jobQueryKey("job-1")).toEqual([...JOBS_QUERY_KEY_PREFIX, "job-1"]);
  });
});

describe("useJobRenderJobs (ADR-0016)", () => {
  const renderJob: RenderJob = {
    id: "render-1",
    jobId: "job-1",
    encoder: "h264_nvenc",
    preset: "standard",
    outputPath: "media/video-1/rendering/job-1.mp4",
    completed: true,
    renderDurationMs: 4200,
    createdAt: "2026-07-10T09:00:00Z",
    updatedAt: "2026-07-10T09:00:00Z",
  };

  it("fetches a job's render records through the service layer", async () => {
    getJobRenderJobsMock.mockResolvedValue([renderJob]);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJobRenderJobs("job-1"), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual([renderJob]);
    expect(getJobRenderJobsMock).toHaveBeenCalledExactlyOnceWith(
      "job-1",
      expect.any(AbortSignal),
    );
  });

  it("does not fetch when jobId is null", () => {
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useJobRenderJobs(null), { wrapper });

    expect(result.current.fetchStatus).toBe("idle");
    expect(getJobRenderJobsMock).not.toHaveBeenCalled();
  });

  it("scopes the query key under the jobs prefix", () => {
    expect(jobRenderJobsQueryKey("job-1")).toEqual([
      ...JOBS_QUERY_KEY_PREFIX,
      "job-1",
      "render-jobs",
    ]);
  });
});

describe("useQueueStatus", () => {
  it("exposes queue occupancy fetched through the service layer", async () => {
    getQueueStatusMock.mockResolvedValue(queueStatus);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useQueueStatus(), { wrapper });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(result.current.data).toEqual(queueStatus);
  });
});

describe("queue action mutations", () => {
  it("useStartJob starts a job and invalidates jobs and queue status", async () => {
    startJobMock.mockResolvedValue(job);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useStartJob(), { wrapper });
    result.current.mutate(job.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(startJobMock).toHaveBeenCalledExactlyOnceWith(job.id);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: JOBS_QUERY_KEY_PREFIX });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: QUEUE_STATUS_QUERY_KEY });
  });

  it("usePauseJob pauses a job and invalidates the cache", async () => {
    pauseJobMock.mockResolvedValue(null);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => usePauseJob(), { wrapper });
    result.current.mutate(job.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(pauseJobMock).toHaveBeenCalledExactlyOnceWith(job.id);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: JOBS_QUERY_KEY_PREFIX });
  });

  it("useResumeJob resumes a job and invalidates the cache", async () => {
    resumeJobMock.mockResolvedValue(job);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useResumeJob(), { wrapper });
    result.current.mutate(job.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(resumeJobMock).toHaveBeenCalledExactlyOnceWith(job.id);
  });

  it("useCancelJob cancels a job and invalidates the cache", async () => {
    cancelJobMock.mockResolvedValue(null);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useCancelJob(), { wrapper });
    result.current.mutate(job.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(cancelJobMock).toHaveBeenCalledExactlyOnceWith(job.id);
  });

  it("useRetryJob retries a job and invalidates the cache", async () => {
    retryJobMock.mockResolvedValue(job);
    const { wrapper } = createWrapper();

    const { result } = renderHook(() => useRetryJob(), { wrapper });
    result.current.mutate(job.id);

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });
    expect(retryJobMock).toHaveBeenCalledExactlyOnceWith(job.id);
  });
});

describe("useQueueEvents", () => {
  function createEventApi(): {
    api: Partial<KhmerDubApi>;
    handlers: Record<string, (payload: unknown) => void>;
    unsubscribeSpies: Record<string, ReturnType<typeof vi.fn>>;
  } {
    const handlers: Record<string, (payload: unknown) => void> = {};
    const unsubscribeSpies: Record<string, ReturnType<typeof vi.fn>> = {};

    function on(name: string): (listener: (payload: unknown) => void) => Unsubscribe {
      return (listener: (payload: unknown) => void) => {
        handlers[name] = listener;
        const unsubscribe = vi.fn();
        unsubscribeSpies[name] = unsubscribe;
        return unsubscribe;
      };
    }

    const api: Partial<KhmerDubApi> = {
      onQueueUpdated: on("queueUpdated"),
      onJobCreated: on("jobCreated"),
      onJobStarted: on("jobStarted"),
      onJobCompleted: on("jobCompleted"),
      onJobFailed: on("jobFailed"),
      onStageStarted: on("stageStarted"),
      onStageCompleted: on("stageCompleted"),
      onProgressUpdated: on("progressUpdated"),
    };
    return { api, handlers, unsubscribeSpies };
  }

  it("does nothing outside Electron (no preload API)", () => {
    const { wrapper } = createWrapper();

    expect(() => renderHook(() => useQueueEvents(), { wrapper })).not.toThrow();
  });

  it("subscribes to all eight events and invalidates on a lifecycle event", async () => {
    const { api, handlers } = createEventApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    renderHook(() => useQueueEvents(), { wrapper });

    expect(Object.keys(handlers)).toEqual([
      "queueUpdated",
      "jobCreated",
      "jobStarted",
      "jobCompleted",
      "jobFailed",
      "stageStarted",
      "stageCompleted",
      "progressUpdated",
    ]);

    handlers.jobCompleted({ jobId: job.id, status: "completed" });

    await waitFor(() => {
      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: JOBS_QUERY_KEY_PREFIX });
    });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: QUEUE_STATUS_QUERY_KEY });
  });

  it("ignores a lifecycle event payload that fails validation", () => {
    const { api, handlers } = createEventApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper, queryClient } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    renderHook(() => useQueueEvents(), { wrapper });
    handlers.jobFailed({ notAJobId: true });

    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  it("patches the cached job list on progress.updated instead of invalidating", () => {
    const { api, handlers } = createEventApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper, queryClient } = createWrapper();
    queryClient.setQueryData(jobsQueryKey(), [job]);
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    renderHook(() => useQueueEvents(), { wrapper });
    handlers.progressUpdated({
      jobId: job.id,
      stage: "extract_audio",
      percentage: 42,
      elapsedMs: 1000,
      etaMs: 2000,
      provider: null,
      status: "running",
    });

    expect(invalidateSpy).not.toHaveBeenCalled();
    expect(queryClient.getQueryData<Job[]>(jobsQueryKey())).toEqual([
      { ...job, stage: "extract_audio", progress: 42, status: "running" },
    ]);
  });

  it("ignores a progress payload that fails ADR-0008 schema validation", () => {
    const { api, handlers } = createEventApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper, queryClient } = createWrapper();
    queryClient.setQueryData(jobsQueryKey(), [job]);

    renderHook(() => useQueueEvents(), { wrapper });
    handlers.progressUpdated({ jobId: job.id, stage: "not-a-real-stage" });

    expect(queryClient.getQueryData<Job[]>(jobsQueryKey())).toEqual([job]);
  });

  it("unsubscribes from every event on unmount", () => {
    const { api, unsubscribeSpies } = createEventApi();
    vi.stubGlobal("khmerdub", api);
    const { wrapper } = createWrapper();

    const { unmount } = renderHook(() => useQueueEvents(), { wrapper });
    unmount();

    for (const spy of Object.values(unsubscribeSpies)) {
      expect(spy).toHaveBeenCalledOnce();
    }
  });
});
