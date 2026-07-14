# Phase 23 — Packaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a real, working Linux AppImage that runs the FastAPI backend from a bundled, CUDA-enabled Python runtime — no `uv`/Python/source-checkout required on the target machine (ADR-0023).

**Architecture:** A build-time script produces a relocatable, production-only Python 3.13 runtime (CUDA torch included) by copying `uv`'s managed standalone interpreter and installing this project's core dependencies directly into it. `electron-builder` bundles that runtime as an `extraResource` and packages a Linux AppImage. At runtime, `createShellConfig(isPackaged)` branches: dev keeps the existing `uv run` spawn; packaged mode spawns the bundled interpreter with a new `KHMERDUB_DATA_DIR` env var pointing at `app.getPath("userData")` (an AppImage mount is read-only, so the dev-tree-relative `data_directory` default can't be used).

**Tech Stack:** `uv` (Python runtime bundling), `electron-builder` (new dependency, AppImage target only), existing Vitest/pytest tooling. No new backend dependencies.

## Global Constraints

* Platform: Linux only. Format: AppImage only. No Windows/macOS, no deb/rpm.
* Auto-update: out of scope entirely — no `electron-updater`, no update feed, no code signing.
* Bundled torch: CUDA-enabled, matching this dev machine (a CUDA wheel runs fine without a GPU present — `torch.cuda.is_available()` just returns `False`).
* **No backend Python changes for migration safety** — `create_pre_migration_backup()` (`backend/app/infrastructure/database/backup.py`) already runs unconditionally before every Alembic migration and is already tested (`test_backup.py`). Do not reimplement or duplicate this.
* `BackendSpawnConfig` (`frontend/electron/config.ts`) gains an optional `env` field; `backend-manager.ts`'s `spawn()` call merges it over `process.env` — the only change to `backend-manager.ts` in this entire phase.
* `KHMERDUB_DATA_DIR` is environment-supplied at spawn time, not user-tunable — do not add it to `backend/app/config/settings_registry.py`'s whitelist.
* CI packaging job uploads the AppImage as a build artifact only — no GitHub Release, no tag-triggered publish.
* `assets/` has no icon file today — electron-builder's default icon is fine for this phase; do not create custom icon artwork (out of scope, a design task).

---

### Task 1: `BackendSpawnConfig` gains an `env` field, threaded through `spawn()`

**Files:**
- Modify: `frontend/electron/config.ts:43-47` (`BackendSpawnConfig` interface)
- Modify: `frontend/electron/backend-manager.ts:68-71` (the `spawn()` call)
- Test: `frontend/electron/backend-manager.test.ts` (new file — this module currently has zero test coverage)

**Interfaces:**
- Consumes: nothing new.
- Produces: `BackendSpawnConfig.env?: Readonly<Record<string, string>>`. Task 2 sets this field for the packaged branch.

- [ ] **Step 1: Write the failing test**

```typescript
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
      env: { KHMERDUB_DATA_DIR: "/home/user/.config/KhmerDub Studio" },
    });
    const manager = new BackendManager(config);

    void manager.start();
    await Promise.resolve();

    expect(spawn).toHaveBeenCalledTimes(1);
    const options = vi.mocked(spawn).mock.calls[0]?.[2] as { env?: Record<string, string> };
    expect(options.env?.["KHMERDUB_DATA_DIR"]).toBe("/home/user/.config/KhmerDub Studio");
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
```

Mirrors this suite's established mocking convention (`vi.mock("module", factory)`, e.g. `active-project.test.ts`/`dialogs.test.ts`'s `vi.mock("./logger", ...)`) rather than `vi.spyOn` on a namespace import — more reliable for a Node built-in and consistent with every other test file in this directory. Check `backend-manager.ts`'s actual `createLogger` import path/shape before writing the `./logger` mock factory; adjust the mocked shape to match if `createLogger` returns additional methods the class calls.

- [ ] **Step 2: Run test to verify it fails**

Run (from `frontend/`): `npx vitest run electron/backend-manager.test.ts`
Expected: FAIL — `options.env` is `undefined` (the current `spawn()` call passes no `env` key at all).

- [ ] **Step 3: Write the implementation**

In `frontend/electron/config.ts`, change the `BackendSpawnConfig` interface:

