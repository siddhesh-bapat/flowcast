import { useRef, useState } from "react";
import type { ChangeEvent } from "react";
import type { IngestionReport } from "../api/types";

interface UploadPanelProps {
  onUpload: (file: File, accountName: string) => Promise<void>;
  uploading: boolean;
  error: string | null;
  lastReport: IngestionReport | null;
}

export default function UploadPanel({
  onUpload,
  uploading,
  error,
  lastReport,
}: UploadPanelProps): JSX.Element {
  const [accountName, setAccountName] = useState<string>("Primary Account");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>): void => {
    const file = event.target.files?.[0] ?? null;
    setSelectedFile(file);
  };

  const handleSubmit = (): void => {
    if (selectedFile && !uploading) {
      void onUpload(selectedFile, accountName.trim() || "Primary Account");
    }
  };

  return (
    <section className="mx-auto mt-16 w-full max-w-xl rounded-lg border border-line bg-panel p-8 shadow-sm">
      <p className="font-data text-xs uppercase tracking-[0.2em] text-cash">FlowCast</p>
      <h1 className="mt-2 font-display text-3xl font-bold leading-tight">
        Forecast your cash position 90 days out
      </h1>
      <p className="mt-3 text-sm leading-relaxed text-muted">
        Upload a transaction CSV with <span className="font-data">Date, Description, Amount,
        Currency</span> columns. FlowCast normalizes every row to USD, projects your balance
        forward, and scores your runway risk.
      </p>

      <label className="mt-6 block text-sm font-medium" htmlFor="account-name">
        Account name
        <input
          id="account-name"
          type="text"
          value={accountName}
          onChange={(e) => setAccountName(e.target.value)}
          className="mt-1 w-full rounded-md border border-line bg-paper px-3 py-2 font-data text-sm"
          maxLength={120}
        />
      </label>

      <div className="mt-4">
        <input
          ref={inputRef}
          type="file"
          accept=".csv,text/csv"
          onChange={handleFileChange}
          className="hidden"
          id="csv-input"
        />
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="w-full rounded-md border border-dashed border-cash/60 bg-cash/5 px-4 py-6 text-sm font-medium text-cash hover:bg-cash/10"
        >
          {selectedFile ? selectedFile.name : "Choose a CSV file"}
        </button>
      </div>

      <button
        type="button"
        onClick={handleSubmit}
        disabled={!selectedFile || uploading}
        className="mt-4 w-full rounded-md bg-ink px-4 py-3 font-display text-sm font-semibold text-paper disabled:cursor-not-allowed disabled:opacity-40"
      >
        {uploading ? "Processing pipeline…" : "Run forecast"}
      </button>

      {error !== null && (
        <p role="alert" className="mt-4 rounded-md border border-danger/40 bg-danger/5 px-3 py-2 text-sm text-danger">
          {error}
        </p>
      )}

      {lastReport !== null && (
        <dl className="mt-4 grid grid-cols-3 gap-2 rounded-md bg-paper p-3 font-data text-xs">
          <div>
            <dt className="text-muted">Inserted</dt>
            <dd className="text-base font-semibold">{lastReport.rows_inserted}</dd>
          </div>
          <div>
            <dt className="text-muted">Dropped</dt>
            <dd className="text-base font-semibold">{lastReport.rows_dropped}</dd>
          </div>
          <div>
            <dt className="text-muted">Currencies</dt>
            <dd className="text-base font-semibold">{lastReport.currencies_seen.join(" ")}</dd>
          </div>
        </dl>
      )}
    </section>
  );
}
