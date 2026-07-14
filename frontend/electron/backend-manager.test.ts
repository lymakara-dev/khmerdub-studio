import { describe, expect, it, vi, beforeEach } from "vitest";
import { EventEmitter } from "node:events";
import type { ChildProcess } from "node:child_process";
import { spawn } from "node:child_process";
import { BackendManager } from "./backend-manager";
import type { BackendConfig } from "./config";

vi.mock("node:child_process", () => ({
  spawn: vi.fn(),
}));

vi.mock("./logger", () => ({
  createLogger: () => ({
    info: vi.fn(),
    warn: vi.fn(),
    error: vi.fn(),
  }),
}));

function makeConfig(overrides: Partial<BackendConfig["spawn"]> = {}): BackendConfig {
  return {
    host: "127.0.0.1",
    port: 8000,
    baseUrl: "http://127.0.0.1:8000",
    healthUrl: "http://127.0.0.1:8000/api/v1/health",
    eventsUrl: "http://127.0.0.1:8000/api/v1/events",
    spawn: {
      command: "uv",
      args: ["run", "python", "-m", "uvicorn"],
      cwd: "/repo",
      ...overrides,
    },
    healthRequestTimeoutMs: 5000,
    apiRequestTimeoutMs: 30000,
    healthPollIntervalMs: 500,
    startupTimeoutMs: 30000,
    shutdownTimeoutMs: 5000,
    sseReconnectDelayMs: 2000,
  };
}

function makeFakeChild(): ChildProcess {
  const child = new EventEmitter() as unknown as ChildProcess;
  (child as unknown as { stdout: EventEmitter }).stdout = Object.assign(new EventEmitter(), {
    setEncoding: () => undefined,
  });
  (child as unknown as { stderr: EventEmitter }).stderr = Object.assign(new EventEmitter(), {
    setEncoding: () => undefined,
  });
  (child as unknown as { kill: () => boolean }).kill = () => true;
  return child;
}

describe("BackendManager spawn env", () => {
  beforeEach(() => {
    vi.mocked(spawn).mockImplementation(() => makeFakeChild());
  });

  it("merges config.spawn.env over process.env when spawning", async () => {
    const config = makeConfig({
      env: { KHMERDUB_DATA_DIRECTORY: "/home/user/.config/KhmerDub Studio" },
    });
    const manager = new BackendManager(config);

    void manager.start();
    await Promise.resolve();

    expect(spawn).toHaveBeenCalledTimes(1);
    const options = vi.mocked(spawn).mock.calls[0]?.[2] as { env?: Record<string, string> };
    expect(options.env?.["KHMERDUB_DATA_DIRECTORY"]).toBe("/home/user/.config/KhmerDub Studio");
    expect(options.env?.["PATH"]).toBe(process.env["PATH"]);
  });

  it("spawns with process.env unchanged when spawn.env is undefined", async () => {
    const config = makeConfig();
    const manager = new BackendManager(config);

    void manager.start();
    await Promise.resolve();

    const options = vi.mocked(spawn).mock.calls[0]?.[2] as { env?: Record<string, string> };
    expect(options.env?.["PATH"]).toBe(process.env["PATH"]);
  });
});
