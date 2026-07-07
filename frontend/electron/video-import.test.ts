/**
 * Folder-walk tests for video import (Phase 7 WP-3; part 09, Supported
 * Input Formats; part 15, File System Security).
 *
 * Runs against real temporary directories (node environment) so the
 * dirent handling — extension filtering, recursion, symlink skipping,
 * unreadable subdirectories — is exercised for real, not mocked.
 */

import * as fs from "node:fs/promises";
import * as os from "node:os";
import * as path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SUPPORTED_VIDEO_EXTENSIONS, collectVideoFiles } from "./video-import";

vi.mock("./logger", () => ({
  createLogger: () => ({ info: vi.fn(), warn: vi.fn(), error: vi.fn() }),
}));

let root: string;

beforeEach(async () => {
  root = await fs.mkdtemp(path.join(os.tmpdir(), "khmerdub-walk-"));
});

afterEach(async () => {
  // Restore permissions so cleanup succeeds after the unreadable-dir test.
  await fs.chmod(root, 0o700).catch(() => undefined);
  for (const entry of await fs.readdir(root).catch(() => [])) {
    await fs.chmod(path.join(root, entry), 0o700).catch(() => undefined);
  }
  await fs.rm(root, { recursive: true, force: true });
});

async function touch(relative: string): Promise<string> {
  const absolute = path.join(root, relative);
  await fs.mkdir(path.dirname(absolute), { recursive: true });
  await fs.writeFile(absolute, "stub");
  return absolute;
}

describe("SUPPORTED_VIDEO_EXTENSIONS", () => {
  it("matches part 09's supported video input formats", () => {
    expect([...SUPPORTED_VIDEO_EXTENSIONS].sort()).toEqual(
      ["avi", "mkv", "mov", "mp4", "webm"].sort(),
    );
  });
});

describe("collectVideoFiles", () => {
  it("collects supported video files recursively, sorted for a stable batch", async () => {
    const a = await touch("b-episode.mp4");
    const b = await touch("nested/a-episode.mkv");
    const c = await touch("nested/deeper/c-episode.webm");
    await touch("notes.txt");
    await touch("nested/cover.jpg");

    const outcome = await collectVideoFiles(root);

    expect(outcome).toEqual({
      ok: true,
      value: {
        files: [a, b, c].sort(),
        unreadableDirectoryCount: 0,
      },
    });
  });

  it("matches extensions case-insensitively", async () => {
    const upper = await touch("EPISODE.MP4");
    const mixed = await touch("Episode.MoV");

    const outcome = await collectVideoFiles(root);

    expect(outcome).toEqual({
      ok: true,
      value: { files: [upper, mixed].sort(), unreadableDirectoryCount: 0 },
    });
  });

  it("returns an empty file list for a folder with no videos", async () => {
    await touch("readme.md");

    const outcome = await collectVideoFiles(root);

    expect(outcome).toEqual({
      ok: true,
      value: { files: [], unreadableDirectoryCount: 0 },
    });
  });

  it("ignores files whose name only ends in a video word without a dot", async () => {
    await touch("not-a-video-mp4");

    const outcome = await collectVideoFiles(root);

    expect(outcome).toMatchObject({ ok: true, value: { files: [] } });
  });

  it("skips symlinks entirely (files and directories; part 15)", async () => {
    const real = await touch("real.mp4");
    const outside = await fs.mkdtemp(path.join(os.tmpdir(), "khmerdub-out-"));
    try {
      await fs.writeFile(path.join(outside, "outside.mp4"), "stub");
      await fs.symlink(path.join(outside, "outside.mp4"), path.join(root, "link.mp4"));
      await fs.symlink(outside, path.join(root, "linked-dir"));

      const outcome = await collectVideoFiles(root);

      expect(outcome).toEqual({
        ok: true,
        value: { files: [real], unreadableDirectoryCount: 0 },
      });
    } finally {
      await fs.rm(outside, { recursive: true, force: true });
    }
  });

  it("skips an unreadable subdirectory and counts it instead of failing", async () => {
    const readable = await touch("ok/fine.mp4");
    await touch("locked/hidden.mp4");
    await fs.chmod(path.join(root, "locked"), 0o000);

    const outcome = await collectVideoFiles(root);

    expect(outcome).toEqual({
      ok: true,
      value: { files: [readable], unreadableDirectoryCount: 1 },
    });
  });

  it("returns FOLDER_UNREADABLE when the root does not exist", async () => {
    const outcome = await collectVideoFiles(path.join(root, "missing"));

    expect(outcome).toEqual({
      ok: false,
      error: {
        code: "FOLDER_UNREADABLE",
        message: "The selected folder could not be read.",
        details: { reason: "ENOENT" },
        recoverable: true,
      },
    });
  });

  it("returns FOLDER_UNREADABLE when the root is a file, not a directory", async () => {
    const file = await touch("movie.mp4");

    const outcome = await collectVideoFiles(file);

    expect(outcome).toEqual({
      ok: false,
      error: {
        code: "FOLDER_UNREADABLE",
        message: "The selected folder could not be read.",
        details: { reason: "ENOTDIR" },
        recoverable: true,
      },
    });
  });
});
