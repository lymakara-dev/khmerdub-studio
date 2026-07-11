/**
 * Provider payload validation tests (part 12, Payload Validation;
 * ADR-0019). Pure function with no Electron dependency, tested directly.
 */

import { describe, expect, it } from "vitest";

import { checkTestProviderArgs } from "./provider-payloads";

describe("checkTestProviderArgs", () => {
  it("accepts a well-formed payload", () => {
    expect(checkTestProviderArgs([{ provider_id: "faster-whisper" }])).toEqual({
      ok: true,
      value: { provider_id: "faster-whisper" },
    });
  });

  it("rejects zero arguments", () => {
    expect(checkTestProviderArgs([])).toEqual({
      ok: false,
      reason: "argument-count",
    });
  });

  it("rejects two arguments", () => {
    expect(
      checkTestProviderArgs([{ provider_id: "a" }, { provider_id: "b" }]),
    ).toEqual({ ok: false, reason: "argument-count" });
  });

  it("rejects a non-object payload", () => {
    expect(checkTestProviderArgs(["not-an-object"])).toEqual({
      ok: false,
      reason: "payload-not-object",
    });
  });

  it("rejects a missing provider_id", () => {
    expect(checkTestProviderArgs([{}])).toEqual({
      ok: false,
      reason: "provider-id-invalid",
    });
  });

  it("rejects a blank provider_id", () => {
    expect(checkTestProviderArgs([{ provider_id: "   " }])).toEqual({
      ok: false,
      reason: "provider-id-invalid",
    });
  });

  it("rejects a non-string provider_id", () => {
    expect(checkTestProviderArgs([{ provider_id: 7 }])).toEqual({
      ok: false,
      reason: "provider-id-invalid",
    });
  });

  it("rejects an unexpected field", () => {
    expect(
      checkTestProviderArgs([{ provider_id: "faster-whisper", extra: true }]),
    ).toEqual({ ok: false, reason: "unexpected-field" });
  });
});
