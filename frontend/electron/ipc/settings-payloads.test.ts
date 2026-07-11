/**
 * Settings payload validation tests (part 12, Payload Validation; ADR-0019).
 * Mirrors the style of `project-payloads.test.ts`-equivalent coverage:
 * a pure function with no Electron dependency, so it is tested directly
 * with no mocks.
 */

import { describe, expect, it } from "vitest";

import { checkUpdateSettingsArgs } from "./settings-payloads";

describe("checkUpdateSettingsArgs", () => {
  it("accepts a payload with boolean, number, string, and null values", () => {
    const result = checkUpdateSettingsArgs([
      {
        queue_max_retries: 5,
        preserve_intermediate_media: true,
        ui_theme: "dark",
        whisper_model: null,
      },
    ]);
    expect(result).toEqual({
      ok: true,
      value: {
        queue_max_retries: 5,
        preserve_intermediate_media: true,
        ui_theme: "dark",
        whisper_model: null,
      },
    });
  });

  it("rejects zero arguments", () => {
    expect(checkUpdateSettingsArgs([])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects two arguments", () => {
    expect(checkUpdateSettingsArgs([{ a: 1 }, { b: 2 }])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects a non-object payload", () => {
    expect(checkUpdateSettingsArgs(["not-an-object"])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects an array payload", () => {
    expect(checkUpdateSettingsArgs([[1, 2, 3]])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects an empty payload", () => {
    expect(checkUpdateSettingsArgs([{}])).toEqual({
      ok: false,
      reason: "payload-empty",
    });
  });

  it("rejects a blank key", () => {
    expect(checkUpdateSettingsArgs([{ "": 5 }])).toEqual({
      ok: false,
      reason: "key-invalid",
    });
  });

  it("rejects an array value", () => {
    expect(checkUpdateSettingsArgs([{ queue_max_retries: [5] }])).toEqual({
      ok: false,
      reason: "value-invalid",
    });
  });

  it("rejects an object value", () => {
    expect(
      checkUpdateSettingsArgs([{ queue_max_retries: { nested: true } }]),
    ).toEqual({ ok: false, reason: "value-invalid" });
  });

  it("rejects an undefined value", () => {
    expect(
      checkUpdateSettingsArgs([{ queue_max_retries: undefined }]),
    ).toEqual({ ok: false, reason: "value-invalid" });
  });
});
