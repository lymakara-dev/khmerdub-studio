/**
 * Transcript read data-plane service tests (handbook part 20,
 * /transcripts; ADR-0011). Covers both REST transports — the IPC data
 * proxies used inside Electron and the HTTP fallback for plain-browser
 * development — wire-format mapping (snake_case payloads, camelCase
 * results) and error mapping onto structured ApiError codes. Mirrors
 * `video-service.test.ts`.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/services/api-error";
import {
  getTranscript,
  getTranscriptSegments,
  getTranscriptSpeakers,
  getTranscriptTranslations,
  getTranscriptTtsOutputs,
  listTranscripts,
} from "@/services/transcript-service";

import type {
  BackendHttpResponse,
  IpcResult,
  KhmerDubApi,
} from "../../electron/ipc/contract";

const wireTranscript = {
  id: "11111111-1111-4111-8111-111111111111",
  video_id: "22222222-2222-4222-8222-222222222222",
  provider: "faster-whisper",
  language: "en",
  confidence: 0.92,
};

const camelTranscript = {
  id: wireTranscript.id,
  videoId: wireTranscript.video_id,
  provider: "faster-whisper",
  language: "en",
  confidence: 0.92,
};

const wireSegment = {
  id: "33333333-3333-4333-8333-333333333333",
  sequence: 0,
  start_ms: 0,
  end_ms: 1500,
  text: "Hello there.",
  speaker_id: null,
  confidence: 0.88,
};

const camelSegment = {
  id: wireSegment.id,
  sequence: 0,
  startMs: 0,
  endMs: 1500,
  text: "Hello there.",
  speakerId: null,
  confidence: 0.88,
};

const wireSpeaker = {
  id: "44444444-4444-4444-8444-444444444444",
  label: "SPEAKER_00",
  estimated_gender: "male",
  confidence: 0.75,
};

const camelSpeaker = {
  id: wireSpeaker.id,
  label: "SPEAKER_00",
  estimatedGender: "male",
  confidence: 0.75,
};

const wireTranslation = {
  id: "55555555-5555-4555-8555-555555555555",
  segment_id: wireSegment.id,
  source_text: "Hello there.",
  translated_text: "សួស្តី។",
  provider: "ollama",
  reviewed: false,
  glossary_version: null,
};

const camelTranslation = {
  id: wireTranslation.id,
  segmentId: wireSegment.id,
  sourceText: "Hello there.",
  translatedText: "សួស្តី។",
  provider: "ollama",
  reviewed: false,
  glossaryVersion: null,
};

const wireTtsOutput = {
  id: "66666666-6666-4666-8666-666666666666",
  segment_id: wireSegment.id,
  duration_ms: 1200,
  content_base64: "UklGRg==",
};

const camelTtsOutput = {
  id: wireTtsOutput.id,
  segmentId: wireSegment.id,
  durationMs: 1200,
  contentBase64: "UklGRg==",
};

const transcriptNotFoundEnvelope = {
  success: false,
  error: {
    code: "TRANSCRIPT_NOT_FOUND",
    message: "The requested transcript does not exist.",
    recoverable: true,
  },
};

const videoNotFoundEnvelope = {
  success: false,
  error: {
    code: "VIDEO_NOT_FOUND",
    message: "The requested video does not exist.",
    recoverable: true,
  },
};

function envelope(data: unknown): unknown {
  return { success: true, data, meta: {} };
}

function ipcOk(
  payload: unknown,
  init: { status?: number; requestId?: string } = {},
): IpcResult<BackendHttpResponse> {
  return {
    ok: true,
    data: {
      status: init.status ?? 200,
      requestId: init.requestId ?? "req-ipc",
      payload,
    },
  };
}

function stubIpcApi(overrides: Partial<KhmerDubApi>): Partial<KhmerDubApi> {
  vi.stubGlobal("khmerdub", overrides);
  return overrides;
}

function jsonResponse(body: unknown, init: { status?: number } = {}): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: new Headers({ "Content-Type": "application/json" }),
  });
}

function stubFetch(implementation: typeof fetch): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn(implementation);
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function captureRejection(promise: Promise<unknown>): Promise<ApiError> {
  const outcome = await promise.then(
    () => undefined,
    (cause: unknown) => cause,
  );
  expect(outcome).toBeInstanceOf(ApiError);
  return outcome as ApiError;
}

beforeEach(() => {
  vi.spyOn(console, "debug").mockImplementation(() => undefined);
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("IPC transport (preload API present)", () => {
  it("lists a video's transcripts and maps to camelCase", async () => {
    const api = stubIpcApi({
      listTranscripts: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireTranscript]))),
    });

    const transcripts = await listTranscripts(wireTranscript.video_id);

    expect(transcripts).toEqual([camelTranscript]);
    expect(api.listTranscripts).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.video_id,
    );
  });

  it("returns an empty list when a video has no transcript yet", async () => {
    const api = stubIpcApi({
      listTranscripts: vi.fn().mockResolvedValue(ipcOk(envelope([]))),
    });

    await expect(listTranscripts(wireTranscript.video_id)).resolves.toEqual([]);
    expect(api.listTranscripts).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.video_id,
    );
  });

  it("fetches a single transcript through transcript:get", async () => {
    const api = stubIpcApi({
      getTranscript: vi.fn().mockResolvedValue(ipcOk(envelope(wireTranscript))),
    });

    const transcript = await getTranscript(wireTranscript.id);

    expect(transcript).toEqual(camelTranscript);
    expect(api.getTranscript).toHaveBeenCalledExactlyOnceWith(wireTranscript.id);
  });

  it("fetches ordered segments through transcript:get-segments and maps to camelCase", async () => {
    const api = stubIpcApi({
      getTranscriptSegments: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireSegment]))),
    });

    const segments = await getTranscriptSegments(wireTranscript.id);

    expect(segments).toEqual([camelSegment]);
    expect(api.getTranscriptSegments).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("fetches speakers through transcript:get-speakers and maps to camelCase", async () => {
    const api = stubIpcApi({
      getTranscriptSpeakers: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireSpeaker]))),
    });

    const speakers = await getTranscriptSpeakers(wireTranscript.id);

    expect(speakers).toEqual([camelSpeaker]);
    expect(api.getTranscriptSpeakers).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("returns an empty speaker list when the stage hasn't run yet", async () => {
    const api = stubIpcApi({
      getTranscriptSpeakers: vi.fn().mockResolvedValue(ipcOk(envelope([]))),
    });

    await expect(getTranscriptSpeakers(wireTranscript.id)).resolves.toEqual([]);
    expect(api.getTranscriptSpeakers).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("fetches translations through transcript:get-translations and maps to camelCase", async () => {
    const api = stubIpcApi({
      getTranscriptTranslations: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireTranslation]))),
    });

    const translations = await getTranscriptTranslations(wireTranscript.id);

    expect(translations).toEqual([camelTranslation]);
    expect(api.getTranscriptTranslations).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("returns an empty translation list when the stage hasn't run yet", async () => {
    const api = stubIpcApi({
      getTranscriptTranslations: vi.fn().mockResolvedValue(ipcOk(envelope([]))),
    });

    await expect(getTranscriptTranslations(wireTranscript.id)).resolves.toEqual(
      [],
    );
    expect(api.getTranscriptTranslations).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("maps the TRANSCRIPT_NOT_FOUND error envelope onto ApiError", async () => {
    stubIpcApi({
      getTranscript: vi
        .fn()
        .mockResolvedValue(ipcOk(transcriptNotFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getTranscript("missing"));

    expect(error.code).toBe("TRANSCRIPT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("maps the VIDEO_NOT_FOUND error envelope onto ApiError for an unknown video", async () => {
    stubIpcApi({
      listTranscripts: vi
        .fn()
        .mockResolvedValue(ipcOk(videoNotFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(listTranscripts("missing"));

    expect(error.code).toBe("VIDEO_NOT_FOUND");
    expect(error.recoverable).toBe(true);
  });

  it("rejects a payload that fails schema validation with INVALID_RESPONSE", async () => {
    stubIpcApi({
      listTranscripts: vi.fn().mockResolvedValue(
        ipcOk(envelope([{ ...wireTranscript, confidence: "high" }])),
      ),
    });

    const error = await captureRejection(listTranscripts(wireTranscript.video_id));

    expect(error.code).toBe("INVALID_RESPONSE");
    expect(error.recoverable).toBe(false);
  });

  it("maps the TRANSCRIPT_NOT_FOUND error envelope onto ApiError for getTranscriptSpeakers", async () => {
    stubIpcApi({
      getTranscriptSpeakers: vi
        .fn()
        .mockResolvedValue(ipcOk(transcriptNotFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getTranscriptSpeakers("missing"));

    expect(error.code).toBe("TRANSCRIPT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("maps the TRANSCRIPT_NOT_FOUND error envelope onto ApiError for getTranscriptTranslations", async () => {
    stubIpcApi({
      getTranscriptTranslations: vi
        .fn()
        .mockResolvedValue(ipcOk(transcriptNotFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getTranscriptTranslations("missing"));

    expect(error.code).toBe("TRANSCRIPT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });

  it("fetches TTS outputs through transcript:get-tts-outputs and maps to camelCase", async () => {
    const api = stubIpcApi({
      getTranscriptTtsOutputs: vi
        .fn()
        .mockResolvedValue(ipcOk(envelope([wireTtsOutput]))),
    });

    const ttsOutputs = await getTranscriptTtsOutputs(wireTranscript.id);

    expect(ttsOutputs).toEqual([camelTtsOutput]);
    expect(api.getTranscriptTtsOutputs).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("returns an empty TTS output list when the stage hasn't run yet", async () => {
    const api = stubIpcApi({
      getTranscriptTtsOutputs: vi.fn().mockResolvedValue(ipcOk(envelope([]))),
    });

    await expect(getTranscriptTtsOutputs(wireTranscript.id)).resolves.toEqual(
      [],
    );
    expect(api.getTranscriptTtsOutputs).toHaveBeenCalledExactlyOnceWith(
      wireTranscript.id,
    );
  });

  it("maps the TRANSCRIPT_NOT_FOUND error envelope onto ApiError for getTranscriptTtsOutputs", async () => {
    stubIpcApi({
      getTranscriptTtsOutputs: vi
        .fn()
        .mockResolvedValue(ipcOk(transcriptNotFoundEnvelope, { status: 404 })),
    });

    const error = await captureRejection(getTranscriptTtsOutputs("missing"));

    expect(error.code).toBe("TRANSCRIPT_NOT_FOUND");
    expect(error.recoverable).toBe(true);
    expect(error.status).toBe(404);
  });
});

describe("HTTP fallback transport (no preload API)", () => {
  it("lists transcripts from GET /api/v1/transcripts?video_id=", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireTranscript]))),
    );

    const transcripts = await listTranscripts(wireTranscript.video_id);

    expect(transcripts).toEqual([camelTranscript]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts?video_id=${wireTranscript.video_id}`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches a single transcript from GET /api/v1/transcripts/{id}", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope(wireTranscript))),
    );

    const transcript = await getTranscript(wireTranscript.id);

    expect(transcript).toEqual(camelTranscript);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts/${wireTranscript.id}`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches segments from GET /api/v1/transcripts/{id}/segments", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireSegment]))),
    );

    const segments = await getTranscriptSegments(wireTranscript.id);

    expect(segments).toEqual([camelSegment]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts/${wireTranscript.id}/segments`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches speakers from GET /api/v1/transcripts/{id}/speakers", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireSpeaker]))),
    );

    const speakers = await getTranscriptSpeakers(wireTranscript.id);

    expect(speakers).toEqual([camelSpeaker]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts/${wireTranscript.id}/speakers`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches translations from GET /api/v1/transcripts/{id}/translations", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireTranslation]))),
    );

    const translations = await getTranscriptTranslations(wireTranscript.id);

    expect(translations).toEqual([camelTranslation]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts/${wireTranscript.id}/translations`,
    );
    expect(init.method).toBe("GET");
  });

  it("fetches TTS outputs from GET /api/v1/transcripts/{id}/tts-outputs", async () => {
    const fetchMock = stubFetch(() =>
      Promise.resolve(jsonResponse(envelope([wireTtsOutput]))),
    );

    const ttsOutputs = await getTranscriptTtsOutputs(wireTranscript.id);

    expect(ttsOutputs).toEqual([camelTtsOutput]);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(
      `http://127.0.0.1:8000/api/v1/transcripts/${wireTranscript.id}/tts-outputs`,
    );
    expect(init.method).toBe("GET");
  });

  it("maps connection failures to BACKEND_UNREACHABLE", async () => {
    stubFetch(() => Promise.reject(new TypeError("fetch failed")));

    const error = await captureRejection(listTranscripts(wireTranscript.video_id));

    expect(error.code).toBe("BACKEND_UNREACHABLE");
    expect(error.recoverable).toBe(true);
  });
});
