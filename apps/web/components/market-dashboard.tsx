import Link from "next/link";
import type { Annual, Dashboard, OpportunityView } from "../lib/api";
import { AwardeeSearch } from "./market/awardee-search";
import { GrowingBusinesses } from "./market/growing-businesses";
import { HistoryChart } from "./market/history-chart";
import { compact, count, monthLabel, precise } from "./market/format";
import { Icon } from "./market/icon";
import { Rankings, RecentAwards } from "./market/lists";
import { awardsSource, DataCredits } from "./data-credits";

const metrics = [
  ["amount", "Total obligations", "Obligations", "money"],
  ["awards", "Awards tracked", "Awards", "award"],
  ["vendors", "Unique awardees", "Awardees", "company"],
  ["agencies", "Awarding agencies", "Agencies", "agency"],
] as const;

function Sparkline({ years, field, label, partial }: {
  years: Annual[]; field: typeof metrics[number][0]; label: string; partial: boolean;
}) {
  const values = years.map(point => point[field]);
  const low = Math.min(0, ...values);
  const span = Math.max(1, Math.max(...values) - low);
  const points = values.map((value, i) => [3 + i * 94 / (values.length - 1), 29 - 26 * (value - low) / span]);
  const last = points[points.length - 1];
  return <svg className="gt-spark" viewBox="0 0 100 32" preserveAspectRatio="none" role="img"
    aria-label={label + " by original award year, " + years[0].year + " to " + years[years.length - 1].year}>
    <defs><linearGradient id={"fill-" + field} x1="0" x2="0" y1="0" y2="1">
      <stop stopColor="currentColor" stopOpacity=".25" /><stop offset="1" stopColor="currentColor" stopOpacity=".01" />
    </linearGradient></defs>
    <path d={"M" + points.join(" L") + " V32 H3 Z"} fill={"url(#fill-" + field + ")"} />
    <g fill="none" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.45">
      <path vectorEffect="non-scaling-stroke" d={"M" + points.slice(0, -1).join(" L")} />
      <path vectorEffect="non-scaling-stroke" d={"M" + points.slice(-2).join(" L")} strokeDasharray={partial ? "2 1.7" : undefined} />
    </g>
    <circle cx={last[0]} cy={last[1]} r="2.3" fill="currentColor" />
  </svg>;
}

function RefreshDate({ updated, fresh }: { updated: string | null; fresh: boolean }) {
  if (!updated) return <span>Refresh time unavailable</span>;
  const date = new Date(updated);
  const pacific = { timeZone: "America/Los_Angeles" };
  return <span>
    <time dateTime={date.toLocaleDateString("sv-SE", pacific)} title={date.toLocaleString("en-US", pacific) + " Pacific"}>
      Imported {date.toLocaleDateString("en-US", { ...pacific, dateStyle: "medium" })}
    </time>
    {fresh && <svg className="gt-shield" viewBox="0 0 24 24" role="img" aria-label="Govtracts freshness check passed">
      <title>Govtracts confirmed a successful USAspending import within the last 24 hours</title>
      <path d="M12 2 20 5v6c0 5.2-3.8 8.9-8 11-4.2-2.1-8-5.8-8-11V5z M8.2 11.6l2.6 2.6 5.2-5.3" />
    </svg>}
  </span>;
}

function DashboardContent({ data, fresh }: { data: Dashboard; fresh: boolean }) {
  const { totals, years, months } = data;
  const { start_date: start, end_date: end } = totals;
  return <div className="gt-body">
    <div className="gt-hero">
      <h1>Federal <span>Cyber/IT</span> contracts</h1>
      <div className="gt-meta">
        {start && end && <><span><Icon name="calendar" />Award dates {monthLabel(start)} – {monthLabel(end)}</span><i className="gt-mid" /></>}
        <RefreshDate updated={data.updated} fresh={fresh} />
      </div>
    </div>
    <div className="gt-metrics" role="group" aria-label="Full dataset totals">
      {metrics.map(([field, label, short, icon]) => <section key={field} className="gt-panel gt-stat">
        <h2><Icon name={icon} /><span className="gt-long">{label}</span><span className="gt-short">{short}</span></h2>
        <div className="gt-num">
          <strong title={field === "amount" ? "Total obligations " + precise(totals.amount) : undefined}>
            {field === "amount" ? compact(totals.amount) : count(totals[field])}
          </strong>
          {years.length > 1 && <Sparkline years={years} field={field} label={label} partial={!end?.endsWith("-12-31")} />}
        </div>
      </section>)}
    </div>
    {end && years.length > 1 && months.length > 1 && <HistoryChart years={years} months={months} end={end} />}
    <GrowingBusinesses key={data.updated} updated={data.updated} />
    <div className="gt-ranks">
      <Rankings group="agency" items={data.agencies} total={totals.amount} />
      <Rankings group="company" items={data.vendors} total={totals.amount} />
    </div>
    <RecentAwards items={data.recent} />
    <footer className="gt-footer">
      <span>Award data from <a href={awardsSource} target="_blank" rel="noreferrer">USAspending.gov</a></span>
      <span>Cyber/IT awards selected by NAICS, PSC and keyword. This filter does not capture all cybersecurity spending.</span>
    </footer>
  </div>;
}

const tabs = [
  ["overview", "Market overview", "Overview", "bars"],
  ["open", "Open Opportunities", "Open", "award"],
  ["upcoming", "Upcoming Opportunities", "Upcoming", "calendar"],
  ["recompete", "Recompete Radar", "Radar", "radar"],
] as const;

export function MarketShell({ view, children }: { view: OpportunityView | "overview"; children: React.ReactNode }) {
  return <main id="market-shell"><div id="govtracts-market">
    <header className="gt-top">
      <Link className="gt-brand" href="/" aria-label="Govtracts home">
        <svg viewBox="0 0 32 32" width="27" height="27" fill="currentColor" aria-hidden="true">
          <path d="M1 9 16 2l15 7v2H1zM4 13h4v12H4zm7 0h4v12h-4zm6 0h4v12h-4zm7 0h4v12h-4zM1 27h30v3H1z" />
        </svg>
        Govtracts
      </Link>
      <span className="gt-section">Market dashboard</span>
      <AwardeeSearch />
      <DataCredits className="gt-credit" />
    </header>
    <nav className="gt-tabs" aria-label="Market views">
      {tabs.map(([id, name, short, icon]) => <Link key={id} prefetch={false}
        href={id === "overview" ? "/market" : "/market?view=" + id}
        aria-label={name} aria-current={id === view ? "page" : undefined}>
        <Icon name={icon} /><span className="gt-long">{name}</span><span className="gt-short">{short}</span>
      </Link>)}
    </nav>
    {children}
  </div></main>;
}

export function MarketDashboard({ data, fresh }: { data: Dashboard | null; fresh: boolean }) {
  return <MarketShell view="overview">
    {data && data.totals.awards > 0 ? <DashboardContent data={data} fresh={fresh} /> :
      <section className="gt-blank" role="status">
        <h1>Federal Cyber/IT contracts</h1>
        <p>{data ? "No awards are available yet." : "Market data is temporarily unavailable."}</p>
        <Link href="/market" prefetch={false}>Try again</Link>
      </section>}
  </MarketShell>;
}
