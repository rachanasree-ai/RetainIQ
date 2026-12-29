import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { api } from "../api/client";
import { useRiskLimits } from "../api/queries";
import type { RiskLimits, User } from "../api/types";
import { USER_KEY } from "../auth/keys";
import { useSession } from "../auth/session";
import { ErrorState, Loaded } from "../components/states";
import { useToast } from "../components/toast";
import { useAction } from "../components/useAction";
import { Button, Facts, PageHeader, Panel, TextField } from "../components/ui";
import { formatPercent } from "../lib/format";
import { ROLE_LABELS } from "../lib/labels";
import { setTheme, type Theme, useTheme } from "../lib/theme";

const THEMES: [Theme, string][] = [
  ["system", "Same as this device"],
  ["light", "Light"],
  ["dark", "Dark"],
];

export default function SettingsPage() {
  const theme = useTheme();
  const { can } = useSession();
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <ProfilePanel />
        <PasswordPanel />
        <Panel>
          <fieldset>
            <legend className="mb-3 text-lg font-semibold">Appearance</legend>
            {THEMES.map(([value, label]) => (
              <label key={value} className="flex min-h-9 items-center gap-2.5">
                <input
                  type="radio"
                  name="theme"
                  className="size-4 accent-accent"
                  checked={theme === value}
                  onChange={() => setTheme(value)}
                />
                {label}
              </label>
            ))}
          </fieldset>
        </Panel>
        <Panel title="Risk limits" note="The same for everyone.">
          <Loaded query={useRiskLimits()}>
            {(limits) => (
              <>
                {can("admin") ? (
                  <RiskLimitsForm limits={limits} />
                ) : (
                  <Facts
                    items={[
                      ["Medium starts at", formatPercent(limits.medium_from)],
                      ["High starts at", formatPercent(limits.high_from)],
                    ]}
                  />
                )}
                <p className="mt-4 border-t border-line pt-4">
                  {limits.contact_from === null
                    ? "No model is in use."
                    : `The model in use advises contact from ${formatPercent(limits.contact_from)}.`}
                </p>
              </>
            )}
          </Loaded>
        </Panel>
      </div>
    </>
  );
}

/** People enter percentages. The API works with shares between 0 and 1. */
function RiskLimitsForm({ limits }: { limits: RiskLimits }) {
  const save = useAction(
    (body: { medium_from: number; high_from: number }) =>
      api.put<RiskLimits>("/settings/risk-thresholds", body),
    () => "Saved. Score all customers again to use the new limits.",
  );
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const share = (name: string) => Number(data.get(name)) / 100;
    save.mutate({ medium_from: share("medium"), high_from: share("high") });
  };
  const percent = (share: number) => Math.round(share * 100);
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField
          label="Medium starts at (%)"
          name="medium"
          type="number"
          min={1}
          max={98}
          defaultValue={percent(limits.medium_from)}
          required
        />
        <TextField
          label="High starts at (%)"
          name="high"
          type="number"
          min={2}
          max={99}
          defaultValue={percent(limits.high_from)}
          required
        />
      </div>
      <Button type="submit" disabled={save.isPending}>
        Save limits
      </Button>
      <p className="text-sm text-muted">Existing scores keep their category until the next scoring.</p>
    </form>
  );
}

function ProfilePanel() {
  const { user } = useSession();
  const queryClient = useQueryClient();
  const toast = useToast();
  const save = useMutation({
    mutationFn: (full_name: string) => api.patch<User>("/users/me", { full_name }),
    onSuccess: (saved) => {
      queryClient.setQueryData(USER_KEY, saved);
      toast("Saved your name");
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    save.mutate(String(new FormData(event.currentTarget).get("full_name")));
  };
  return (
    <Panel title="Profile" note={`${user.email}, ${ROLE_LABELS[user.role]}`}>
      <form onSubmit={submit} className="space-y-4">
        <TextField
          label="Full name"
          name="full_name"
          defaultValue={user.full_name}
          maxLength={100}
          autoComplete="name"
          required
        />
        {save.error && <ErrorState error={save.error} />}
        <Button type="submit" disabled={save.isPending}>
          Save name
        </Button>
      </form>
    </Panel>
  );
}

function PasswordPanel() {
  const { user, signOut } = useSession();
  const toast = useToast();
  const change = useMutation({
    mutationFn: async (data: FormData) => {
      await api.post("/users/me/password", Object.fromEntries(data));
      await signOut(); // the server has ended every login, including this one
    },
    onSuccess: () => toast("Password changed. Sign in with the new one."),
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    change.mutate(new FormData(event.currentTarget));
  };
  return (
    <Panel title="Password" note="Changing it signs you out on every device.">
      <form onSubmit={submit} className="space-y-4">
        <input type="hidden" autoComplete="username" value={user.email} readOnly />
        <TextField
          label="Current password"
          name="current_password"
          type="password"
          autoComplete="current-password"
          required
        />
        <TextField
          label="New password"
          name="new_password"
          type="password"
          autoComplete="new-password"
          minLength={10}
          maxLength={128}
          hint="At least 10 characters"
          required
        />
        {change.error && <ErrorState error={change.error} />}
        <Button type="submit" disabled={change.isPending}>
          Change password
        </Button>
      </form>
    </Panel>
  );
}
