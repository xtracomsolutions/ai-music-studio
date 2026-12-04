import type { AuthResponse, Preferences, User } from "@/types/api";
import { request } from "./client";

export const authApi = {
  register: (body: { email: string; password: string; display_name: string }) =>
    request<AuthResponse>("/auth/register", { method: "POST", body }),
  login: (body: { email: string; password: string }) =>
    request<AuthResponse>("/auth/login", { method: "POST", body }),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  me: () => request<User>("/auth/me"),
};

export const usersApi = {
  updateProfile: (body: Partial<Pick<User["profile"], "display_name" | "bio" | "primary_instrument">>) =>
    request<User>("/users/me", { method: "PATCH", body }),
  preferences: () => request<Preferences>("/users/me/preferences"),
  updatePreferences: (body: Partial<Preferences>) =>
    request<Preferences>("/users/me/preferences", { method: "PATCH", body }),
};
