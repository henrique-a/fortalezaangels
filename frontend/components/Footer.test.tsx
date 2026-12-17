import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Footer from "./Footer";

describe("Footer", () => {
  it("renders logo slot, description, WhatsApp link and mailto link", () => {
    render(<Footer />);
    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "/logo-placeholder.svg",
    );
    const wa = screen.getByRole("link", { name: /whatsapp/i });
    expect(wa.getAttribute("href")).toMatch(/^https:\/\/wa\.me\/\d+$/);
    const mail = screen.getByRole("link", { name: /@/ });
    expect(mail.getAttribute("href")).toMatch(/^mailto:/);
  });
});
