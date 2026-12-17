import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace }),
}));

import AdminPage from "./page";
import LoginPage from "./login/page";
import AdminTable from "@/components/AdminTable";
import ProfileForm from "@/components/ProfileForm";
import { request, type ProfileDetail } from "@/lib/api";
import { getToken, setToken } from "@/lib/auth";

function makeJwt(expSecondsFromNow: number): string {
  const payload = { sub: "admin", exp: Math.floor(Date.now() / 1000) + expSecondsFromNow };
  return `header.${btoa(JSON.stringify(payload))}.signature`;
}

interface MockRoute {
  method: string;
  suffix: string;
  status: number;
  body?: unknown;
}

function mockFetch(routes: MockRoute[]) {
  const fn = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const route = routes.find((r) => r.method === method && url.endsWith(r.suffix));
    if (!route) return new Response(JSON.stringify({ detail: "not found" }), { status: 404 });
    if (route.status === 204) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(route.body ?? null), { status: route.status });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

const summaries = [
  { id: 1, name: "Alice", cover_photo_url: "/a.jpg", active: true },
  { id: 2, name: "Bella", cover_photo_url: "/b.jpg", active: false },
];

const detail: ProfileDetail = {
  id: 1,
  name: "Alice",
  description: "Nice description",
  height: "1.70 m",
  location: "Lisbon",
  phone: "+351912345678",
  price: 150,
  cover_photo_url: "/a1.jpg",
  active: false,
  photos: [
    { id: 11, url: "/a1.jpg", position: 0 },
    { id: 12, url: "/a2.jpg", position: 1 },
  ],
};

beforeEach(() => {
  push.mockClear();
  replace.mockClear();
  window.localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("Login page", () => {
  it("stores the token and redirects to /admin on success", async () => {
    mockFetch([
      {
        method: "POST",
        suffix: "/api/auth/login",
        status: 200,
        body: { access_token: "tok-123", token_type: "bearer" },
      },
    ]);
    render(<LoginPage />);
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/admin"));
    expect(getToken()).toBe("tok-123");
  });

  it("shows an error and stays on the page on invalid credentials", async () => {
    mockFetch([
      { method: "POST", suffix: "/api/auth/login", status: 401, body: { detail: "Invalid" } },
    ]);
    render(<LoginPage />);
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/invalid username or password/i);
    expect(push).not.toHaveBeenCalled();
    expect(getToken()).toBeNull();
  });
});

describe("Management page route guard", () => {
  it("redirects to the login page when there is no token", async () => {
    const fetchMock = mockFetch([]);
    render(<AdminPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin/login"));
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByText("Management")).not.toBeInTheDocument();
  });

  it("redirects and clears the token when it is expired", async () => {
    setToken(makeJwt(-60));
    mockFetch([]);
    render(<AdminPage />);
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin/login"));
    expect(getToken()).toBeNull();
  });
});

describe("401 handling", () => {
  it("clears the token and redirects to the login page on an admin 401", async () => {
    setToken(makeJwt(3600));
    mockFetch([{ method: "GET", suffix: "/api/admin/profiles", status: 401, body: {} }]);
    const assign = vi.fn();
    vi.stubGlobal("location", { assign });

    await expect(request("/api/admin/profiles", { admin: true })).rejects.toMatchObject({
      status: 401,
    });
    expect(getToken()).toBeNull();
    expect(assign).toHaveBeenCalledWith("/admin/login");
  });
});

describe("Management page list and delete", () => {
  beforeEach(() => {
    setToken(makeJwt(3600));
  });

  it("asks for confirmation, does not delete on cancel, removes the row on confirm", async () => {
    const fetchMock = mockFetch([
      { method: "GET", suffix: "/api/admin/profiles", status: 200, body: summaries },
      { method: "DELETE", suffix: "/api/admin/profiles/1", status: 204 },
    ]);
    render(<AdminPage />);
    expect(await screen.findAllByTestId("admin-row")).toHaveLength(2);

    // Cancel: dialog closes, nothing deleted.
    fireEvent.click(screen.getByRole("button", { name: "Delete Alice" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Alice");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);
    expect(screen.getAllByTestId("admin-row")).toHaveLength(2);

    // Confirm: DELETE sent and row removed.
    fireEvent.click(screen.getByRole("button", { name: "Delete Alice" }));
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }),
    );
    await waitFor(() => expect(screen.getAllByTestId("admin-row")).toHaveLength(1));
    expect(screen.queryByText("Alice")).not.toBeInTheDocument();
    expect(screen.getByText("Bella")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(true);
  });
});

describe("Inactive marking", () => {
  it("marks only inactive profiles with a badge", () => {
    render(<AdminTable profiles={summaries} onDelete={() => {}} />);
    const rows = screen.getAllByTestId("admin-row");
    expect(within(rows[0]).queryByTestId("inactive-badge")).not.toBeInTheDocument();
    expect(within(rows[1]).getByTestId("inactive-badge")).toBeInTheDocument();
  });
});

describe("Edit form prefill", () => {
  it("pre-fills all fields, photos and the active toggle from the profile", () => {
    render(<ProfileForm profile={detail} onSaved={() => {}} onCancel={() => {}} />);
    expect(screen.getByLabelText("Name")).toHaveValue("Alice");
    expect(screen.getByLabelText("Description")).toHaveValue("Nice description");
    expect(screen.getByLabelText("Height")).toHaveValue("1.70 m");
    expect(screen.getByLabelText("Location")).toHaveValue("Lisbon");
    expect(screen.getByLabelText("Phone")).toHaveValue("+351912345678");
    expect(screen.getByLabelText("Price")).toHaveValue(150);
    expect(screen.getByLabelText("Active")).not.toBeChecked();
    expect(screen.getAllByTestId("photo-item")).toHaveLength(2);
    const radios = screen.getAllByRole("radio");
    expect(radios[0]).toBeChecked();
    expect(radios[1]).not.toBeChecked();
  });

  it("shows 422 errors returned by the server", async () => {
    mockFetch([
      {
        method: "PATCH",
        suffix: "/api/admin/profiles/1",
        status: 422,
        body: { detail: [{ loc: ["body", "phone"], msg: "invalid phone" }] },
      },
    ]);
    render(<ProfileForm profile={detail} onSaved={() => {}} onCancel={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("phone: invalid phone");
  });
});
