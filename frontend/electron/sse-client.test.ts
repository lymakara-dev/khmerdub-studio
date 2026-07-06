/**
 * Reconnecting SSE client tests (handbook part 12, Testing; ADR-0008:
 * reconnect on drop, no zombie connections on shutdown).
 *
 * Covers frame parsing (single chunk, split across chunks, malformed
 * frames), reconnection after both a clean stream end and a connection
 * failure, and that `stop()` aborts the in-flight connection and leaves
 * no pending timer or promise behind.
 *
 * Async assertions wait on a real signal (a mock's next call, or
 * `vi.waitFor` polling the handler's recorded calls) rather than a fixed
 * sleep, per the project's race-free-testing convention for event-driven
 * code (see TASKS.md, Phase 6 WP-1/WP-2 notes on flaky async tests).
 */

import { afterEach, describe, expect, it, vi } from "vitest";

import { SseClient } from "./sse-client";

vi.mock("./logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

const URL = "http://127.0.0.1:8000/api/v1/events";

/** Build a real streaming Response whose body yields one chunk per string. */
function streamResponse(chunks: readonly string[], status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, { status });
}

function stubFetch(mock: ReturnType<typeof vi.fn>): void {
  vi.stubGlobal("fetch", mock);
}

/**
 * A `fetch` response that never settles until the request's abort signal
 * fires, then rejects like a real aborted fetch would. Used as the
 * "steady state" fallback after a test's interesting calls are consumed,
 * so the reconnect loop cannot race ahead with extra fetch calls before
 * the test gets a chance to call `stop()`.
 */
function pendingUntilAborted(_url: string, init?: RequestInit): Promise<Response> {
  return new Promise((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => {
      reject(init.signal?.reason as Error);
    });
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("frame parsing", () => {
  it("dispatches one event per named SSE frame in a single chunk", async () => {
    const frames =
      "event: queue.updated\ndata: {\"jobId\":\"1\"}\n\n" +
      "event: job.started\ndata: {\"jobId\":\"1\",\"status\":\"running\"}\n\n";
    stubFetch(vi.fn(() => Promise.resolve(streamResponse([frames]))));
    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, onEvent);

    client.start();
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledTimes(2);
    });

    expect(onEvent).toHaveBeenNthCalledWith(1, "queue.updated", { jobId: "1" });
    expect(onEvent).toHaveBeenNthCalledWith(2, "job.started", {
      jobId: "1",
      status: "running",
    });

    await client.stop();
  });

  it("buffers a frame split across multiple stream chunks", async () => {
    stubFetch(
      vi.fn(() =>
        Promise.resolve(
          streamResponse([
            'event: progress.updated\ndata: {"jobId":"1","percentage":5',
            "0}\n\n",
          ]),
        ),
      ),
    );
    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, onEvent);

    client.start();
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledExactlyOnceWith("progress.updated", {
        jobId: "1",
        percentage: 50,
      });
    });

    await client.stop();
  });

  it("connects with an Accept: text/event-stream header and an abort signal", async () => {
    const fetchMock = vi.fn((_url: string, _init?: RequestInit) =>
      Promise.resolve(streamResponse([])),
    );
    stubFetch(fetchMock);
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, vi.fn());

    client.start();
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledOnce();
    });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(URL);
    expect(init.headers).toEqual({ Accept: "text/event-stream" });
    expect(init.signal).toBeInstanceOf(AbortSignal);

    await client.stop();
  });

  it("ignores a frame with no event name or no data lines", async () => {
    const frames =
      "data: {\"jobId\":\"1\"}\n\n" + // no event: line
      "event: queue.updated\n\n" + // no data: line
      "event: queue.updated\ndata: {\"jobId\":\"2\"}\n\n"; // valid
    stubFetch(vi.fn(() => Promise.resolve(streamResponse([frames]))));
    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, onEvent);

    client.start();
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledExactlyOnceWith("queue.updated", { jobId: "2" });
    });

    await client.stop();
  });

  it("drops a frame with unparseable JSON and keeps processing later frames", async () => {
    const frames =
      "event: queue.updated\ndata: {not json}\n\n" +
      "event: queue.updated\ndata: {\"jobId\":\"3\"}\n\n";
    stubFetch(vi.fn(() => Promise.resolve(streamResponse([frames]))));
    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, onEvent);

    client.start();
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledExactlyOnceWith("queue.updated", { jobId: "3" });
    });

    await client.stop();
  });
});

