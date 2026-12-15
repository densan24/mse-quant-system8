export async function api<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}
export type Quote = { trade_date: string; ticker: string; open: number | null; high: number | null; low: number | null; close: number | null; volume: number | null; turnover_mwk: number | null };
export type Summary = { rows: number; sessions: number; counters: number; earliest: string | null; latest: string | null; indices: { rows: number; latest_date: string | null }; latest_index: { date: string; masi: number; dsi: number | null; fsi: number | null } | null; retrieval: Record<string, { url: string; fetched_at: string; status: string; rows: number; message: string }>; model: { minimum_sessions: number; ready: boolean }; paper_trading: { days_recorded: number; calendar_days: number; complete: boolean } };
