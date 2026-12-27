export type Award = {
  id: string;
  award_id: string;
  agency: string | null;
  vendor: string | null;
  obligation_amount: number | null;
  base_obligation_date: string | null;
  source_url: string | null;
};

export type Overview = {
  preset: { label: string; description: string; disclaimer: string };
  total_obligations: number;
  award_count: number;
  trend: { period: string; amount: number }[];
  top_agencies: { name: string; code: string; amount: number; award_count: number }[];
  top_vendors: { name: string; amount: number; award_count: number }[];
  recent_awards: Award[];
  source: { name: string; url: string; last_successful_refresh: string | null };
};

const baseUrl = process.env.INTERNAL_API_BASE_URL ?? process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export type Annual = { year: number; amount: number; awards: number; vendors: number; agencies: number };
export type Monthly = { period: string; amount: number; awards: number };
export type Rank = { name: string; code: string | null; amount: number; awards: number };
export type Awardee = { name: string; uei: string | null; amount: number; awards: number; agencies: number };
export type SearchResults = { count: number; rows: Awardee[] };
export type GrowingBusiness = {
  name: string;
  uei: string;
  awards: number;
  total: number;
  first_date: string;
  first_amount: number;
  first_award: string;
  first_id: string;
  latest_date: string;
  latest_amount: number;
  latest_award: string;
  latest_id: string;
};
export type GrowthIndex = { updated: string | null; rows: GrowingBusiness[] };
export type Dashboard = {
  totals: Omit<Annual, "year"> & { start_date: string | null; end_date: string | null };
  years: Annual[];
  months: Monthly[];
  agencies: Rank[];
  vendors: Rank[];
  recent: Award[];
  updated: string | null;
};

export async function getGrowthIndex(signal: AbortSignal) {
  return fetch(`${baseUrl}/v1/growing-businesses`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(4500)]), cache: "no-store",
  });
}

export async function getDashboard(): Promise<Dashboard | null> {
  try {
    const response = await fetch(`${baseUrl}/v1/market-dashboard`, {
      signal: AbortSignal.timeout(4500), cache: "no-store",
    });
    if (response.ok) return await response.json();
  } catch {
    // The page renders a retry link while the internal service is unavailable.
  }
  return null;
}

export async function findAwardees(term: string, signal: AbortSignal): Promise<SearchResults> {
  const query = new URLSearchParams({ q: term });
  const response = await fetch(`${baseUrl}/v1/awardees?${query}`, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(4000)]), cache: "no-store",
  });
  if (!response.ok) throw new Error("Awardee search unavailable");
  return response.json();
}

export async function getOverview(signal?: AbortSignal): Promise<Overview> {
  const response = await fetch(`${baseUrl}/v1/market-overview`, { signal, cache: "no-store" });
  if (!response.ok) throw new Error("The Govtracts API could not load market data.");
  return response.json() as Promise<Overview>;
}

// A failed freshness check should hide the checkmark, not the last good snapshot.
export async function getFreshImport(): Promise<string | null> {
  try {
    const response = await fetch(`${baseUrl}/health/datasets/usaspending`, {
      cache: "no-store", signal: AbortSignal.timeout(3000),
    });
    if (!response.ok) return null;
    const data = await response.json();
    return data.status === "fresh" ? data.last_successful_refresh : null;
  } catch {
    return null;
  }
}

export const money = (value: number | null) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(value ?? 0);

export type OpportunityView = "open" | "upcoming" | "recompete";
type Listing = {
  id: string;
  number: string | null;
  title: string | null;
  agency: string | null;
  naics: string | null;
  days: number | null;
};
export type Notice = Listing & {
  agency_name: string | null;
  kind: string;
  posted: string;
  deadline: string | null;
  state: string | null;
  set_aside: string | null;
  set_aside_code: string | null;
};
export type ExpiringAward = Listing & {
  end_date: string;
  amount: number | null;
  vendor: string | null;
  related?: { id: string; title: string; terms: string[] };
};
export type Pipeline = {
  count: number;
  page: number;
  page_size: number;
  agencies: number;
  soon: number;
  partial: boolean;
  sam_updated: string | null;
  awards_updated: string | null;
  rows: (Notice | ExpiringAward)[];
};

export async function getOpportunities(params: URLSearchParams): Promise<Pipeline | null> {
  try {
    const response = await fetch(baseUrl + "/v1/opportunities?" + params, {
      signal: AbortSignal.timeout(4500), cache: "no-store",
    });
    if (response.ok) return await response.json();
  } catch {
    // Keep the dashboard navigation available if this dataset is offline.
  }
  return null;
}
