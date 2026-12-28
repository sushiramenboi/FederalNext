import { MarketDashboard, MarketShell } from "../../components/market-dashboard";
import { Opportunities } from "../../components/market/opportunities";
import { getDashboard, getFreshImport } from "../../lib/api";
import "./dashboard.css";
import "./opportunities.css";

export const dynamic = "force-dynamic";

type Params = Record<string, string | string[] | undefined>;

export default async function MarketPage({ searchParams }: { searchParams: Promise<Params> }) {
  const { view, q, days, flagged, page } = await searchParams;
  if (view === "open" || view === "upcoming" || view === "recompete") {
    const params = new URLSearchParams({ view });
    if (typeof q === "string" && q.trim()) params.set("q", q.trim().slice(0, 150));
    const windows = view === "recompete" ? ["30", "60", "90"] : ["7", "14", "30"];
    if (typeof days === "string" && windows.includes(days)) params.set("days", days);
    if (flagged === "true") params.set("flagged", flagged);
    if (typeof page === "string" && /^[1-9]\d{0,4}$/.test(page)) params.set("page", page);
    return <MarketShell view={view}><Opportunities view={view} params={params} /></MarketShell>;
  }
  const [data, freshImport] = await Promise.all([getDashboard(), getFreshImport()]);
  const fresh = Boolean(data?.updated && freshImport && Date.parse(data.updated) === Date.parse(freshImport));
  return <MarketDashboard data={data} fresh={fresh} />;
}
