"use client";

import { useEffect, useState } from "react";
import type { GrowingBusiness, GrowthIndex } from "../../lib/api";
import { count, dayLabel, displayName, precise } from "./format";
import { Icon } from "./icon";

const pageSize = 5;
const minimum = 50_000;
const ceiling = 300_000;
const position = (amount: number) => 100 * (amount - minimum) / (ceiling - minimum);

function BusinessRow({ row }: { row: GrowingBusiness }) {
  const increase = row.latest_amount - row.first_amount;
  const percent = 100 * increase / row.first_amount;
  return <details className="gt-business">
    <summary className="gt-comparison">
      <span className="gt-business-name">{displayName(row.name)}
        <small>{count(row.awards)} awards · {precise(row.total)} total</small>
      </span>
      <span className="gt-first">
        <span className="gt-mobile-label">First award</span>
        {precise(row.first_amount)}<small>{dayLabel(row.first_date)}</small>
      </span>
      <span className="gt-range" aria-hidden="true">
        <span style={{ left: position(row.first_amount) + "%", right: (100 - position(row.latest_amount)) + "%" }} />
      </span>
      <span className="gt-latest">
        <span className="gt-mobile-label">Latest award</span>
        {precise(row.latest_amount)}<small>{dayLabel(row.latest_date)}</small>
      </span>
      <span className="gt-increase">
        {percent < 0.1 ? "<0.1%" : "+" + percent.toFixed(1) + "%"}
        <small>+{precise(increase)}</small>
      </span>
      <Icon name="chevron" />
    </summary>
    <div className="gt-business-details">
      <span>{row.name} · UEI {row.uei}</span>
      <span>First award <a href={"https://www.usaspending.gov/award/" + encodeURIComponent(row.first_id)}
        target="_blank" rel="noreferrer">{row.first_award}</a></span>
      <span>Latest award <a href={"https://www.usaspending.gov/award/" + encodeURIComponent(row.latest_id)}
        target="_blank" rel="noreferrer">{row.latest_award}</a></span>
    </div>
  </details>;
}

export function GrowingBusinesses({ updated }: { updated: string | null }) {
  const [result, setResult] = useState<GrowthIndex | "failed" | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [limitTotal, setLimitTotal] = useState(false);
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/market/growing-businesses", { signal: controller.signal, cache: "no-store" });
        if (!response.ok) throw new Error("Index unavailable");
        const data: GrowthIndex = await response.json();
        if (!Array.isArray(data.rows)) throw new Error("Invalid index");
        if (!controller.signal.aborted) setResult(data);
      } catch {
        if (!controller.signal.aborted) setResult("failed");
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt]);

  const loading = result === null;
  const changed = result && result !== "failed" && result.updated !== updated;
  const items = result && result !== "failed" && !changed ? result.rows : [];
  const matches = limitTotal ? items.filter(row => row.total < ceiling) : items;
  const rows = matches.slice(offset, offset + pageSize);

  return <section id="growing-businesses" className="gt-panel gt-growth" aria-labelledby="gt-growth-title">
    <div className="gt-head">
      <div>
        <h2 id="gt-growth-title"><Icon name="line" />First vs. latest tracked awards</h2>
        <p className="gt-sub">The first award has at least $50,000 in obligations. The latest has more, but less than $300,000.</p>
      </div>
      <label className="gt-total-filter">
        <input type="checkbox" disabled={!items.length} checked={limitTotal} onChange={event => {
          setLimitTotal(event.target.checked);
          setOffset(0);
        }} />
        Total obligations under $300,000
      </label>
    </div>
    {(loading || rows.length > 0) && <div className="gt-comparison gt-growth-labels" aria-hidden="true">
      <span>Company</span><span>First award</span>
      <span className="gt-scale"><span>$50K</span><span>$300K</span></span>
      <span>Latest award</span><span>Increase</span>
    </div>}
    {loading && <div aria-hidden="true" className="gt-growth-loading">
      {Array.from({ length: pageSize }, (_, i) => <div key={i} className="gt-business" />)}
    </div>}
    {rows.map(row => <BusinessRow key={row.uei} row={row} />)}
    <div className="gt-growth-footer">
      <span aria-live="polite">{loading ? "Loading companies…"
        : result === "failed" ? "The comparison is temporarily unavailable."
        : changed ? "New award data is available."
        : !matches.length ? "No companies match these limits."
        : matches.length === 1 ? "1 company"
        : count(offset + 1) + "–" + count(offset + rows.length) + " of " + count(matches.length) + " companies"}</span>
      {result === "failed" && <button type="button" onClick={() => {
        setResult(null);
        setAttempt(attempt + 1);
      }}>Try again</button>}
      {changed && <button type="button" onClick={() => window.location.reload()}>Refresh dashboard</button>}
      {matches.length > pageSize && <div>
        <button type="button" disabled={offset === 0} onClick={() => setOffset(offset - pageSize)}>
          <Icon name="chevron" />Previous
        </button>
        <button type="button" disabled={offset + pageSize >= matches.length} onClick={() => setOffset(offset + pageSize)}>
          Next<Icon name="chevron" />
        </button>
      </div>}
    </div>
  </section>;
}
