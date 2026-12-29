import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { api } from "../api/client";
import { useCustomer } from "../api/queries";
import type {
  Customer,
  CustomerInput,
  CustomerUpdate,
  ServiceOptions,
  SubscriptionInput,
} from "../api/types";
import { ErrorState, Loaded } from "../components/states";
import { useToast } from "../components/toast";
import {
  Button,
  ButtonLink,
  CheckField,
  PageHeader,
  Panel,
  SelectField,
  TextField,
} from "../components/ui";
import { CONTRACTS, PAYMENT_METHODS, planLabel, PLANS, SERVICE_LABELS } from "../lib/labels";

export function NewCustomerPage() {
  return <CustomerForm />;
}

export function EditCustomerPage() {
  const { id = "" } = useParams();
  return (
    <Loaded query={useCustomer(id)} height="h-96">
      {(customer) => <CustomerForm customer={customer} />}
    </Loaded>
  );
}

const PHONE_SERVICES = ["phone_service", "multiple_lines"];
const PERSONAL = [
  ["is_senior", "Senior citizen"],
  ["has_partner", "Has a partner"],
  ["has_dependents", "Has dependents"],
] as const;

function CustomerForm({ customer }: { customer?: Customer }) {
  const plan = customer?.subscription;
  const [internet, setInternet] = useState(plan?.internet_service ?? "");
  const [phone, setPhone] = useState(plan?.service_options.phone_service ?? true);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const toast = useToast();

  const save = useMutation({
    mutationFn: (form: FormData) =>
      customer
        ? api.patch<Customer>(`/customers/${customer.id}`, readUpdate(form, customer))
        : api.post<Customer>("/customers", readCustomer(form)),
    onSuccess: async (saved) => {
      await queryClient.invalidateQueries();
      await navigate(`/customers/${saved.id}`);
      toast(`Saved ${saved.external_id}`);
    },
  });
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    save.mutate(new FormData(event.currentTarget));
  };

  return (
    <>
      <PageHeader title={customer ? `Edit ${customer.external_id}` : "Add customer"} />
      <form onSubmit={submit} className="grid gap-5 xl:grid-cols-2">
        <Panel title="Customer">
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="Customer ID"
              name="external_id"
              defaultValue={customer?.external_id}
              disabled={customer !== undefined}
              pattern="[A-Za-z0-9][A-Za-z0-9_\-]{0,49}"
              title="Letters, digits, - and _"
              hint={customer ? "The ID cannot change" : "Letters, digits, - and _"}
              required
            />
            <SelectField label="Status" name="status" defaultValue={customer?.status ?? "active"}>
              <option value="active">Active</option>
              <option value="churned">Left</option>
            </SelectField>
            <SelectField label="Gender" name="gender" defaultValue={customer?.gender ?? ""}>
              <option value="">Not known</option>
              <option>Female</option>
              <option>Male</option>
            </SelectField>
            {PERSONAL.map(([name, label]) => (
              <SelectField
                key={name}
                label={label}
                name={name}
                defaultValue={String(customer?.[name] ?? "")}
              >
                <option value="">Not known</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </SelectField>
            ))}
          </div>
        </Panel>
        <Panel title="Plan" note={customer && "A changed plan is saved as a new one. The old plan is kept."}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Choice
              label="Contract"
              name="contract_type"
              options={CONTRACTS}
              value={plan?.contract_type}
            />
            <SelectField
              label="Internet"
              name="internet_service"
              value={internet}
              onChange={(event) => setInternet(event.target.value)}
              required
            >
              <option value="">Choose…</option>
              {PLANS.map((name) => (
                <option key={name} value={name}>
                  {planLabel(name)}
                </option>
              ))}
            </SelectField>
            <Choice
              label="Payment"
              name="payment_method"
              options={PAYMENT_METHODS}
              value={plan?.payment_method}
            />
            <TextField
              label="Months as a customer"
              name="tenure_months"
              type="number"
              min={0}
              max={600}
              defaultValue={plan?.tenure_months ?? undefined}
              required
            />
            <TextField
              label="Monthly charge ($)"
              name="monthly_charges"
              type="number"
              min={0}
              max={10000}
              step={0.01}
              defaultValue={plan?.monthly_charges}
              required
            />
            <TextField
              label="Paid in total ($)"
              name="total_charges"
              type="number"
              min={0}
              max={1000000}
              step={0.01}
              defaultValue={plan?.total_charges ?? undefined}
              hint="Optional"
            />
          </div>
        </Panel>
        <Panel title="Services" className="xl:col-span-2">
          <div className="grid gap-x-6 gap-y-1 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(SERVICE_LABELS).map(([name, label]) => {
              const available =
                name === "phone_service" ||
                (PHONE_SERVICES.includes(name) ? phone : internet !== "No");
              return (
                <CheckField
                  key={name}
                  label={label}
                  name={name}
                  defaultChecked={plan ? plan.service_options[name] === true : name === "phone_service"}
                  disabled={!available}
                  onChange={
                    name === "phone_service"
                      ? (event) => setPhone(event.target.checked)
                      : undefined
                  }
                />
              );
            })}
            <CheckField
              label="Paperless billing"
              name="paperless_billing"
              defaultChecked={plan?.paperless_billing ?? false}
            />
          </div>
          {internet === "No" && (
            <p className="mt-3 text-sm text-muted">
              Internet services are not available without internet.
            </p>
          )}
        </Panel>
        <div className="space-y-4 xl:col-span-2">
          {save.error && <ErrorState error={save.error} />}
          <div className="flex gap-2">
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save customer"}
            </Button>
            <ButtonLink
              variant="secondary"
              to={customer ? `/customers/${customer.id}` : "/customers"}
            >
              Cancel
            </ButtonLink>
          </div>
        </div>
      </form>
    </>
  );
}

