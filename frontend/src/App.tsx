import { useCallback, useState } from "react";
import { ApiError, fetchDashboard, uploadTransactions } from "./api/client";
import type { DashboardResponse, IngestionReport } from "./api/types";
import ForecastChart from "./components/ForecastChart";
import RiskSidebar from "./components/RiskSidebar";
import UploadPanel from "./components/UploadPanel";

type ViewState =
  | { phase: "upload" }
  | { phase: "loading" }
  | { phase: "dashboard"; data: DashboardResponse };

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});

export default function App(): JSX.Element {
  const [view, setView] = useState<ViewState>({ phase: "upload" });
  const [uploading, setUploading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [lastReport, setLastReport] = useState<IngestionReport | null>(null);

  const handleUpload = useCallback(async (file: File, accountName: string): Promise<void> => {
    setUploading(true);
    setError(null);
    try {
      const uploaded = await uploadTransactions(file, accountName);
      setLastReport(uploaded.report);
      setView({ phase: "loading" });
      const dashboard = await fetchDashboard(uploaded.account_id);
      setView({ phase: "dashboard", data: dashboard });
    } catch (caught) {
      const message =
        caught instanceof ApiError ? caught.message : "Something went wrong. Try again.";
      setError(message);
      setView({ phase: "upload" });
    } finally {
      setUploading(false);
    }
  }, []);

  const handleReset = useCallback((): void => {
    setError(null);
    setView({ phase: "upload" });
  }, []);

  if (view.phase === "upload") {
    return (
      <main className="px-4 pb-16">
        <UploadPanel
          onUpload={handleUpload}
          uploading={uploading}
          error={error}
          lastReport={lastReport}
        />
      </main>
    );
  }

  if (view.phase === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p className="font-data text-sm text-muted">Building forecast…</p>
      </main>
    );
  }

  const { data } = view;
  const currentBalance = data.runway.baseline_reserves_usd;
  const endOfForecast = data.forecast[data.forecast.length - 1];

  return (
    <main className="mx-auto max-w-6xl px-4 pb-16 pt-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-data text-xs uppercase tracking-[0.2em] text-cash">FlowCast</p>
          <h1 className="mt-1 font-display text-2xl font-bold">{data.account.name}</h1>
          <p className="mt-1 font-data text-xs text-muted">
            {data.transactions.length} transactions · normalized to {data.account.base_currency} ·
            model: {data.model_used}
          </p>
        </div>
        <button
          type="button"
          onClick={handleReset}
          className="rounded-md border border-line bg-panel px-4 py-2 text-sm font-medium hover:bg-paper"
        >
          Upload another CSV
        </button>
      </header>

      <section className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[1fr_320px]">
        <div className="rounded-lg border border-line bg-panel p-5 shadow-sm">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-display text-lg font-semibold">
              Cash position · next 90 days
            </h2>
            <p className="font-data text-xs text-muted">
              now {usd.format(currentBalance)}
              {endOfForecast !== undefined && (
                <> → projected {usd.format(endOfForecast.predicted_balance)}</>
              )}
            </p>
          </div>
          <div className="mt-4">
            <ForecastChart history={data.daily_balances} forecast={data.forecast} />
          </div>
          <p className="mt-2 font-data text-[11px] text-muted">
            Solid line: historical balance. Dashed line: forecast with 80% confidence band.
          </p>
        </div>

        <RiskSidebar runway={data.runway} insights={data.insights} />
      </section>
    </main>
  );
}