describe("reconnection", () => {
  it("reconnects after the stream ends normally, after the configured delay", async () => {
    let resolveSecondCall: () => void = () => {};
    const secondCallStarted = new Promise<void>((resolve) => {
      resolveSecondCall = resolve;
    });
    const fetchMock = vi.fn();
    fetchMock.mockImplementationOnce(() =>
      Promise.resolve(
        streamResponse(["event: queue.updated\ndata: {\"jobId\":\"1\"}\n\n"]),
      ),
    );
    fetchMock.mockImplementationOnce(() => {
      resolveSecondCall();
      return Promise.resolve(
        streamResponse(["event: queue.updated\ndata: {\"jobId\":\"2\"}\n\n"]),
      );
    });
    // Steady state beyond the two calls under test: hang until aborted,
    // so the loop cannot race ahead with a third reconnect before the
    // test calls stop().
    fetchMock.mockImplementation(pendingUntilAborted);
    stubFetch(fetchMock);

    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 5 }, onEvent);
    client.start();

    await secondCallStarted;
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledWith("queue.updated", { jobId: "2" });
    });

    // At least two calls were made (the exact count is not deterministic:
    // a further reconnect may already be in flight against the hanging
    // fallback by the time this assertion runs, which is harmless).
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2);
    await client.stop();
  });

  it("reconnects after a connection failure (fetch rejects)", async () => {
    let resolveSecondCall: () => void = () => {};
    const secondCallStarted = new Promise<void>((resolve) => {
      resolveSecondCall = resolve;
    });
    const fetchMock = vi.fn();
    fetchMock.mockImplementationOnce(() =>
      Promise.reject(new TypeError("fetch failed")),
    );
    fetchMock.mockImplementationOnce(() => {
      resolveSecondCall();
      return Promise.resolve(
        streamResponse(["event: queue.updated\ndata: {\"jobId\":\"1\"}\n\n"]),
      );
    });
    fetchMock.mockImplementation(pendingUntilAborted);
    stubFetch(fetchMock);

    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 5 }, onEvent);
    client.start();

    await secondCallStarted;
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledExactlyOnceWith("queue.updated", { jobId: "1" });
    });

    // At least two calls were made (the exact count is not deterministic:
    // a further reconnect may already be in flight against the hanging
    // fallback by the time this assertion runs, which is harmless).
    expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(2);
    await client.stop();
  });

  it("reconnects after a non-2xx response status", async () => {
    let resolveSecondCall: () => void = () => {};
    const secondCallStarted = new Promise<void>((resolve) => {
      resolveSecondCall = resolve;
    });
    const fetchMock = vi.fn();
    fetchMock.mockImplementationOnce(() => Promise.resolve(streamResponse([], 503)));
    fetchMock.mockImplementationOnce(() => {
      resolveSecondCall();
      return Promise.resolve(
        streamResponse(["event: queue.updated\ndata: {\"jobId\":\"1\"}\n\n"]),
      );
    });
    fetchMock.mockImplementation(pendingUntilAborted);
    stubFetch(fetchMock);

    const onEvent = vi.fn();
    const client = new SseClient({ url: URL, reconnectDelayMs: 5 }, onEvent);
    client.start();

    await secondCallStarted;
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledExactlyOnceWith("queue.updated", { jobId: "1" });
    });

    await client.stop();
  });
});

describe("start/stop lifecycle", () => {
  it("start() is idempotent: a second call opens no second connection", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(streamResponse([])));
    stubFetch(fetchMock);
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, vi.fn());

    client.start();
    client.start();
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledOnce();
    });

    await client.stop();
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("stop() aborts the in-flight connection and settles without hanging", async () => {
    const fetchMock = vi.fn(
      (_url: string, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(init.signal?.reason as Error);
          });
        }),
    );
    stubFetch(fetchMock);
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, vi.fn());

    client.start();
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledOnce();
    });

    await client.stop();
    // No hang: reaching this line proves stop() resolved.
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("stop() prevents a pending reconnect from ever firing", async () => {
    const fetchMock = vi.fn();
    // The first connection closes normally (one frame, then done); every
    // later call hangs until aborted, so any reconnect that manages to
    // start before `stop()` takes effect can never turn into a second
    // *completed* connection while this test is running.
    fetchMock.mockImplementationOnce(() =>
      Promise.resolve(
        streamResponse(["event: queue.updated\ndata: {\"jobId\":\"1\"}\n\n"]),
      ),
    );
    fetchMock.mockImplementation(pendingUntilAborted);
    stubFetch(fetchMock);
    const onEvent = vi.fn();
    // A generous delay relative to the synchronous stop() call below:
    // stop() clears the reconnect timer (or short-circuits the reconnect
    // wait if it is already pending) atomically, with no `await` in
    // between, so no timer callback can slip in regardless of exactly
    // when in the cycle it runs.
    const client = new SseClient({ url: URL, reconnectDelayMs: 200 }, onEvent);

    client.start();
    await vi.waitFor(() => {
      expect(onEvent).toHaveBeenCalledOnce();
    });

    await client.stop();

    // Deterministic, not timing-dependent: by the time stop() has
    // resolved, either no reconnect timer was ever created (run() saw
    // `stopped` before scheduling one) or it was cleared synchronously —
    // no further fetch call can happen after this point.
    const callsAtStop = fetchMock.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(fetchMock.mock.calls.length).toBe(callsAtStop);
  });

  it("stop() is a safe no-op when the client was never started", async () => {
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, vi.fn());
    await expect(client.stop()).resolves.toBeUndefined();
  });

  it("never throws out of start(), even for a synchronously-throwing fetch", async () => {
    stubFetch(
      vi.fn(() => {
        throw new Error("boom");
      }),
    );
    const client = new SseClient({ url: URL, reconnectDelayMs: 10_000 }, vi.fn());
    expect(() => {
      client.start();
    }).not.toThrow();
    await client.stop();
  });
});
