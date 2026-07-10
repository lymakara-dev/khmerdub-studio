/**
 * Project list item component tests (ADR-0006: jsdom + React Testing
 * Library; part 06 "Mock IPC during frontend tests"). Phase 5 covered
 * this row through `projects-page.test.tsx`; Phase 17 WP-3 gives it a
 * dedicated file for the thumbnail behavior (ADR-0017: the card image
 * with the placeholder as fallback), mirroring how Phase 8 WP-4 split
 * `video-list-item.test.tsx` out for the same reason. The service layer
 * (`project-service`) is mocked; the `useProjectThumbnail` TanStack
 * Query hook runs for real, matching every other component test here.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ProjectListItem } from "@/components/projects/project-list-item";
import { ApiError } from "@/services/api-error";
import { getProjectThumbnail } from "@/services/project-service";
import type { Project } from "@/types/project";

vi.mock("@/services/project-service", () => ({
  getProjectThumbnail: vi.fn(),
}));

const getProjectThumbnailMock = vi.mocked(getProjectThumbnail);

function makeProject(overrides: Partial<Project> = {}): Project {
  return {
    id: "proj-1",
    name: "Demo",
    rootPath: "/media/demo",
    description: null,
    thumbnailPath: null,
    lastOpenedAt: null,
    createdAt: "2026-07-05T09:00:00Z",
    updatedAt: "2026-07-05T09:00:00Z",
    ...overrides,
  };
}

function renderItem(project: Project = makeProject()) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  function Wrapper({ children }: { readonly children: ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <ul>{children}</ul>
      </QueryClientProvider>
    );
  }
  return render(
    <ProjectListItem
      project={project}
      isActive={false}
      isOpening={false}
      onOpen={vi.fn()}
      onRename={vi.fn()}
      onDelete={vi.fn()}
    />,
    { wrapper: Wrapper },
  );
}

/** The aria-hidden placeholder slot (the only div marked aria-hidden). */
function placeholderSlot(container: HTMLElement): Element | null {
  return container.querySelector('div[aria-hidden="true"]');
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("thumbnail", () => {
  it("renders the placeholder while the thumbnail is still loading", () => {
    getProjectThumbnailMock.mockReturnValue(new Promise(() => undefined));

    const { container } = renderItem();

    expect(container.querySelector("img")).toBeNull();
    expect(placeholderSlot(container)).not.toBeNull();
  });

  it("keeps the placeholder for the null-content success state (ADR-0017)", async () => {
    getProjectThumbnailMock.mockResolvedValue({
      contentBase64: null,
      mimeType: null,
    });

    const { container } = renderItem();

    await waitFor(() => {
      expect(getProjectThumbnailMock).toHaveBeenCalledExactlyOnceWith(
        "proj-1",
        expect.any(AbortSignal),
      );
    });
    expect(container.querySelector("img")).toBeNull();
    expect(placeholderSlot(container)).not.toBeNull();
  });

  it("renders the real thumbnail as a data URL once content exists", async () => {
    getProjectThumbnailMock.mockResolvedValue({
      contentBase64: "ZmFrZS1qcGVn",
      mimeType: "image/jpeg",
    });

    const { container } = renderItem();

    await waitFor(() => {
      expect(container.querySelector("img")).not.toBeNull();
    });
    const img = container.querySelector("img") as HTMLImageElement;
    expect(img.src).toBe("data:image/jpeg;base64,ZmFrZS1qcGVn");
    expect(placeholderSlot(container)).toBeNull();
  });

  it("falls back to the placeholder when the thumbnail request fails", async () => {
    getProjectThumbnailMock.mockRejectedValue(
      new ApiError({
        code: "BACKEND_UNREACHABLE",
        message: "The backend could not be reached.",
        recoverable: true,
      }),
    );

    const { container } = renderItem();

    await waitFor(() => {
      expect(getProjectThumbnailMock).toHaveBeenCalled();
    });
    expect(container.querySelector("img")).toBeNull();
    expect(placeholderSlot(container)).not.toBeNull();
  });
});

describe("row content", () => {
  it("still renders the project metadata alongside the thumbnail slot", async () => {
    getProjectThumbnailMock.mockResolvedValue({
      contentBase64: null,
      mimeType: null,
    });

    const { container } = renderItem(
      makeProject({ description: "A demo project" }),
    );

    await waitFor(() => {
      expect(getProjectThumbnailMock).toHaveBeenCalled();
    });
    expect(container.textContent).toContain("Demo");
    expect(container.textContent).toContain("/media/demo");
    expect(container.textContent).toContain("A demo project");
    expect(container.textContent).toContain("Never opened");
  });
});
