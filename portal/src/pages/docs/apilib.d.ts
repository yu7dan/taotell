declare module "*/api/_lib.js" {
  export const METRICS: Record<string, { label: string; unit: string; horizons: number[] }>;
  export function forecast(req: { headers: Record<string, string> }, query: { source: string; netuid: number; metric: string; horizon?: string; level?: string | number }): Promise<Record<string, unknown>>;
}
