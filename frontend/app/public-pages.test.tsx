import { readFileSync } from "node:fs";
import path from "node:path";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import ProfilesPage from "@/app/profiles/page";
import ModelPage from "@/app/profiles/[id]/page";
import Footer from "@/components/Footer";
import { SITE_WHATSAPP_NUMBER } from "@/lib/config";
import { buildWhatsappLink } from "@/lib/whatsapp";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "7" }),
}));

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Home page (Req 1.1, 1.2, 1.3)", () => {
  it("shows title, description and both buttons with the right targets", () => {
    render(<HomePage />);
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/browse our profiles/i)).toBeInTheDocument();

    const view = screen.getByRole("link", { name: "View profiles" });
    expect(view).toHaveAttribute("href", "/profiles");

    const advertise = screen.getByRole("link", { name: "Advertise" });
    expect(advertise).toHaveAttribute("href", buildWhatsappLink(SITE_WHATSAPP_NUMBER));
  });
});

describe("Profiles page grid states (Req 2.5, 2.6)", () => {
  it("shows 'No profiles available' when the API returns an empty list", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, []));
    render(<ProfilesPage />);
    expect(await screen.findByText("No profiles available")).toBeInTheDocument();
  });

  it("shows an error with a retry button that reloads the profiles", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(500, { detail: "boom" }));
    render(<ProfilesPage />);

    const retry = await screen.findByRole("button", { name: "Retry" });
    expect(screen.getByRole("alert")).toBeInTheDocument();

    fetchMock.mockResolvedValueOnce(
      jsonResponse(200, [
        { id: 1, name: "Alice", cover_photo_url: "https://example.com/a.jpg" },
      ]),
    );
    fireEvent.click(retry);

    const link = await screen.findByRole("link", { name: /alice/i });
    expect(link).toHaveAttribute("href", "/profiles/1");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

describe("Model page (Req 3.6)", () => {
  it("shows 'Model not found' when the API answers 404", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(404, { detail: "Not found" }));
    render(<ModelPage />);
    await waitFor(() =>
      expect(screen.getByText("Model not found")).toBeInTheDocument(),
    );
  });
});

describe("Footer on every page (Req 4.3)", () => {
  it("is mounted in the root layout, which wraps every page", () => {
    // Rendering <html>/<body> inside the test container is not valid DOM,
    // so check the layout wiring from its source and render the Footer itself.
    const layoutSource = readFileSync(path.resolve(__dirname, "layout.tsx"), "utf8");
    expect(layoutSource).toMatch(/import Footer from "@\/components\/Footer"/);
    expect(layoutSource).toMatch(/\{children\}[\s\S]*<Footer \/>/);

    render(<Footer />);
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /whatsapp/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /@/ })).toHaveAttribute(
      "href",
      expect.stringMatching(/^mailto:/),
    );
  });
});
