import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent, ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";

import { api, signIn } from "../api/client";
import type { User } from "../api/types";
import { USER_KEY } from "../auth/keys";
import { signUpOpen } from "../auth/signUp";
import { ErrorState } from "../components/states";
import { Button, TextField } from "../components/ui";

function useSignIn() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  return async (email: string, password: string) => {
    await signIn(email, password);
    queryClient.clear();
    queryClient.setQueryData(USER_KEY, await api.get<User>("/users/me"));
    await navigate(from, { replace: true });
  };
}

const read = (event: FormEvent<HTMLFormElement>) => {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
};

export function LoginPage() {
  const enter = useSignIn();
  const login = useMutation({
    mutationFn: ({ email = "", password = "" }: Record<string, string>) => enter(email, password),
  });
  return (
    <Entrance title="Sign in">
      <form className="space-y-4" onSubmit={(event) => login.mutate(read(event))}>
        <TextField label="Email" name="email" type="email" autoComplete="username" required />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
        {login.error && <ErrorState error={login.error} />}
        <Button type="submit" className="w-full" disabled={login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      {signUpOpen() && (
        <p className="mt-6 text-muted">
          New here?{" "}
          <Link to="/register" className="font-semibold text-accent underline underline-offset-2">
            Create an account
          </Link>
        </p>
      )}
    </Entrance>
  );
}

export function RegisterPage() {
  const enter = useSignIn();
  const register = useMutation({
    mutationFn: async ({ email = "", password = "", full_name }: Record<string, string>) => {
      await api.post("/auth/register", { email, password, full_name });
      await enter(email, password);
    },
  });
  return (
    <Entrance title="Create an account">
      <form className="space-y-4" onSubmit={(event) => register.mutate(read(event))}>
        <TextField label="Full name" name="full_name" autoComplete="name" maxLength={100} required />
        <TextField label="Email" name="email" type="email" autoComplete="username" required />
        <TextField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          maxLength={128}
          hint="At least 10 characters"
          required
        />
        {register.error && <ErrorState error={register.error} />}
        <Button type="submit" className="w-full" disabled={register.isPending}>
          {register.isPending ? "Creating account…" : "Create account"}
        </Button>
      </form>
      <p className="mt-6 text-muted">
        New accounts are Customer Success Managers. An administrator can change the role.{" "}
        <Link to="/login" className="font-semibold text-accent underline underline-offset-2">
          Sign in instead
        </Link>
      </p>
    </Entrance>
  );
}

function Entrance({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <title>{`${title} | RetainIQ`}</title>
      <div className="flex flex-col justify-between gap-10 bg-nav p-6 text-nav-ink sm:p-10 lg:p-14">
        <p className="flex items-center gap-2.5 text-lg font-bold text-white">
          <img src="/icon.svg" alt="" className="size-8 rounded-md ring-1 ring-white/20" />
          RetainIQ
        </p>
        <div className="max-w-md lg:pb-24">
          <p className="text-3xl leading-tight font-bold tracking-tight text-balance text-white sm:text-4xl">
            See which customers may leave, and what it would cost
          </p>
          <p className="mt-4 text-lg">
            Churn risk with reasons, revenue at stake, and who to contact first.
          </p>
        </div>
      </div>
      <main className="flex items-center bg-surface p-6 sm:p-10 lg:p-14">
        <div className="w-full max-w-sm">
          <h1 className="mb-6 text-2xl font-bold tracking-tight">{title}</h1>
          {children}
        </div>
      </main>
    </div>
  );
}
