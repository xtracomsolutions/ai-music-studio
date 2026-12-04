import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Waveform } from "@/components/audio-player/Waveform";
import { jsonResponse, renderWithProviders } from "@/test/render";
import { UploadPanel } from "./UploadPanel";
import { YouTubePanel } from "./YouTubePanel";

afterEach(() => vi.restoreAllMocks());

const dest = { mode: "new" as const, title: "", projectId: "" };

describe("YouTubePanel", () => {
  it("explains audio limits and validates links before looking them up", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ items: [], total: 0, page: 1, page_size: 100 }));
    renderWithProviders(<YouTubePanel initialDestination={dest} />);
    expect(screen.getByText(/does/)).toHaveTextContent("does not download audio from YouTube");
    const input = screen.getByLabelText("YouTube link");
    await userEvent.type(input, "https://vimeo.com/123");
    await userEvent.tab();
    expect(screen.getByText("That isn't a YouTube video link.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Look up/ })).toBeDisabled();
    await userEvent.clear(input);
    await userEvent.type(input, "https://youtu.be/dQw4w9WgXcQ");
    expect(screen.getByRole("button", { name: /Look up/ })).toBeEnabled();
    expect(fetchMock.mock.calls.some(([u]) => String(u).includes("/import/youtube"))).toBe(false);
  });
});

describe("UploadPanel", () => {
  it("rejects a non-audio file instantly and keeps Upload disabled", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ items: [], total: 0, page: 1, page_size: 100 }));
    renderWithProviders(<UploadPanel initialDestination={dest} />);
    const input = screen.getByLabelText("Choose audio file");
    await userEvent.upload(input, new File(["%PDF"], "chart.pdf", { type: "application/pdf" }), { applyAccept: false });
    expect(await screen.findByRole("alert")).toHaveTextContent("doesn't look like an audio file");
    expect(screen.getByRole("button", { name: "Upload audio" })).toBeDisabled();
  });
});

describe("Waveform", () => {
  it("is a seekable slider when onSeek is given", () => {
    const onSeek = vi.fn();
    renderWithProviders(<Waveform peaks={[0.2, 1, 0.5]} progress={0.5} onSeek={onSeek} label="Waveform of song" />);
    const slider = screen.getByRole("slider", { name: "Waveform of song" });
    expect(slider).toHaveAttribute("aria-valuenow", "50");
  });
});
