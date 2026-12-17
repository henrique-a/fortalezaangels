import { cleanup, render, waitFor } from "@testing-library/react";
import fc from "fast-check";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ProfileGrid from "./ProfileGrid";
import PhotoStack from "./PhotoStack";
import ModelPage from "@/app/profiles/[id]/page";
import type { ProfileDetail, ProfileSummary } from "@/lib/api";

// The Model page reads its id from the router; everything else is real.
let currentId = "1";
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: currentId }),
}));

const RUNS = { numRuns: 100 };

const text = fc.stringMatching(/^[A-Za-z0-9]{1,12}( [A-Za-z0-9]{1,12}){0,3}$/);
const url = fc
  .tuple(fc.stringMatching(/^[a-z0-9]{1,12}$/), fc.stringMatching(/^[a-z0-9]{1,12}$/))
  .map(([host, file]) => `https://${host}.example.com/photos/${file}.jpg`);

const summaries: fc.Arbitrary<ProfileSummary[]> = fc
  .uniqueArray(fc.integer({ min: 1, max: 100000 }), { minLength: 0, maxLength: 12 })
  .chain((ids) =>
    fc.tuple(...ids.map(() => fc.record({ name: text, cover_photo_url: url }))).map((rows) =>
      rows.map((row, i) => ({ id: ids[i], ...row })),
    ),
  );

const detail: fc.Arbitrary<ProfileDetail> = fc
  .record({
    id: fc.integer({ min: 1, max: 100000 }),
    name: text,
    description: text,
    height: text,
    location: text,
    phone: fc.stringMatching(/^[0-9]{6,14}$/),
    price: fc.option(fc.integer({ min: 0, max: 1000000 }), { nil: null }),
    active: fc.constant(true),
    photoUrls: fc.uniqueArray(url, { minLength: 1, maxLength: 8 }),
  })
  .map(({ photoUrls, ...rest }) => ({
    ...rest,
    cover_photo_url: photoUrls[0],
    photos: photoUrls.map((u, i) => ({ id: i + 1, url: u, position: i })),
  }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Feature: model-listing-site, Property 3: Profile rendering contains required data", () => {
  // **Validates: Requirements 2.1, 3.1, 3.2**
  it("grid renders exactly one item per profile with its name and cover photo URL", () => {
    fc.assert(
      fc.property(summaries, (profiles) => {
        const { container, unmount } = render(<ProfileGrid profiles={profiles} />);
        const items = container.querySelectorAll("li");
        if (profiles.length === 0) {
          expect(items.length).toBe(0);
        } else {
          expect(items.length).toBe(profiles.length);
          profiles.forEach((profile, i) => {
            const item = items[i];
            expect(item.textContent).toContain(profile.name);
            const img = item.querySelector("img");
            expect(img?.getAttribute("src")).toBe(profile.cover_photo_url);
            expect(item.querySelector("a")?.getAttribute("href")).toBe(`/profiles/${profile.id}`);
          });
        }
        unmount();
      }),
      RUNS,
    );
  });

  it("photo stack renders photos in the order given", () => {
    fc.assert(
      fc.property(detail, (profile) => {
        const { container, unmount } = render(
          <PhotoStack photos={profile.photos} alt={profile.name} />,
        );
        const srcs = Array.from(container.querySelectorAll("img")).map((img) =>
          img.getAttribute("src"),
        );
        expect(srcs).toEqual(profile.photos.map((p) => p.url));
        unmount();
      }),
      RUNS,
    );
  });

  describe("Model page", () => {
    beforeEach(() => {
      currentId = "1";
    });

    it("renders name, description, height, location, phone and photos in API order", async () => {
      await fc.assert(
        fc.asyncProperty(detail, async (profile) => {
          vi.stubGlobal(
            "fetch",
            vi.fn(async () => new Response(JSON.stringify(profile), { status: 200 })),
          );
          currentId = String(profile.id);
          const { container, unmount } = render(<ModelPage />);
          await waitFor(() => expect(container.querySelector("h1")).not.toBeNull());
          const content = container.textContent ?? "";
          expect(container.querySelector("h1")?.textContent).toBe(profile.name);
          expect(content).toContain(profile.description);
          expect(content).toContain(profile.height);
          expect(content).toContain(profile.location);
          expect(content).toContain(profile.phone);
          const srcs = Array.from(container.querySelectorAll("img")).map((img) =>
            img.getAttribute("src"),
          );
          expect(srcs).toEqual(profile.photos.map((p) => p.url));
          unmount();
        }),
        RUNS,
      );
    }, 60000);
  });

  it("example: grid shows one item for a single profile", () => {
    const { container } = render(
      <ProfileGrid
        profiles={[{ id: 7, name: "Ana", cover_photo_url: "https://a.example.com/x.jpg" }]}
      />,
    );
    expect(container.querySelectorAll("li").length).toBe(1);
    expect(container.querySelector("img")?.getAttribute("src")).toBe(
      "https://a.example.com/x.jpg",
    );
  });
});
