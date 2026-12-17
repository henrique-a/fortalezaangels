import { expect, test, type Page } from "@playwright/test";

// Requirements: 2.2, 2.3, 5.1, 5.2, 5.3

const PIXEL =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="400"><rect width="300" height="400" fill="#ccc"/></svg>',
  );

const PROFILES = Array.from({ length: 12 }, (_, i) => ({
  id: i + 1,
  name: `Model ${i + 1}`,
  cover_photo_url: PIXEL,
}));

const WIDTHS = [320, 639, 640, 1920] as const;

function expectedColumns(width: number): number {
  if (width >= 1024) return 4; // lg
  if (width >= 640) return 3; // sm
  return 2;
}

async function mockProfiles(page: Page) {
  await page.route("**/api/profiles", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(PROFILES) }),
  );
}

async function expectNoHorizontalScroll(page: Page) {
  const { scrollWidth, clientWidth } = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
  }));
  expect(scrollWidth).toBeLessThanOrEqual(clientWidth);
}

async function distinctColumnCount(page: Page, selector: string): Promise<number> {
  return page.$$eval(selector, (els) => new Set(els.map((e) => Math.round(e.getBoundingClientRect().left))).size);
}

for (const width of WIDTHS) {
  test.describe(`viewport ${width}px`, () => {
    test.use({ viewport: { width, height: 800 } });

    test("home page has no horizontal scroll", async ({ page }) => {
      await page.goto("/");
      await expectNoHorizontalScroll(page);
    });

    test("profiles page has no horizontal scroll and the expected column count", async ({ page }) => {
      await mockProfiles(page);
      await page.goto("/profiles");
      await page.waitForSelector("ul.grid li a img");
      await expectNoHorizontalScroll(page);
      expect(await distinctColumnCount(page, "ul.grid > li")).toBe(expectedColumns(width));
    });

    test("interactive elements on the home page are at least 44x44 px", async ({ page }) => {
      await page.goto("/");
      const targets = page.locator(".touch-target");
      const count = await targets.count();
      expect(count).toBeGreaterThan(0);
      for (let i = 0; i < count; i++) {
        const box = await targets.nth(i).boundingBox();
        expect(box, `touch target #${i} is visible`).not.toBeNull();
        expect(box!.width).toBeGreaterThanOrEqual(44);
        expect(box!.height).toBeGreaterThanOrEqual(44);
      }
    });
  });
}

test.describe("profiles error state", () => {
  test.use({ viewport: { width: 320, height: 800 } });

  test("retry button is at least 44x44 px", async ({ page }) => {
    await page.route("**/api/profiles", (route) => route.fulfill({ status: 500, body: "error" }));
    await page.goto("/profiles");
    const retry = page.getByRole("button", { name: "Retry" });
    await expect(retry).toBeVisible();
    const box = await retry.boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(44);
    expect(box!.height).toBeGreaterThanOrEqual(44);
  });
});
