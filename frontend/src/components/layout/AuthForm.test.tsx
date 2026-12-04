import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, renderWithProviders } from "@/test/render";
import { AuthForm } from "./AuthForm";

afterEach(() => vi.restoreAllMocks());

describe("AuthForm", () => {
  it("validates the password before calling the API", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    renderWithProviders(<AuthForm mode="register" />);
    await userEvent.type(screen.getByLabelText("Your name"), "Nick");
    await userEvent.type(screen.getByLabelText("Email"), "nick@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "password");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Include at least one letter and one number")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shows the server's error message on a failed sign-in", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({ error: { code: "unauthorized", message: "Incorrect email or password", details: null } }, 401),
    );
    renderWithProviders(<AuthForm mode="login" />);
    await userEvent.type(screen.getByLabelText("Email"), "nick@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Incorrect email or password"));
  });
});
