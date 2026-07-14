import { describe, expect, it } from "vitest";
import { createShellConfig } from "./config";

describe("createShellConfig packaged mode", () => {
  it("spawns uv run in dev mode, unchanged from today", () => {
    const config = createShellConfig(false);

    expect(config.backend.spawn.command).toBe("uv");
    expect(config.backend.spawn.args).toContain("uvicorn");
    expect(config.backend.spawn.env).toBeUndefined();
  });

  it("spawns the bundled interpreter directly in packaged mode", () => {
    const config = createShellConfig(
      true,
      "/home/user/.config/KhmerDub Studio",
      "/opt/KhmerDub Studio/resources",
    );

    expect(config.backend.spawn.command).not.toBe("uv");
    expect(config.backend.spawn.command).toContain("python-runtime");
    expect(config.backend.spawn.command.startsWith("/opt/KhmerDub Studio/resources")).toBe(
      true,
    );
    expect(config.backend.spawn.args).not.toContain("run");
    expect(config.backend.spawn.args).toEqual(
      expect.arrayContaining(["-m", "uvicorn", "backend.app.main:app"]),
    );
  });

  it("sets KHMERDUB_DATA_DIRECTORY from the provided userData path in packaged mode", () => {
    const config = createShellConfig(
      true,
      "/home/user/.config/KhmerDub Studio",
      "/opt/KhmerDub Studio/resources",
    );

    expect(config.backend.spawn.env?.["KHMERDUB_DATA_DIRECTORY"]).toBe(
      "/home/user/.config/KhmerDub Studio",
    );
  });

  it("does not set KHMERDUB_DATA_DIRECTORY in dev mode", () => {
    const config = createShellConfig(false);

    expect(config.backend.spawn.env).toBeUndefined();
  });

  it("sets KHMERDUB_LOG_DIRECTORY under the userData path in packaged mode", () => {
    const config = createShellConfig(
      true,
      "/home/user/.config/KhmerDub Studio",
      "/opt/KhmerDub Studio/resources",
    );

    expect(config.backend.spawn.env?.["KHMERDUB_LOG_DIRECTORY"]).toBe(
      "/home/user/.config/KhmerDub Studio/logs/application",
    );
  });
});
