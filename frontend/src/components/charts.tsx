import type { ReactNode } from "react";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatDateTime, formatPercent, formatPrecisePercent } from "../lib/format";
import { Button, Panel, Table } from "./ui";

const TICK = { fill: "var(--muted)", fontSize: 13 };
const TOOLTIP = {
  contentStyle: {
    background: "var(--surface)",
    border: "1px solid var(--field)",
    borderRadius: 6,
    color: "var(--ink)",
  },
  itemStyle: { color: "var(--ink)" },
  cursor: { fill: "var(--line)", opacity: 0.4 },
};

/** A chart with a switch to the same numbers as a table. */
export function ChartPanel({
  title,
  note,
  table,
  controls,
  children,
}: {
  title: string;
  note?: ReactNode;
  table: { columns: string[]; rows: string[][] };
  controls?: ReactNode;
  children: ReactNode;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <Panel
      title={title}
      note={note}
      action={
        <div className="flex flex-wrap gap-2">
          {controls}
          <Button variant="secondary" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
            {asTable ? "Show chart" : "Show table"}
          </Button>
        </div>
      }
    >
      {asTable ? (
        <Table label={title}>
          <thead>
            <tr>
              {table.columns.map((name) => (
                <th key={name} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {table.rows.map((row) => (
              <tr key={row[0]}>
                {row.map((cell, index) => (
                  <td key={table.columns[index]}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      ) : (
        children
      )}
    </Panel>
  );
}

export function BarList({
  data,
  name,
  format,
  labelWidth = 136,
}: {
  data: { label: string; value: number }[];
  name: string;
  format: (value: number) => string;
  labelWidth?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={data.length * 40 + 8}>
      <BarChart data={data} layout="vertical" margin={{ top: 0, right: 72, bottom: 0, left: 0 }}>
        <XAxis type="number" hide domain={[0, "dataMax"]} />
        <YAxis
          type="category"
          dataKey="label"
          width={labelWidth}
          axisLine={{ stroke: "var(--field)" }}
          tickLine={false}
          tick={TICK}
        />
        <Tooltip {...TOOLTIP} formatter={(value) => [format(Number(value)), name]} />
        <Bar
          dataKey="value"
          fill="var(--low)"
          barSize={18}
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
        >
          <LabelList
            dataKey="value"
            position="right"
            formatter={(value) => format(Number(value))}
            style={{ fill: "var(--ink)", fontSize: 13, fontWeight: 600 }}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RiskHistoryChart({
  points,
  contactFrom,
}: {
  points: { time: string; probability: number }[];
  contactFrom: number | null;
}) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={points} margin={{ top: 16, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis
          dataKey="time"
          tick={TICK}
          tickLine={false}
          axisLine={{ stroke: "var(--field)" }}
          tickFormatter={formatDateTime}
          interval="preserveStartEnd"
          minTickGap={48}
          padding={{ left: 24, right: 24 }}
        />
        <YAxis
          domain={[0, 1]}
          ticks={[0, 0.25, 0.5, 0.75, 1]}
          tickFormatter={formatPercent}
          tick={TICK}
          axisLine={false}
          tickLine={false}
          width={48}
        />
        <Tooltip
          {...TOOLTIP}
          cursor={{ stroke: "var(--field)" }}
          labelFormatter={(time) => formatDateTime(String(time))}
          formatter={(value) => [formatPrecisePercent(Number(value)), "Churn probability"]}
        />
        {contactFrom !== null && (
          <ReferenceLine
            y={contactFrom}
            stroke="var(--muted)"
            strokeWidth={1.5}
            strokeDasharray="6 4"
            label={{
              value: `Contact from ${formatPercent(contactFrom)}`,
              position: "insideBottomRight",
              fill: "var(--muted)",
              fontSize: 13,
            }}
          />
        )}
        <Line
          dataKey="probability"
          stroke="var(--low)"
          strokeWidth={2}
          dot={{ r: 4, fill: "var(--low)", stroke: "var(--surface)", strokeWidth: 2 }}
          activeDot={{ r: 6 }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
