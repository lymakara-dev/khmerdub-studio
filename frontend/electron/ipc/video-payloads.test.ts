/**
 * Video IPC payload validation tests (part 12, Payload Validation;
 * part 20, Validation: required fields, types, file paths, UUIDs).
 * Mirrors the conventions of `./project-payloads.test.ts` and
 * `./queue-payloads.test.ts` — pure functions, no Electron dependency.
 *
 * All paths in this file are synthetic fixtures; no real user paths.
 */

import { describe, expect, it } from "vitest";

import {
  checkExportVideoArgs,
  checkListVideosArgs,
  checkVideoFolderImportArgs,
  checkVideoIdArgs,
  checkVideoImportArgs,
} from "./video-payloads";

const PROJECT_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";
const VIDEO_ID = "7f1c2d3e-4b5a-4c6d-8e9f-0a1b2c3d4e5f";

describe("checkVideoIdArgs", () => {
  it("accepts a single well-formed UUID argument", () => {
    expect(checkVideoIdArgs([VIDEO_ID])).toEqual({ ok: true, value: VIDEO_ID });
  });

  it("rejects zero arguments", () => {
    expect(checkVideoIdArgs([])).toEqual({ ok: false, reason: "argument-count" });
  });

  it("rejects more than one argument", () => {
    expect(checkVideoIdArgs([VIDEO_ID, VIDEO_ID])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a non-string argument", () => {
    expect(checkVideoIdArgs([42])).toEqual({ ok: false, reason: "id-not-uuid" });
  });

  it("rejects a malformed UUID", () => {
    expect(checkVideoIdArgs(["not-a-uuid"])).toEqual({
      ok: false,
      reason: "id-not-uuid",
    });
  });
});

describe("checkListVideosArgs", () => {
  it("accepts a single project-id UUID argument", () => {
    expect(checkListVideosArgs([PROJECT_ID])).toEqual({
      ok: true,
      value: PROJECT_ID,
    });
  });

  it("rejects zero arguments (project_id is required per ADR-0009)", () => {
    expect(checkListVideosArgs([])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a malformed project id", () => {
    expect(checkListVideosArgs(["not-a-uuid"])).toEqual({
      ok: false,
      reason: "id-not-uuid",
    });
  });
});

describe("checkVideoImportArgs", () => {
  const payload = {
    project_id: PROJECT_ID,
    paths: ["/videos/episode-1.mp4", "/videos/episode-2.mkv"],
  };

  it("accepts a well-formed batch payload", () => {
    expect(checkVideoImportArgs([payload])).toEqual({ ok: true, value: payload });
  });

  it("normalizes redundant segments in each path", () => {
    const result = checkVideoImportArgs([
      { project_id: PROJECT_ID, paths: ["/videos/extras/../episode-1.mp4"] },
    ]);
    expect(result).toEqual({
      ok: true,
      value: { project_id: PROJECT_ID, paths: ["/videos/episode-1.mp4"] },
    });
  });

  it("rejects zero arguments", () => {
    expect(checkVideoImportArgs([])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects more than one argument", () => {
    expect(checkVideoImportArgs([payload, payload])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a non-object payload", () => {
    expect(checkVideoImportArgs(["not-an-object"])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects a malformed project_id", () => {
    expect(
      checkVideoImportArgs([{ project_id: "nope", paths: ["/videos/a.mp4"] }]),
    ).toEqual({ ok: false, reason: "project-id-not-uuid" });
  });

  it("rejects a missing project_id", () => {
    expect(checkVideoImportArgs([{ paths: ["/videos/a.mp4"] }])).toEqual({
      ok: false,
      reason: "project-id-not-uuid",
    });
  });

  it("rejects non-array paths", () => {
    expect(
      checkVideoImportArgs([{ project_id: PROJECT_ID, paths: "/videos/a.mp4" }]),
    ).toEqual({ ok: false, reason: "paths-not-array" });
  });

  it("rejects an empty paths array (backend requires min length 1)", () => {
    expect(checkVideoImportArgs([{ project_id: PROJECT_ID, paths: [] }])).toEqual({
      ok: false,
      reason: "paths-empty",
    });
  });

  it("rejects a non-string path entry", () => {
    expect(
      checkVideoImportArgs([{ project_id: PROJECT_ID, paths: [42] }]),
    ).toEqual({ ok: false, reason: "path-invalid" });
  });

  it("rejects a relative path entry", () => {
    expect(
      checkVideoImportArgs([{ project_id: PROJECT_ID, paths: ["videos/a.mp4"] }]),
    ).toEqual({ ok: false, reason: "path-invalid" });
  });

  it("rejects a traversal path that escapes to a relative path", () => {
    expect(
      checkVideoImportArgs([
        { project_id: PROJECT_ID, paths: ["../outside/a.mp4"] },
      ]),
    ).toEqual({ ok: false, reason: "path-invalid" });
  });

  it("rejects a null-byte path entry", () => {
    expect(
      checkVideoImportArgs([
        { project_id: PROJECT_ID, paths: ["/videos/a.mp4\0.txt"] },
      ]),
    ).toEqual({ ok: false, reason: "path-invalid" });
  });

  it("rejects an empty-string path entry", () => {
    expect(
      checkVideoImportArgs([{ project_id: PROJECT_ID, paths: [""] }]),
    ).toEqual({ ok: false, reason: "path-invalid" });
  });

  it("rejects unknown fields (the API uses extra=forbid)", () => {
    expect(
      checkVideoImportArgs([{ ...payload, extra: true }]),
    ).toEqual({ ok: false, reason: "unexpected-field" });
  });
});

describe("checkExportVideoArgs", () => {
  const payload = {
    destination_path: "/exports/episode-1",
    artifacts: ["mp4", "srt"],
    subtitle_mode: "khmer",
  };

  it("accepts a well-formed export payload", () => {
    expect(checkExportVideoArgs([VIDEO_ID, payload])).toEqual({
      ok: true,
      value: { videoId: VIDEO_ID, payload },
    });
  });

  it("accepts a payload without the optional subtitle_mode (backend defaults to khmer)", () => {
    expect(
      checkExportVideoArgs([
        VIDEO_ID,
        { destination_path: "/exports/out", artifacts: ["wav"] },
      ]),
    ).toEqual({
      ok: true,
      value: {
        videoId: VIDEO_ID,
        payload: { destination_path: "/exports/out", artifacts: ["wav"] },
      },
    });
  });

  it("accepts all seven ADR-0018 artifacts and all three modes", () => {
    for (const subtitle_mode of ["original", "khmer", "bilingual"]) {
      const result = checkExportVideoArgs([
        VIDEO_ID,
        {
          destination_path: "/exports/out",
          artifacts: ["mp4", "mov", "mkv", "wav", "mp3", "srt", "vtt"],
          subtitle_mode,
        },
      ]);
      expect(result.ok).toBe(true);
    }
  });

  it("normalizes redundant segments in the destination path", () => {
    const result = checkExportVideoArgs([
      VIDEO_ID,
      { destination_path: "/exports/extras/../out", artifacts: ["mp4"] },
    ]);
    expect(result).toEqual({
      ok: true,
      value: {
        videoId: VIDEO_ID,
        payload: { destination_path: "/exports/out", artifacts: ["mp4"] },
      },
    });
  });

  it("rejects an argument count other than two", () => {
    expect(checkExportVideoArgs([VIDEO_ID])).toEqual({
      ok: false,
      reason: "argument-count",
    });
    expect(checkExportVideoArgs([VIDEO_ID, payload, payload])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a malformed video id", () => {
    expect(checkExportVideoArgs(["not-a-uuid", payload])).toEqual({
      ok: false,
      reason: "id-not-uuid",
    });
  });

  it("rejects a non-object payload", () => {
    expect(checkExportVideoArgs([VIDEO_ID, "not-an-object"])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects a relative destination path", () => {
    expect(
      checkExportVideoArgs([
        VIDEO_ID,
        { ...payload, destination_path: "exports/out" },
      ]),
    ).toEqual({ ok: false, reason: "destination-path-invalid" });
  });

  it("rejects a null-byte destination path", () => {
    expect(
      checkExportVideoArgs([
        VIDEO_ID,
        { ...payload, destination_path: "/exports\0/out" },
      ]),
    ).toEqual({ ok: false, reason: "destination-path-invalid" });
  });

  it("rejects a missing destination path", () => {
    expect(
      checkExportVideoArgs([VIDEO_ID, { artifacts: ["mp4"] }]),
    ).toEqual({ ok: false, reason: "destination-path-invalid" });
  });

  it("rejects non-array artifacts", () => {
    expect(
      checkExportVideoArgs([VIDEO_ID, { ...payload, artifacts: "mp4" }]),
    ).toEqual({ ok: false, reason: "artifacts-not-array" });
  });

  it("rejects an empty artifacts array (backend requires min length 1)", () => {
    expect(
      checkExportVideoArgs([VIDEO_ID, { ...payload, artifacts: [] }]),
    ).toEqual({ ok: false, reason: "artifacts-empty" });
  });

  it("rejects an artifact outside the seven ADR-0018 names", () => {
    expect(
      checkExportVideoArgs([
        VIDEO_ID,
        { ...payload, artifacts: ["mp4", "avi"] },
      ]),
    ).toEqual({ ok: false, reason: "artifact-unknown" });
  });

  it("rejects a subtitle mode outside the three ADR-0018 modes", () => {
    expect(
      checkExportVideoArgs([
        VIDEO_ID,
        { ...payload, subtitle_mode: "english" },
      ]),
    ).toEqual({ ok: false, reason: "subtitle-mode-unknown" });
  });

  it("rejects unknown fields (the API uses extra=forbid)", () => {
    expect(
      checkExportVideoArgs([VIDEO_ID, { ...payload, re_encode: true }]),
    ).toEqual({ ok: false, reason: "unexpected-field" });
  });
});

describe("checkVideoFolderImportArgs", () => {
  const payload = { project_id: PROJECT_ID, directory: "/videos/season-1" };

  it("accepts a well-formed folder payload", () => {
    expect(checkVideoFolderImportArgs([payload])).toEqual({
      ok: true,
      value: payload,
    });
  });

  it("normalizes the directory path", () => {
    const result = checkVideoFolderImportArgs([
      { project_id: PROJECT_ID, directory: "/videos/extras/../season-1/" },
    ]);
    expect(result).toEqual({
      ok: true,
      value: { project_id: PROJECT_ID, directory: "/videos/season-1/" },
    });
  });

  it("rejects zero arguments", () => {
    expect(checkVideoFolderImportArgs([])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a non-object payload", () => {
    expect(checkVideoFolderImportArgs(["not-an-object"])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects a malformed project_id", () => {
    expect(
      checkVideoFolderImportArgs([{ project_id: 7, directory: "/videos" }]),
    ).toEqual({ ok: false, reason: "project-id-not-uuid" });
  });

  it("rejects a relative directory", () => {
    expect(
      checkVideoFolderImportArgs([
        { project_id: PROJECT_ID, directory: "videos/season-1" },
      ]),
    ).toEqual({ ok: false, reason: "directory-invalid" });
  });

  it("rejects a null-byte directory", () => {
    expect(
      checkVideoFolderImportArgs([
        { project_id: PROJECT_ID, directory: "/videos\0/season-1" },
      ]),
    ).toEqual({ ok: false, reason: "directory-invalid" });
  });

  it("rejects a non-string directory", () => {
    expect(
      checkVideoFolderImportArgs([{ project_id: PROJECT_ID, directory: 42 }]),
    ).toEqual({ ok: false, reason: "directory-invalid" });
  });

  it("rejects unknown fields", () => {
    expect(
      checkVideoFolderImportArgs([{ ...payload, recursive: false }]),
    ).toEqual({ ok: false, reason: "unexpected-field" });
  });
});