```typescript
export interface BackendSpawnConfig {
  readonly command: string;
  readonly args: readonly string[];
  readonly cwd: string;
  /** Extra environment variables merged over `process.env` when spawning. */
  readonly env?: Readonly<Record<string, string>>;
}
```

In `frontend/electron/backend-manager.ts`, change the `spawn()` call inside `start()`:

```typescript
      this.child = spawn(this.config.spawn.command, this.config.spawn.args, {
        cwd: this.config.spawn.cwd,
        env: { ...process.env, ...this.config.spawn.env },
        stdio: ["ignore", "pipe", "pipe"],
      });
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx vitest run electron/backend-manager.test.ts`
Expected: PASS (2 tests)

- [ ] **Step 5: Quality gates for this task**

Run (from `frontend/`): `npx tsc -b && npm run lint`
Expected: both clean, zero new errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/electron/config.ts frontend/electron/backend-manager.ts frontend/electron/backend-manager.test.ts
git commit -m "feat: thread an env field through the backend spawn config (Phase 23)"
```

---

### Task 2: `createShellConfig` packaged-mode branch

**Files:**
- Modify: `frontend/electron/config.ts` (`createShellConfig`)
- Test: `frontend/electron/config.test.ts` (new file — this module currently has zero test coverage)

**Interfaces:**
- Consumes: `BackendSpawnConfig.env` from Task 1.
- Produces: `createShellConfig(isPackaged: boolean, userDataDir?: string, resourcesPath?: string)` — packaged branch produces a bundled-interpreter spawn command and `KHMERDUB_DATA_DIR` env entry. `userDataDir`/`resourcesPath` are optional and only meaningful when `isPackaged` is `true`; `main.ts`'s real call site passes `app.getPath("userData")` and `process.resourcesPath`. Threading `resourcesPath` in explicitly (rather than reading Electron's ambient `process.resourcesPath` inside this function) is required, not just a style choice: `process.resourcesPath` is `undefined` under Vitest (plain Node, not Electron), and `path.join(undefined, ...)` throws — this function must stay callable with zero Electron globals present, matching why `isPackaged` itself is already a parameter rather than read from `app.isPackaged` internally.

- [ ] **Step 1: Write the failing test**

```typescript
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

  it("sets KHMERDUB_DATA_DIR from the provided userData path in packaged mode", () => {
    const config = createShellConfig(
      true,
      "/home/user/.config/KhmerDub Studio",
      "/opt/KhmerDub Studio/resources",
    );

    expect(config.backend.spawn.env?.["KHMERDUB_DATA_DIR"]).toBe(
      "/home/user/.config/KhmerDub Studio",
    );
  });

  it("does not set KHMERDUB_DATA_DIR in dev mode", () => {
    const config = createShellConfig(false);

    expect(config.backend.spawn.env).toBeUndefined();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx vitest run electron/config.test.ts`
Expected: FAIL — `createShellConfig` currently takes one parameter and always returns the `uv run` spawn shape regardless of `isPackaged`.

- [ ] **Step 3: Write the implementation**

In `frontend/electron/config.ts`, change `createShellConfig`'s signature and the `spawn` construction:

```typescript
/**
 * Build the shell configuration.
 *
 * @param isPackaged Pass `app.isPackaged`; injected so this module stays
 * testable without Electron.
 * @param userDataDir Pass `app.getPath("userData")` in packaged mode
 * (an AppImage mount is read-only, so the backend's data directory
 * cannot stay the dev-tree-relative default). Unused in dev mode.
 * @param resourcesPath Pass `process.resourcesPath` in packaged mode
 * (locates the bundled Python runtime). Unused in dev mode. Threaded
 * in explicitly, like `isPackaged`/`userDataDir`, so this function
 * stays callable under plain Node (Vitest) without any Electron
 * globals present.
 */
export function createShellConfig(
  isPackaged: boolean,
  userDataDir?: string,
  resourcesPath?: string,
): ShellConfig {
  // Compiled output lives in frontend/electron/dist/, so the repository
  // root is three levels up.
  const repoRoot = path.resolve(__dirname, "..", "..", "..");

  const host = process.env["KHMERDUB_HOST"] ?? DEFAULT_BACKEND_HOST;
  const port = resolveBackendPort(process.env["KHMERDUB_PORT"]);
  const baseUrl = `http://${host}:${String(port)}`;

  const spawn: BackendSpawnConfig = isPackaged
    ? {
        command: path.join(resourcesPath ?? "", "python-runtime", "bin", "python3.13"),
        args: [
          "-m",
          "uvicorn",
          "backend.app.main:app",
          "--host",
          host,
          "--port",
          String(port),
        ],
        cwd: resourcesPath ?? repoRoot,
        env: userDataDir === undefined ? undefined : { KHMERDUB_DATA_DIR: userDataDir },
      }
    : {
        command: "uv",
        args: [
          "run",
          "--extra",
          "dev",
          "python",
          "-m",
          "uvicorn",
          "backend.app.main:app",
          "--host",
          host,
          "--port",
          String(port),
        ],
        cwd: repoRoot,
      };

  return {
    appName: APP_DISPLAY_NAME,
    isDev: !isPackaged,
    repoRoot,
    preloadPath: path.join(__dirname, "preload.js"),
    devServerUrl: process.env["VITE_DEV_SERVER_URL"] ?? DEFAULT_DEV_SERVER_URL,
    rendererIndexPath: path.resolve(__dirname, "..", "..", "dist", "index.html"),
    backend: {
      host,
      port,
      baseUrl,
      healthUrl: `${baseUrl}/api/v1/health`,
      eventsUrl: `${baseUrl}/api/v1/events`,
      spawn,
      healthRequestTimeoutMs: HEALTH_REQUEST_TIMEOUT_MS,
      apiRequestTimeoutMs: API_REQUEST_TIMEOUT_MS,
      healthPollIntervalMs: HEALTH_POLL_INTERVAL_MS,
      startupTimeoutMs: BACKEND_STARTUP_TIMEOUT_MS,
      shutdownTimeoutMs: BACKEND_SHUTDOWN_TIMEOUT_MS,
      sseReconnectDelayMs: SSE_RECONNECT_DELAY_MS,
    },
    window: {
      width: WINDOW_DEFAULT_WIDTH,
      height: WINDOW_DEFAULT_HEIGHT,
      minWidth: WINDOW_MIN_WIDTH,
      minHeight: WINDOW_MIN_HEIGHT,
    },
  };
}
```

`resourcesPath ?? ""` (rather than throwing when packaged mode is requested without a `resourcesPath`) keeps this a pure, always-safe-to-call function; the real call site (`main.ts`, below) always supplies a real value from Electron in practice, so this fallback only matters for a test that deliberately omits it, which none in Step 1 do.

In `frontend/electron/main.ts`, update the call site:

```typescript
    config = createShellConfig(
      app.isPackaged,
      app.getPath("userData"),
      process.resourcesPath,
    );
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `npx vitest run electron/config.test.ts`
Expected: PASS (4 tests)

- [ ] **Step 5: Quality gates for this task**

Run (from `frontend/`): `npx tsc -b && npm run lint && npm test`
Expected: all clean, full existing suite green plus this task's new tests.

- [ ] **Step 6: Commit**

```bash
git add frontend/electron/config.ts frontend/electron/config.test.ts frontend/electron/main.ts
git commit -m "feat: packaged-mode backend spawn config with bundled interpreter (Phase 23)"
```

---

**(WP-1 ends here — Tasks 1-2 are normal-sized, low-risk, fully unit-testable code changes. WP-2, Tasks 3-6 below, involves multi-gigabyte downloads, a real electron-builder package build, and launching a real GUI application — dispatch and execute it separately, monitoring disk space throughout.)**

---

### Task 3: Build script for the bundled Python runtime

**Files:**
- Create: `scripts/build_python_runtime.sh`

**Interfaces:**
- Consumes: `pyproject.toml`'s `[project.dependencies]` (11 core deps, no `dev` extra).
- Produces: `dist/python-runtime/` — a self-contained Python 3.13 installation with this project's core dependencies installed into its own site-packages. Task 4 bundles this directory as an `electron-builder` `extraResource`.

**Why this can't just be `uv venv`:** `uv`'s managed Python installations live in a shared cache (`uv python dir`, e.g. `~/.local/share/uv/python/cpython-3.13.x-linux-x86_64-gnu/`), separate from any venv. A `uv venv <path>` typically produces an interpreter that is a symlink into that shared cache, not a self-contained copy — bundling only the venv directory would silently break once the shared cache path isn't present on the target machine (or once electron-builder repackages the tree, since symlinks pointing *outside* the copied tree don't resolve). The fix: copy the managed standalone interpreter itself (python-build-standalone builds are explicitly designed to be relocated wholesale) and install dependencies directly into its own site-packages — no separate venv layer, nothing to symlink back to the original machine.

- [ ] **Step 1: Write the script**

```bash
#!/usr/bin/env bash
# Build a self-contained, relocatable Python runtime for the packaged
# Electron app (ADR-0023). Copies uv's managed standalone CPython build
# wholesale (not a venv symlinked into it) and installs this project's
# core (non-dev) dependencies directly into its own site-packages.
set -euo pipefail

PYTHON_VERSION="3.13"
RUNTIME_DIR="dist/python-runtime"

echo "==> Ensuring uv-managed Python ${PYTHON_VERSION} is installed"
uv python install "${PYTHON_VERSION}"

SOURCE_DIR="$(uv python find "${PYTHON_VERSION}" --system 2>/dev/null || true)"
if [ -z "${SOURCE_DIR}" ]; then
  # uv python find returns the interpreter binary path; resolve to its
  # installation root (two levels up from bin/pythonX.Y).
  SOURCE_DIR="$(dirname "$(dirname "$(uv python find "${PYTHON_VERSION}")")")"
else
  SOURCE_DIR="$(dirname "$(dirname "${SOURCE_DIR}")")"
fi
echo "==> Source managed Python install: ${SOURCE_DIR}"

echo "==> Removing any previous runtime at ${RUNTIME_DIR}"
rm -rf "${RUNTIME_DIR}"
mkdir -p "$(dirname "${RUNTIME_DIR}")"

echo "==> Copying managed Python install (dereferencing symlinks)"
cp -rL "${SOURCE_DIR}" "${RUNTIME_DIR}"

RUNTIME_PYTHON="${RUNTIME_DIR}/bin/python${PYTHON_VERSION}"
if [ ! -x "${RUNTIME_PYTHON}" ]; then
  echo "ERROR: expected interpreter not found at ${RUNTIME_PYTHON}" >&2
  find "${RUNTIME_DIR}/bin" -maxdepth 1 >&2
  exit 1
fi

echo "==> Installing core (non-dev) dependencies into the copied runtime"
uv pip install --python "${RUNTIME_PYTHON}" .

echo "==> Verifying no symlinks in the runtime point outside it"
ABS_RUNTIME_DIR="$(cd "${RUNTIME_DIR}" && pwd)"
EXTERNAL_LINKS=0
while IFS= read -r -d '' link; do
  target="$(readlink -f "${link}")"
  case "${target}" in
    "${ABS_RUNTIME_DIR}"/*) ;;
    *)
      echo "EXTERNAL SYMLINK: ${link} -> ${target}"
      EXTERNAL_LINKS=1
      ;;
  esac
done < <(find "${RUNTIME_DIR}" -type l -print0)

if [ "${EXTERNAL_LINKS}" -ne 0 ]; then
  echo "ERROR: runtime is not fully self-contained (external symlinks found above)." >&2
  echo "Re-run with 'cp -rL' already applied above did not catch every case --" >&2
  echo "inspect the paths printed above and adjust the copy step." >&2
  exit 1
fi

echo "==> Verifying the runtime actually imports its core dependencies"
"${RUNTIME_PYTHON}" -c "import fastapi, uvicorn, torch, transformers, faster_whisper, sqlalchemy, alembic; print('OK:', torch.__version__, 'cuda available:', torch.cuda.is_available())"

echo "==> Runtime size:"
du -sh "${RUNTIME_DIR}"

echo "==> Done: ${RUNTIME_DIR}"
```

Make it executable:

```bash
chmod +x scripts/build_python_runtime.sh
```

- [ ] **Step 2: Run it and verify real relocatability**

Run: `./scripts/build_python_runtime.sh`

Expected: completes with `OK: <torch version> cuda available: True` (this machine has a real NVIDIA GPU with working CUDA per every prior phase's live checks) and no `EXTERNAL SYMLINK` lines. **Watch disk usage while this runs** (`df -h .` before and after) — the CUDA torch download/install is multi-gigabyte; stop and report if free space drops below ~5GB rather than letting the machine run out of disk mid-build.

Then verify TRUE relocatability, not just "no external symlinks were found by our own check" — copy the runtime to an unrelated path and run it from there:

```bash
cp -rL dist/python-runtime /tmp/runtime-relocation-check
/tmp/runtime-relocation-check/bin/python3.13 -c "import torch; print(torch.cuda.is_available())"
rm -rf /tmp/runtime-relocation-check
```

Expected: prints `True` from the relocated copy with no import errors — proves the runtime has no hidden dependency on its original build path.

- [ ] **Step 3: Commit**

```bash
git add scripts/build_python_runtime.sh
git commit -m "feat: build script for a relocatable bundled Python runtime (Phase 23)"
```

(`dist/` is already gitignored — the built runtime itself is never committed, only the script that produces it.)

---

### Task 4: `electron-builder` packaging config

**Files:**
- Modify: `frontend/package.json` (new dev dependency, new `build` config, new `package` script)

**Interfaces:**
- Consumes: `dist/python-runtime/` from Task 3 (repo-root relative — `frontend/`'s own `../dist/python-runtime`).
- Produces: `npm run package` (from `frontend/`) → a Linux AppImage under `frontend/release/`.

- [ ] **Step 1: Add the dependency**

Run (from `frontend/`): `npm install --save-dev electron-builder@^25`

- [ ] **Step 2: Add the `build` config and `package` script to `frontend/package.json`**

Add a top-level `"build"` key (electron-builder's config block) and a new script. The `scripts` block becomes:

```json
  "scripts": {
    "dev": "vite",
    "dev:electron": "npm run build:electron && concurrently -k -s first -n vite,electron \"vite\" \"wait-on tcp:5173 && electron .\"",
    "build": "tsc -b && vite build",
    "build:electron": "tsc -b electron",
    "package": "npm run build && npm run build:electron && electron-builder --linux AppImage",
    "lint": "oxlint",
    "preview": "vite preview",
    "test": "vitest run",
    "test:coverage": "vitest run --coverage"
  },
```

Add the `build` config as a new top-level key in the same file (electron-builder reads this directly from `package.json`):

```json
  "build": {
    "appId": "studio.khmerdub.app",
    "productName": "KhmerDub Studio",
    "directories": {
      "output": "release"
    },
    "files": [
      "electron/dist/**/*",
      "dist/**/*"
    ],
    "extraResources": [
      {
        "from": "../dist/python-runtime",
        "to": "python-runtime"
      }
    ],
    "linux": {
      "target": ["AppImage"],
      "category": "AudioVideo"
    }
  },
```

Note: `../dist/python-runtime` is relative to `frontend/` (where `package.json` and thus electron-builder's working directory live) and resolves to the repo-root `dist/python-runtime` Task 3 produces — confirm this path is correct by checking where Task 3's script actually wrote its output relative to the repo root before running the real package build.

- [ ] **Step 3: Run and verify the actual package build**

Run (from `frontend/`, after Task 3's runtime exists at `../dist/python-runtime`): `npm run package`

Expected: completes and produces a `.AppImage` file under `frontend/release/`. **Watch disk usage** — this copies the multi-gigabyte runtime into the package output; confirm free space before running. If it fails on a missing icon, electron-builder's own default icon is acceptable for this phase — do not create custom artwork, just confirm the build completes.

- [ ] **Step 4: Commit**

```bash
git add frontend/package.json frontend/package-lock.json
git commit -m "feat: electron-builder Linux AppImage packaging config (Phase 23)"
```

---

### Task 5: CI packaging job

**Files:**
- Modify: `.github/workflows/ci.yml` (new job)

**Interfaces:**
- Consumes: Tasks 1-4's code + `scripts/build_python_runtime.sh` + the `package` script.
- Produces: a new `package` CI job uploading the AppImage as a build artifact.

- [ ] **Step 1: Add the job**

Append a new job to `.github/workflows/ci.yml` (after the existing `frontend` job):

```yaml
  package:
    runs-on: ubuntu-latest
    needs: [backend, frontend]
    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v3
        with:
          python-version: "3.13"

      - name: Build bundled Python runtime
        run: ./scripts/build_python_runtime.sh

      - name: Install Node
        uses: actions/setup-node@v4
        with:
          node-version: "22"
          cache: "npm"
          cache-dependency-path: frontend/package-lock.json

      - name: Install frontend dependencies
        working-directory: frontend
        run: npm ci

      - name: Build AppImage
        working-directory: frontend
        run: npm run package

      - name: Upload AppImage artifact
        uses: actions/upload-artifact@v4
        with:
          name: khmerdub-studio-linux-appimage
          path: frontend/release/*.AppImage
          retention-days: 14
```

`needs: [backend, frontend]` gates packaging on the existing lint/test jobs passing first — no point spending CI minutes on a multi-gigabyte build if the code itself is broken. The CI runner's own GPU-less environment means `torch.cuda.is_available()` will report `False` there even though the wheel itself is CUDA-enabled — that's expected and fine, this job only proves the *build* succeeds reproducibly, not that CUDA works in CI (this dev machine's own smoke check in Task 6 covers that).

- [ ] **Step 2: Verify the workflow YAML is well-formed**

Run: `python3 -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"` (or any available YAML linter) to catch a syntax error before pushing — do not rely solely on GitHub's own validation after push.

- [ ] **Step 3: Commit**

```bash
git add .github/workflows/ci.yml
git commit -m "ci: build and upload the Linux AppImage as a CI artifact (Phase 23)"
```

Push this branch (or open the PR / let CI run on `main` per this repo's normal flow) and confirm the `package` job actually goes green on GitHub Actions before considering this task done — a CI job that only ever ran locally has not been verified.

---

### Task 6: End-to-end smoke check — the real AppImage, launched standalone

**Files:** none (verification-only task, no code changes)

**Interfaces:**
- Consumes: the `.AppImage` file Task 4 produced.
- Produces: nothing — this is this phase's equivalent of the project's established CDP live-check tradition, proving the packaged artifact itself works.

- [ ] **Step 1: Launch the real AppImage**

Run: `frontend/release/KhmerDub*Studio*.AppImage` (exact filename depends on `productName`/`version` — check `frontend/release/` for the actual name first) directly from a terminal, **not** via `npm run dev:electron` — this must be the actual packaged artifact, launched the way a real user would (double-click or `./KhmerDub-Studio-*.AppImage`), to prove the bundled runtime and `extraResources` wiring genuinely work outside the dev environment.

This will open a real window on the desktop — confirmed acceptable with the user before this phase's execution began.

- [ ] **Step 2: Verify it reaches a working state**

Confirm, in order:
1. The window opens without a "backend failed to start" error dialog.
2. The app's own health/status indicator (however the UI currently surfaces `backend:get-status`, per the existing IPC contract) shows the backend `running`, not `failed`.
3. Navigate to a page that requires a real backend call (e.g. the Projects list or Dashboard) and confirm it loads real data, not an error state.
4. Check the backend actually spawned from the bundled runtime, not `uv`: inspect the running process (`ps aux | grep python-runtime`) and confirm the command line points at `.../resources/python-runtime/bin/python3.13`, not `uv run`.
5. Quit the app cleanly and confirm the spawned backend process is no longer running (`ps aux | grep python-runtime` shows nothing) — proves shutdown handling still works with the new spawn path.

- [ ] **Step 3: Record the result**

If every check in Step 2 passes, this phase's core deliverable is proven working end-to-end. If anything fails, treat it as a real bug in Tasks 1-4 (most likely: a wrong `extraResources` path, a missing runtime dependency Task 3's import check didn't cover, or a `KHMERDUB_DATA_DIR` permissions issue) — fix it in the relevant task's files, rebuild (Task 3 → Task 4), and re-run this task's checks from Step 1. Do not consider the phase done until all five checks in Step 2 pass against a freshly built AppImage.

---

## Explicitly deferred (not this plan — recorded in ADR-0023)

* Windows and macOS packaging.
* deb/rpm/other Linux formats.
* Auto-update (electron-updater, update feed, signed metadata, rollback, delta updates).
* Code signing.
* A GitHub Release / public distribution channel.
* A backup-retention/cleanup policy for `create_pre_migration_backup()`'s unconditional per-launch backups (pre-existing, not introduced by this phase) — recorded as a TASKS.md Low Priority follow-up at phase closure.
