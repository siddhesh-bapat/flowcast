import { useMemo } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DailyBalancePoint, ForecastPoint } from "../api/types";

interface ForecastChartProps {
  history: DailyBalancePoint[];
  forecast: ForecastPoint[];
}

interface ChartRow {
  date: string;
  historical: number | null;
  predicted: number | null;
  band: [number, number] | null;
}

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

function formatTick(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export default function ForecastChart({ history, forecast }: ForecastChartProps): JSX.Element {
  const { rows, todayIso } = useMemo(() => {
    const merged: ChartRow[] = history.map((point) => ({
      date: point.date,
      historical: point.balance,
      predicted: null,
      band: null,
    }));

    // Bridge point: forecast line starts exactly where history ends.
    const lastHistorical = history[history.length - 1];
    if (lastHistorical !== undefined && merged.length > 0) {
      merged[merged.length - 1] = {
        ...merged[merged.length - 1],
        predicted: lastHistorical.balance,
        band: [lastHistorical.balance, lastHistorical.balance],
      };
    }

    for (const point of forecast) {
      merged.push({
        date: point.date,
        historical: null,
        predicted: point.predicted_balance,
        band: [point.lower_bound, point.upper_bound],
      });
    }

    return { rows: merged, todayIso: lastHistorical?.date ?? null };
  }, [history, forecast]);

  return (
    <div className="h-[420px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 16, right: 24, bottom: 8, left: 8 }}>
          <CartesianGrid stroke="#D7DEE1" strokeDasharray="1 4" vertical={false} />
          <XAxis
            dataKey="date"
            tickFormatter={formatTick}
            tick={{ fontSize: 11, fontFamily: "Spline Sans Mono", fill: "#5B6B73" }}
            minTickGap={48}
            tickLine={false}
            axisLine={{ stroke: "#D7DEE1" }}
          />
          <YAxis
            tickFormatter={(value: number) => usd.format(value)}
            tick={{ fontSize: 11, fontFamily: "Spline Sans Mono", fill: "#5B6B73" }}
            width={84}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            formatter={(value: number | [number, number], name: string) => {
              if (Array.isArray(value)) {
                return [`${usd.format(value[0])} – ${usd.format(value[1])}`, "80% interval"];
              }
              return [usd.format(value), name === "historical" ? "Balance" : "Forecast"];
            }}
            labelFormatter={(label: string) => formatTick(label)}
            contentStyle={{
              fontFamily: "Spline Sans Mono",
              fontSize: 12,
              border: "1px solid #D7DEE1",
              borderRadius: 8,
            }}
          />
          <Area
            dataKey="band"
            stroke="none"
            fill="#5B5BD6"
            fillOpacity={0.1}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="historical"
            stroke="#0E7C66"
            strokeWidth={2.25}
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          <Line
            dataKey="predicted"
            stroke="#5B5BD6"
            strokeWidth={2}
            strokeDasharray="6 5"
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          {todayIso !== null && (
            <ReferenceLine
              x={todayIso}
              stroke="#14232B"
              strokeDasharray="2 3"
              label={{
                value: "today",
                position: "insideTopRight",
                fontSize: 11,
                fontFamily: "Spline Sans Mono",
                fill: "#14232B",
              }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
