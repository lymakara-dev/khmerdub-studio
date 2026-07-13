# Manual QA Checklist

> Converts handbook part 14 (Testing Strategy)'s "Manual Testing" and
> "Release Checklist" sections into an actual reusable checklist
> (ADR-0021). Run before any phase closure that touches UI/UX, and in
> full before a release candidate (Phase 25).

## UI Responsiveness

- [ ] Every page loads without a visible layout shift after data arrives
- [ ] Long lists (Project Library, Queue) scroll smoothly with 20+ items
- [ ] No UI action blocks the renderer for more than ~200ms (dev tools
      Performance tab, or just visible jank)

## Accessibility

- [ ] Every interactive element (button, link, form field) is reachable
      via Tab, in a sensible order
- [ ] Every form field has an associated, visible label
- [ ] Color is never the only signal for state (e.g. error text has an
      icon or wording, not just red color)

## Keyboard Shortcuts

- [ ] Every documented shortcut (check `frontend/src/` for a shortcuts
      registry/help panel) actually fires the action it claims to
- [ ] No shortcut fires unexpectedly while a text input has focus

## Timeline / Translation Review

- [ ] Editing a Khmer translation and marking it reviewed persists after
      a page reload
- [ ] The waveform view renders correctly for both a short and a longer
      real audio segment (not just synthetic test fixtures)

## Settings

- [ ] Changing each settings tab's values persists after an app restart
- [ ] An invalid value (e.g. out-of-range concurrency) is rejected with
      a clear error, not a silent failure

## Export Wizard

- [ ] Each export format (MP4/MOV/MKV/WAV/MP3/SRT/VTT) actually produces
      a valid file, verified by opening/playing it or checking it with
      `ffprobe`
- [ ] Export of a project with a failed or in-progress job degrades
      gracefully (clear messaging, not a crash)

## Smoke Test (run every phase closure)

- [ ] Import a real video
- [ ] Run it through the full pipeline (or confirm each stage
      individually via the Queue page)
- [ ] Confirm the dashboard reflects genuine, non-zero activity
      afterward

## Release Checklist (Phase 25 gate — not every phase)

- [ ] All automated tests pass (backend + frontend, CI green)
- [ ] No known critical defects open
- [ ] Documentation (`ROADMAP.md`, `TASKS.md`, ADRs) reflects the actual
      shipped state
- [ ] This full checklist has been run manually at least once against a
      packaged build, not just `npm run dev`/`uv run uvicorn`
