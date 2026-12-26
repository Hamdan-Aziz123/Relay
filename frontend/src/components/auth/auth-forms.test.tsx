import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/app/(auth)/login/login-form";
import { SignupForm } from "@/app/(auth)/signup/signup-form";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

function renderWithQuery(ui: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

afterEach(() => {
  vi.unstubAllGlobals();
  replace.mockReset();
});

describe("LoginForm", () => {
  it("enables Sign in only when both fields are filled", async () => {
    renderWithQuery(<LoginForm />);
    const button = screen.getByRole("button", { name: "Sign in" });
    expect(button).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Email address"), "sarah@skylinerealty.pk");
    await userEvent.type(screen.getByLabelText("Password"), "wrongpass1");
    expect(button).toBeEnabled();
  });

  it("shows the server's message when the password is wrong", async () => {
    document.cookie = "relay_csrf=test-token; path=/";
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          { error: { code: "INVALID_CREDENTIALS", message: "That email and password don't match. Check them and try again." } },
          401,
        ),
      ),
    );
    renderWithQuery(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Email address"), "sarah@skylinerealty.pk");
    await userEvent.type(screen.getByLabelText("Password"), "wrongpass1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("don't match");
    expect(replace).not.toHaveBeenCalled();
  });

  it("can show the password", async () => {
    renderWithQuery(<LoginForm />);
    const field = screen.getByLabelText("Password");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(field).toHaveAttribute("type", "text");
  });
});

describe("SignupForm", () => {
  it("explains what is missing instead of sending a bad form", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderWithQuery(<SignupForm />);
    await userEvent.type(screen.getByLabelText(/Work email/), "ali@skylinerealty.pk");
    await userEvent.type(screen.getByLabelText(/^Password\s*\*?$/), "Skyline2026x");
    await userEvent.type(screen.getByLabelText(/Confirm password/), "Skyline2026");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByText("Passwords don’t match")).toBeInTheDocument();
    expect(screen.getByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Please accept the terms to continue.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("ticks password rules as they are met", async () => {
    renderWithQuery(<SignupForm />);
    await userEvent.type(screen.getByLabelText(/^Password\s*\*?$/), "Skyline-2026-x");
    expect(screen.getByText("At least 12 characters").closest("li")).toHaveTextContent("(done)");
    expect(screen.getByText("One symbol").closest("li")).toHaveTextContent("(done)");
  });
});
