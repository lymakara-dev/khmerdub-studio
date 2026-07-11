/**
 * Restart-note component tests (ADR-0019: "a visible 'takes effect after
 * restart' note wherever a displayed setting's requires_restart is
 * true"). No jest-dom — native DOM assertions only.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { RestartNote } from "@/components/settings/restart-note";

afterEach(() => {
  cleanup();
});

describe("RestartNote", () => {
  it("renders the restart note when requiresRestart is true", () => {
    render(<RestartNote requiresRestart={true} />);

    const note = screen.getByTestId("restart-note");
    expect(note).not.toBeNull();
    expect(note.textContent).toContain("restart");
  });

  it("renders nothing when requiresRestart is false", () => {
    render(<RestartNote requiresRestart={false} />);

    expect(screen.queryByTestId("restart-note")).toBeNull();
  });
});