function Choice({
  label,
  name,
  options,
  value,
}: {
  label: string;
  name: string;
  options: readonly string[];
  value?: string | null;
}) {
  return (
    <SelectField label={label} name={name} defaultValue={value ?? ""} required>
      <option value="">Choose…</option>
      {options.map((option) => (
        <option key={option}>{option}</option>
      ))}
    </SelectField>
  );
}

/* Reading the form. The browser checks required fields and the API checks everything again. */

const text = (form: FormData, name: string) => String(form.get(name) ?? "");
const yesNoUnknown = (form: FormData, name: string) =>
  ({ true: true, false: false })[text(form, name)] ?? null;

function readPersonal(form: FormData) {
  return {
    status: text(form, "status") as CustomerInput["status"],
    gender: (text(form, "gender") || null) as CustomerInput["gender"],
    is_senior: yesNoUnknown(form, "is_senior"),
    has_partner: yesNoUnknown(form, "has_partner"),
    has_dependents: yesNoUnknown(form, "has_dependents"),
  };
}

function readPlan(form: FormData): SubscriptionInput {
  // A disabled or unticked box is missing from the form, which means "no".
  const services = Object.keys(SERVICE_LABELS).map((name) => [name, form.has(name)]);
  return {
    contract_type: text(form, "contract_type") as SubscriptionInput["contract_type"],
    internet_service: text(form, "internet_service") as SubscriptionInput["internet_service"],
    payment_method: text(form, "payment_method") as SubscriptionInput["payment_method"],
    paperless_billing: form.has("paperless_billing"),
    tenure_months: Number(text(form, "tenure_months")),
    monthly_charges: text(form, "monthly_charges"),
    total_charges: text(form, "total_charges") || null,
    service_options: Object.fromEntries(services) as unknown as ServiceOptions,
  };
}

const readCustomer = (form: FormData): CustomerInput => ({
  external_id: text(form, "external_id"),
  ...readPersonal(form),
  subscription: readPlan(form),
});

/** Sends the plan only when it changed. Otherwise every edit would create a new plan. */
function readUpdate(form: FormData, customer: Customer): CustomerUpdate {
  const plan = readPlan(form);
  return isSamePlan(plan, customer.subscription)
    ? readPersonal(form)
    : { ...readPersonal(form), subscription: plan };
}

function isSamePlan(plan: SubscriptionInput, current: Customer["subscription"]): boolean {
  const cents = (value: string | number | null | undefined) =>
    value === null || value === undefined ? null : Math.round(Number(value) * 100);
  return (
    plan.contract_type === current.contract_type &&
    plan.internet_service === current.internet_service &&
    plan.payment_method === current.payment_method &&
    plan.paperless_billing === current.paperless_billing &&
    plan.tenure_months === current.tenure_months &&
    cents(plan.monthly_charges) === cents(current.monthly_charges) &&
    cents(plan.total_charges) === cents(current.total_charges) &&
    Object.entries(plan.service_options).every(
      ([name, value]) => value === (current.service_options[name] ?? false),
    )
  );
}
