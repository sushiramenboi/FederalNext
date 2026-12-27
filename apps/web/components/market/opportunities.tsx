import Form from "next/form";
import Link from "next/link";
import { awardsSource, noticesSource } from "../data-credits";
import { getOpportunities, type ExpiringAward, type Notice, type OpportunityView } from "../../lib/api";
import { count, dayLabel, displayName, precise } from "./format";
import { Icon } from "./icon";

const views = {
  open: ["Open", "Opportunities", "Solicitations and combined notices with time left to respond."],
  upcoming: ["Upcoming", "Opportunities", "Sources Sought and presolicitations show what agencies are planning."],
  recompete: ["Recompete", "Radar", "These awards are nearing their reported end dates. Agencies may extend them or change their plans."],
};
const pacific = { timeZone: "America/Los_Angeles" };
const noticeUrl = (id: string) => "https://sam.gov/opp/" + encodeURIComponent(id) + "/view";
const updated = (stamp: string) => new Date(stamp).toLocaleDateString("en-US", { ...pacific, dateStyle: "medium" });

function Timing({ row }: { row: Notice | ExpiringAward }) {
  const stamp = "deadline" in row ? row.deadline : row.end_date;
  if (!stamp) return <span className="gt-when">No deadline listed</span>;
  const due = "deadline" in row;
  const day = due ? updated(stamp) : dayLabel(stamp);
  const time = due ? new Date(stamp).toLocaleTimeString("en-US", { ...pacific, timeStyle: "short" }) + " PT" : "";
  return <span className="gt-when">
    <time dateTime={stamp}>{day}</time>
    {time && <small>{time}</small>}
    <span data-soon={row.days !== null && row.days <= (due ? 7 : 30)}>
      {row.days === 0 ? "Today" : row.days === 1 ? "Tomorrow" : row.days + " days left"}
    </span>
  </span>;
}

function Result({ row }: { row: Notice | ExpiringAward }) {
  const award = "end_date" in row;
  const agency = award ? row.agency : row.agency_name;
  const url = award ? "https://www.usaspending.gov/award/" + encodeURIComponent(row.id) : noticeUrl(row.id);
  return <li className="gt-lead">
    <div className="gt-lead-main">
      <div className="gt-lead-meta">
        <span>{award ? row.number : row.kind}</span>
        {!award && row.number && <span>{row.number}</span>}
        {row.naics && <span>NAICS {row.naics}</span>}
        {!award && row.state && <span>{row.state}</span>}
      </div>
      <h3><a href={url} rel="noreferrer" target="_blank">
        {award ? displayName(row.vendor) : row.title}<Icon name="external" />
      </a></h3>
      {award && row.title && <p>{row.title}</p>}
      {!award && <p>Posted {dayLabel(row.posted)}</p>}
      {award && row.related && <div className="gt-related">
        <a href={noticeUrl(row.related.id)} target="_blank" rel="noreferrer">Possible follow-on · {row.related.title} ↗</a>
        <small>Same agency and NAICS · Shared terms include {row.related.terms.slice(0, 4).join(", ")}</small>
      </div>}
    </div>
    <div className="gt-lead-org">
      <span title={row.agency || undefined}>{agency || "Agency unspecified"}</span>
      {award ? <small>{row.amount === null ? "Obligations unavailable" : precise(row.amount)}</small>
        : <small>{row.set_aside || row.set_aside_code || "No set-aside listed"}</small>}
    </div>
    <Timing row={row} />
  </li>;
}

type Props = { view: OpportunityView; params: URLSearchParams };

function Filters({ view, params }: Props) {
  const radar = view === "recompete";
  const search = radar ? "Search awardee, agency, ID or NAICS" : "Search title, agency, notice number or NAICS";
  return <Form action="/market" key={params.toString()} className="gt-lead-filters" role="search" aria-label="Filter results">
    <input type="hidden" name="view" value={view} />
    <label className="gt-field"><Icon name="search" />
      <input type="search" name="q" aria-label={search} placeholder={search} maxLength={150} defaultValue={params.get("q") ?? ""} />
    </label>
    <select name="days" aria-label={radar ? "Contract end date" : "Response deadline"} defaultValue={params.get("days") ?? ""}>
      <option value="">{radar ? "Ends within 180 days" : "All deadlines"}</option>
      {(radar ? [30, 60, 90] : [7, 14, 30]).map(days =>
        <option value={days} key={days}>{radar ? "Ends" : "Due"} within {days} days</option>)}
    </select>
    <label className="gt-lead-check">
      <input type="checkbox" name="flagged" value="true" defaultChecked={params.has("flagged")} />
      {radar ? "With SAM.gov matches" : "Set-asides only"}
    </label>
    <button type="submit">Apply</button>
    <Link href={"/market?view=" + view} prefetch={false}>Reset</Link>
  </Form>;
}

