import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, describeError } from "../api/client";
import type { Model } from "../api/types";
import { EmptyState, Loaded } from "../components/states";
import { useToast } from "../components/toast";
import { Button, PageHeader, Panel, Table } from "../components/ui";
import { formatDateTime, formatPercent } from "../lib/format";

const METRICS: [string, string, string][] = [
  ["pr_auc", "PR-AUC", "How well leavers are ranked above others. The main measure."],
  ["roc_auc", "ROC-AUC", "Chance that a leaver scores higher than someone who stayed."],
  ["recall", "Recall", "Share of all leavers that the model finds."],
  ["precision", "Precision", "Share of the contacted customers who really leave."],
  ["f1", "F1", "Recall and precision combined."],
  ["accuracy", "Accuracy", "Share of all answers that are right. Misleading on its own."],
  ["brier", "Brier score", "Error of the probabilities. Lower is better."],
];

export default function ModelsPage() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const activate = useMutation({
    mutationFn: (id: number) => api.post<Model>(`/models/${id}/activate`),
    onSuccess: async (model) => {
      await queryClient.invalidateQueries();
      toast(`${model.version} is now in use. Score customers again to use it.`);
    },
    onError: (error) => toast(describeError(error)),
  });
  const models = useQuery({ queryKey: ["models"], queryFn: () => api.get<Model[]>("/models") });

  return (
    <>
      <PageHeader
        title="Models"
        description="Every trained model that RetainIQ knows, with its measured results."
      />
      <Loaded query={models} height="h-96">
        {(list) =>
          list.length === 0 ? (
            <Panel>
              <EmptyState title="No model yet">
                Train one on the command line, then run the seed command.
              </EmptyState>
            </Panel>
          ) : (
            <div className="space-y-5">
              {list.map((model) => (
                <Panel
                  key={model.id}
                  title={model.algorithm}
                  note={`${model.version}, trained ${formatDateTime(model.trained_at)}. Contact is advised from ${formatPercent(model.decision_threshold)}.`}
                  action={
                    model.is_active ? (
                      <p className="rounded-md bg-accent-soft px-3 py-2 font-semibold">In use</p>
                    ) : (
                      <Button
                        variant="secondary"
                        disabled={activate.isPending}
                        onClick={() => activate.mutate(model.id)}
                      >
                        Use this model
                      </Button>
                    )
                  }
                >
                  <Results model={model} />
                </Panel>
              ))}
            </div>
          )
        }
      </Loaded>
    </>
  );
}

function Results({ model }: { model: Model }) {
  const show = (dataset: string, name: string) => model.metrics[dataset]?.[name]?.toFixed(3) ?? "-";
  return (
    <Table label={`Results of ${model.version}`}>
      <thead>
        <tr>
          <th scope="col">Measure</th>
          <th scope="col" className="text-right">
            Unseen customers
          </th>
          <th scope="col" className="text-right">
            Cross-validation
          </th>
          <th scope="col">What it means</th>
        </tr>
      </thead>
      <tbody>
        {METRICS.map(([name, label, meaning]) => (
          <tr key={name}>
            <th scope="row" className="border-t border-line whitespace-nowrap">
              {label}
            </th>
            <td className="text-right">{show("test", name)}</td>
            <td className="text-right">{show("cross_validation", name)}</td>
            <td className="min-w-64 text-muted">{meaning}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
