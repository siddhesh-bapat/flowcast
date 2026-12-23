import axios, { AxiosError } from "axios";
import type { DashboardResponse, UploadResponse } from "./types";

/**
 * In development, Vite proxies /api -> http://localhost:8000.
 * In production, VITE_API_BASE_URL points at the Render backend.
 */
const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "",
  timeout: 60_000,
});

export class ApiError extends Error {
  readonly status: number | null;

  constructor(message: string, status: number | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function toApiError(error: unknown): ApiError {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<{ detail?: string }>;
    const detail = axiosError.response?.data?.detail;
    const status = axiosError.response?.status ?? null;
    return new ApiError(detail ?? axiosError.message, status);
  }
  return new ApiError(error instanceof Error ? error.message : "Unknown error", null);
}

export async function uploadTransactions(
  file: File,
  accountName: string,
): Promise<UploadResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("account_name", accountName);
  try {
    const response = await client.post<UploadResponse>("/api/upload", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  } catch (error) {
    throw toApiError(error);
  }
}

export async function fetchDashboard(accountId: number): Promise<DashboardResponse> {
  try {
    const response = await client.get<DashboardResponse>(`/api/dashboard/${accountId}`);
    return response.data;
  } catch (error) {
    throw toApiError(error);
  }
}