export async function Opportunities({ view, params }: Props) {
  const data = await getOpportunities(params);
  const [title, accent, intro] = views[view];
  const radar = view === "recompete";
  const waiting = data && !data.sam_updated && !radar;
  const filtered = params.has("q") || params.has("days") || params.has("flagged");
  const pageLink = (page: number) => {
    const next = new URLSearchParams(params);
    next.set("page", String(page));
    return "/market?" + next;
  };
  return <div className="gt-body gt-opps">
    <div className="gt-hero">
      <h1>{title} <span>{accent}</span></h1>
      <div className="gt-meta">
        <span>Federal Cyber/IT</span><i className="gt-mid" />
        {data?.awards_updated && <span>USAspending · {updated(data.awards_updated)}</span>}
        {data?.sam_updated && <span>SAM.gov · {updated(data.sam_updated)}{data.partial && " · Partial import"}</span>}
        {data && !data.sam_updated && <span>SAM.gov import pending</span>}
      </div>
    </div>
    {!data || waiting ? <section className="gt-panel gt-lead-empty" role="status">
      <Icon name={waiting ? (view === "open" ? "award" : "calendar") : "radar"} />
      <h2>{waiting ? "Waiting for the first SAM.gov import" : "This view is temporarily unavailable"}</h2>
      <p>{waiting ? intro + " Once imported, notices will appear here." : "Try loading this view again."}</p>
      {waiting ? <div>
        <Link href="/market?view=recompete">Explore expiring contracts →</Link>
        <a href={noticesSource} target="_blank" rel="noreferrer">Visit SAM.gov ↗</a>
      </div> : <a href={"/market?" + params}>Try again</a>}
    </section> : <>
      <section className="gt-panel gt-leads" aria-label={title + " " + accent}>
        <div className="gt-lead-intro">
          <div><h2>{count(data.count)} {radar ? "expiring award" : "notice"}{data.count !== 1 && "s"}</h2>
            <p>{intro}</p>
          </div>
          <div className="gt-pulse">
            <span><strong>{count(data.soon)}</strong>{radar ? "end within 30 days" : "due within 7 days"}</span>
            <span><strong>{count(data.agencies)}</strong>{data.agencies === 1 ? "agency" : "agencies"}</span>
          </div>
        </div>
        <Filters view={view} params={params} />
        {data.rows.length ? <>
          <div className="gt-lead-columns" aria-hidden="true">
            <span>{radar ? "Awardee & contract" : "Opportunity"}</span>
            <span>{radar ? "Agency & obligations" : "Agency & set-aside"}</span>
            <span>{radar ? "End date" : "Response due"}</span>
          </div>
          <ul>{data.rows.map(row => <Result key={row.id} row={row} />)}</ul>
          <nav className="gt-lead-pages" aria-label="Result pages">
            <span>{count((data.page - 1) * data.page_size + 1)}–{count((data.page - 1) * data.page_size + data.rows.length)} of {count(data.count)}</span>
            {data.page > 1 && <Link prefetch={false} href={pageLink(data.page - 1)}>← Previous</Link>}
            {data.page * data.page_size < data.count && <Link prefetch={false} href={pageLink(data.page + 1)}>Next →</Link>}
          </nav>
        </> : <div className="gt-lead-empty" role="status">
          <h2>{filtered ? "No results match these filters" : "No current results"}</h2>
          {radar && params.has("flagged") && !data.sam_updated && <p>Matching starts with the first SAM.gov import.</p>}
          {filtered && <Link href={"/market?view=" + view}>Clear filters</Link>}
        </div>}
      </section>
      <footer className="gt-footer">
        <span>{radar ? "Possible follow-ons share an agency, NAICS code and at least half the notice title’s keywords, with a minimum of three."
          : "Confirm deadlines and amendments on SAM.gov before responding. Times shown in Pacific time."}</span>
        <span>{radar && <><a href={awardsSource} target="_blank" rel="noreferrer">USAspending.gov ↗</a> · </>}
          <a href={noticesSource} target="_blank" rel="noreferrer">SAM.gov ↗</a>
        </span>
      </footer>
    </>}
  </div>;
}
