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
# The copied tree still carries uv's PEP 668 EXTERNALLY-MANAGED marker
# (inherited from the managed install it was copied from). This is our
# own private, disposable copy -- not the shared original -- so
# --break-system-packages is the correct, uv-supported override here,
# not a package/version downgrade of any kind.
uv pip install --python "${RUNTIME_PYTHON}" --break-system-packages .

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
