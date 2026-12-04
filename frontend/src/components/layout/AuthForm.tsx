"use client";

import Link from "next/link";
import { useLayoutEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { Card } from "@/components/shared/Card";
import { TextField } from "@/components/shared/Field";
import { useLogin, useRegister } from "@/hooks/useAuth";
import { ApiError } from "@/services/api/client";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const login = useLogin();
  const register = useRegister();
  const mutation = mode === "login" ? login : register;
  const [form, setForm] = useState({ email: "", password: "", display_name: "" });
  const [clientErrors, setClientErrors] = useState<Record<string, string>>({});

  // Next.js keeps visited pages mounted but hidden; never leave a password sitting in the DOM.
  useLayoutEffect(
    () => () => {
      setForm((f) => ({ ...f, password: "" }));
      setClientErrors({});
    },
    [],
  );

  const apiError = mutation.error instanceof ApiError ? mutation.error : null;
  const fieldErrors = { ...(apiError?.fieldErrors ?? {}), ...clientErrors };
  const formError = apiError && !Object.keys(apiError.fieldErrors).length ? apiError.message : mutation.error && !apiError ? "Could not reach the server. Check your connection." : null;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};
    if (mode === "register") {
      if (!form.display_name.trim()) errs.display_name = "Tell us what to call you";
      if (form.password.length < 8) errs.password = "Use at least 8 characters";
      else if (!/[a-z]/i.test(form.password) || !/\d/.test(form.password))
        errs.password = "Include at least one letter and one number";
    }
    setClientErrors(errs);
    if (Object.keys(errs).length) return;
    if (mode === "login") login.mutate({ email: form.email, password: form.password });
    else register.mutate(form);
  }

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  return (
    <Card className="p-6">
      <h1 className="text-lg font-semibold">{mode === "login" ? "Welcome back" : "Create your studio"}</h1>
      <p className="mt-1 text-sm text-muted">
        {mode === "login" ? "Sign in to open your music library." : "Free to start. No card needed."}
      </p>
      <form method="post" onSubmit={onSubmit} className="mt-6 flex flex-col gap-4" noValidate>
        {mode === "register" && (
          <TextField
            label="Your name"
            name="display_name"
            autoComplete="name"
            value={form.display_name}
            onChange={set("display_name")}
            error={fieldErrors.display_name}
            maxLength={120}
            required
          />
        )}
        <TextField
          label="Email"
          name="email"
          type="email"
          autoComplete="email"
          inputMode="email"
          value={form.email}
          onChange={set("email")}
          error={fieldErrors.email}
          required
        />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          value={form.password}
          onChange={set("password")}
          error={fieldErrors.password}
          hint={mode === "register" ? "At least 8 characters, with a letter and a number." : undefined}
          required
        />
        {formError && (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
            {formError}
          </p>
        )}
        <Button type="submit" size="lg" loading={mutation.isPending} className="mt-1 w-full justify-center">
          {mode === "login" ? "Sign in" : "Create account"}
        </Button>
      </form>
      <p className="mt-5 text-center text-sm text-muted">
        {mode === "login" ? (
          <>
            New here?{" "}
            <Link href="/register" className="text-accent hover:underline">
              Create an account
            </Link>
          </>
        ) : (
          <>
            Already have an account?{" "}
            <Link href="/login" className="text-accent hover:underline">
              Sign in
            </Link>
          </>
        )}
      </p>
    </Card>
  );
}
