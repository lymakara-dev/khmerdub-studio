/**
 * Queue/job IPC payload validation tests (part 12, Payload Validation;
 * part 20, Validation). Mirrors the style of `./project-payloads.test.ts`
 * conventions established for the project channels — these are pure
 * functions, no Electron dependency required.
 */

import { describe, expect, it } from "vitest";

import { checkJobIdArgs, checkListJobsArgs } from "./queue-payloads";

const JOB_ID = "0b6f39c4-8a9e-4a8c-9c1e-2f7d4b1a5e3d";

describe("checkJobIdArgs", () => {
  it("accepts a single well-formed UUID argument", () => {
    expect(checkJobIdArgs([JOB_ID])).toEqual({ ok: true, value: JOB_ID });
  });

  it("accepts a mixed-case UUID", () => {
    const upper = JOB_ID.toUpperCase();
    expect(checkJobIdArgs([upper])).toEqual({ ok: true, value: upper });
  });

  it("rejects zero arguments", () => {
    expect(checkJobIdArgs([])).toEqual({ ok: false, reason: "argument-count" });
  });

  it("rejects more than one argument", () => {
    expect(checkJobIdArgs([JOB_ID, JOB_ID])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a non-string argument", () => {
    expect(checkJobIdArgs([42])).toEqual({ ok: false, reason: "id-not-uuid" });
  });

  it("rejects a malformed UUID", () => {
    expect(checkJobIdArgs(["not-a-uuid"])).toEqual({
      ok: false,
      reason: "id-not-uuid",
    });
  });
});

describe("checkListJobsArgs", () => {
  it("accepts zero arguments (no filter)", () => {
    expect(checkListJobsArgs([])).toEqual({ ok: true, value: undefined });
  });

  it.each([
    "created",
    "validating",
    "waiting",
    "running",
    "paused",
    "completed",
    "failed",
    "cancelled",
  ])("accepts the ADR-0008 status value %s", (status) => {
    expect(checkListJobsArgs([status])).toEqual({ ok: true, value: status });
  });

  it("rejects an unknown status value", () => {
    expect(checkListJobsArgs(["bogus"])).toEqual({
      ok: false,
      reason: "status-invalid",
    });
  });

  it("rejects a non-string status argument", () => {
    expect(checkListJobsArgs([42])).toEqual({
      ok: false,
      reason: "status-invalid",
    });
  });

  it("rejects more than one argument", () => {
    expect(checkListJobsArgs(["waiting", "extra"])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });
});
