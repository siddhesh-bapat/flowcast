/** Strict structural mirrors of the FastAPI response payloads. */

export interface AccountSummary {
  id: number;
  name: string;
  base_currency: string;
}

export interface TransactionRecord {
  date: string;
  description: string;
  amount_original: number;
  currency_code: string;
  amount_usd: number;
}

export interface DailyBalancePoint {
  date: string;
  net_flow: number;
  balance: number;
}

export interface ForecastPoint {
  date: string;
  predicted_balance: number;
  lower_bound: number;
  upper_bound: number;
}

export type RiskLevel = "low" | "elevated" | "high" | "critical";

export interface RunwayRisk {
  score: number;
  level: RiskLevel;
  daily_burn_rate_usd: number;
  baseline_reserves_usd: number;
  runway_days: number | null;
}

export type InsightType = "risk_score" | "anomaly" | "subscription" | "burn_rate";
export type InsightSeverity = "info" | "warning" | "critical";

export interface InsightRecord {
  id: number;
  insight_type: InsightType;
  title: string;
  detail: string;
  severity: InsightSeverity;
  numeric_value: number | null;
}

export interface DashboardResponse {
  account: AccountSummary;
  transactions: TransactionRecord[];
  daily_balances: DailyBalancePoint[];
  forecast: ForecastPoint[];
  runway: RunwayRisk;
  insights: InsightRecord[];
  model_used: string;
}

export interface IngestionReport {
  rows_received: number;
  rows_inserted: number;
  rows_dropped: number;
  currencies_seen: string[];
  date_min: string;
  date_max: string;
}

export interface UploadResponse {
  account_id: number;
  account_name: string;
  report: IngestionReport;
  model_used: string;
}
