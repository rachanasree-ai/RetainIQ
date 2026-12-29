/* What the assistant suggests for one customer, and the decision a person makes about it. */
import type { FormEvent } from "react";

import { api, describeError } from "../api/client";
import { useRecommendations } from "../api/queries";
import type { Customer, Recommendation } from "../api/types";
import { useSession } from "../auth/session";
import { formatDateTime } from "../lib/format";
import { RECOMMENDATION_LABELS } from "../lib/labels";
import { EmptyState, Loaded } from "./states";
import { useToast } from "./toast";
import { Button, Panel, TextArea, TextField } from "./ui";
import { useAction } from "./useAction";

export function RetentionPanel({ customer }: { customer: Customer }) {
  const newest = useRecommendations({ customer_id: customer.id, page_size: 1 });
  const suggest = useAction(
    () => api.post<Recommendation>(`/customers/${customer.id}/recommendations`),
    () => "The assistant made a new suggestion",
  );
  const found = newest.data?.items[0];
  return (
    <Panel
      className="mt-5"
      title="Retention assistant"
      note="A suggestion to check. Nothing is sent to the customer."
      action={
        <Button
          variant={found ? "secondary" : "primary"}
          disabled={suggest.isPending}
          onClick={() => suggest.mutate()}
        >
          {suggest.isPending ? "Working…" : found ? "Suggest again" : "Suggest actions"}
        </Button>
      }
    >
      <Loaded query={newest}>
        {() =>
          found ? (
            <RecommendationDetails key={found.id} item={found} />
          ) : (
            <EmptyState title="No suggestion yet">
              The assistant looks at the reasons for the score and suggests what to offer.
            </EmptyState>
          )
        }
      </Loaded>
    </Panel>
  );
}

export function RecommendationDetails({ item }: { item: Recommendation }) {
  const { can } = useSession();
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div>
        <p>{item.summary}</p>
        <h3 className="mt-4 font-semibold">Suggested actions</h3>
        <ul className="mt-2 space-y-3">
          {item.actions.map((action) => (
            <li key={action.code}>
              <p className="font-medium">{action.title}</p>
              <p className="text-muted">{action.reason}</p>
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-muted">
          Based on fixed rules. Created {formatDateTime(item.created_at)}.
        </p>
      </div>
      {item.status === "pending" && can("admin", "customer_success_manager") ? (
        <Review item={item} />
      ) : (
        <Message item={item} />
      )}
    </div>
  );
}

function Review({ item }: { item: Recommendation }) {
  const decide = useAction(
    (body: object) => api.post<Recommendation>(`/recommendations/${item.id}/decision`, body),
    (result) => `${RECOMMENDATION_LABELS[result.status]}: ${result.external_id}`,
  );
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name)).trim();
    const note = text("note") || null;
    if (button?.value === "reject") {
      decide.mutate({ decision: "reject", note });
    } else {
      decide.mutate({
        decision: "approve",
        note,
        subject: text("subject"),
        message: text("message").replaceAll("\r\n", "\n"),
      });
    }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <TextField
        label="Subject"
        name="subject"
        defaultValue={item.subject}
        minLength={5}
        maxLength={120}
        required
      />
      <TextArea
        label="Message"
        name="message"
        rows={9}
        defaultValue={item.message}
        minLength={20}
        maxLength={2000}
        required
      />
      <TextField label="Note for colleagues (optional)" name="note" maxLength={500} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" value="approve" disabled={decide.isPending}>
          Approve
        </Button>
        <Button
          type="submit"
          value="reject"
          variant="danger"
          formNoValidate
          disabled={decide.isPending}
        >
          Reject
        </Button>
      </div>
    </form>
  );
}

function Message({ item }: { item: Recommendation }) {
  const toast = useToast();
  const copy = () =>
    navigator.clipboard.writeText(`${item.subject}\n\n${item.message}`).then(
      () => toast("Copied the message"),
      (error: unknown) => toast(describeError(error)),
    );
  return (
    <div>
      <p className="font-semibold">
        {RECOMMENDATION_LABELS[item.status]}
        {item.reviewed_by && item.reviewed_at && (
          <span className="font-normal text-muted">
            {` by ${item.reviewed_by}, ${formatDateTime(item.reviewed_at)}`}
            {item.edited && ", with changes"}
          </span>
        )}
      </p>
      {item.review_note && <p className="mt-1">Note: {item.review_note}</p>}
      <div className="mt-3 rounded-md border border-line bg-page p-4">
        <p className="font-semibold">{item.subject}</p>
        <p className="mt-2 whitespace-pre-line">{item.message}</p>
      </div>
      {item.status === "approved" && (
        <Button variant="secondary" className="mt-3" onClick={() => void copy()}>
          Copy message
        </Button>
      )}
    </div>
  );
}
