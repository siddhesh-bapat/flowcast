import type { InsightRecord, InsightSeverity, RunwayRisk } from "../api/types";

interface RiskSidebarProps {
  runway: RunwayRisk;
  insights: InsightRecord[];
}

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2,
});

const LEVEL_COLOR: Record<RunwayRisk["level"], string> = {
  low: "#0E7C66",
  elevated: "#D97E00",
  high: "#D97E00",
  critical: "#C8401F",
};

const SEVERITY_CLASSES: Record<InsightSeverity, string> = {
  info: "border-line bg-paper",
  warning: "border-risk/40 bg-risk/5",
  critical: "border-danger/40 bg-danger/5",
};

function ScoreMeter({ runway }: { runway: RunwayRisk }): JSX.Element {
  const color = LEVEL_COLOR[runway.level];
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="font-data text-xs uppercase tracking-[0.18em] text-muted">
          Runway risk score
        </span>
        <span
          className="rounded-full px-2 py-0.5 font-data text-xs font-semibold uppercase"
          style={{ color, backgroundColor: `${color}1A` }}
        >
          {runway.level}
        </span>
      </div>
      <p className="mt-1 font-display text-5xl font-bold" style={{ color }}>
        {runway.score}
        <span className="ml-1 text-base font-medium text-muted">/ 100</span>
      </p>
      <div
        className="mt-3 h-2 w-full overflow-hidden rounded-full bg-line"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={runway.score}
        aria-label="Runway risk score"
      >
        <div
          className="h-full rounded-full transition-[width]"
          style={{ width: `${runway.score}%`, backgroundColor: color }}
        />
      </div>
    </div>
  );
}

export default function RiskSidebar({ runway, insights }: RiskSidebarProps): JSX.Element {
  const subscriptions = insights.filter((i) => i.insight_type === "subscription");
  const anomalies = insights.filter((i) => i.insight_type === "anomaly");

  return (
    <aside className="flex flex-col gap-6">
      <div className="rounded-lg border border-line bg-panel p-5 shadow-sm">
        <ScoreMeter runway={runway} />
        <dl className="mt-5 grid grid-cols-2 gap-3 border-t border-line pt-4 font-data text-sm">
          <div>
            <dt className="text-xs text-muted">Daily burn</dt>
            <dd className="mt-0.5 font-semibold">
              {runway.daily_burn_rate_usd > 0
                ? usd.format(runway.daily_burn_rate_usd)
                : "Net positive"}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted">Reserves</dt>
            <dd className="mt-0.5 font-semibold">{usd.format(runway.baseline_reserves_usd)}</dd>
          </div>
          <div className="col-span-2">
            <dt className="text-xs text-muted">Estimated runway</dt>
            <dd className="mt-0.5 font-semibold">
              {runway.runway_days === null
                ? "Unbounded — cashflow positive"
                : `${Math.round(runway.runway_days)} days`}
            </dd>
          </div>
        </dl>
      </div>

      {anomalies.length > 0 && (
        <div>
          <h3 className="font-data text-xs uppercase tracking-[0.18em] text-muted">
            Anomalies · {anomalies.length}
          </h3>
          <ul className="mt-2 flex flex-col gap-2">
            {anomalies.map((insight) => (
              <li
                key={insight.id}
                className={`rounded-md border px-3 py-2.5 ${SEVERITY_CLASSES[insight.severity]}`}
              >
                <p className="text-sm font-semibold leading-snug">{insight.title}</p>
                <p className="mt-1 text-xs leading-relaxed text-muted">{insight.detail}</p>
              </li>
            ))}
          </ul>
        </div>
      )}

      {subscriptions.length > 0 && (
        <div>
          <h3 className="font-data text-xs uppercase tracking-[0.18em] text-muted">
            Recurring charges · {subscriptions.length}
          </h3>
          <ul className="mt-2 flex flex-col gap-2">
            {subscriptions.map((insight) => (
              <li
                key={insight.id}
                className="flex items-baseline justify-between gap-3 rounded-md border border-line bg-panel px-3 py-2.5"
              >
                <div>
                  <p className="text-sm font-medium leading-snug">
                    {insight.title.replace("Recurring charge: ", "")}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">{insight.detail}</p>
                </div>
                {insight.numeric_value !== null && (
                  <span className="shrink-0 font-data text-sm font-semibold">
                    {usd.format(insight.numeric_value)}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {anomalies.length === 0 && subscriptions.length === 0 && (
        <p className="rounded-md border border-line bg-panel px-3 py-4 text-center text-sm text-muted">
          No anomalies or recurring charges detected yet. Upload more history to surface patterns.
        </p>
      )}
    </aside>
  );
}
