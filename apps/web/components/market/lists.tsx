"use client";

import { useState } from "react";
import type { Award, Rank } from "../../lib/api";
import { compact, count, dayLabel, displayName, precise } from "./format";
import { Icon } from "./icon";

function More({ id, size, limit, expanded, toggle }: {
  id: string; size: number; limit: number; expanded: boolean; toggle: () => void;
}) {
  if (size <= limit) return null;
  return <button type="button" className="gt-more" aria-expanded={expanded} aria-controls={id} onClick={toggle}>
    <span>{expanded ? "Show " + limit : "View " + size}</span><Icon name="chevron" />
  </button>;
}

function RankedRow({ item, id, position, maximum, total, vendor }: {
  item: Rank; id: string; position: number; maximum: number; total: number; vendor: boolean;
}) {
  const [open, setOpen] = useState(false);
  const { name, code, amount, awards } = item;
  const width = maximum > 0 ? Math.max(0, 100 * amount / maximum) : 0;
  return <li>
    <button type="button" className="gt-row" aria-expanded={open} aria-controls={id}
      aria-label={name + ", " + precise(amount) + ", " + count(awards) + " awards"} onClick={() => setOpen(!open)}>
      <span className="gt-rankid">{String(position).padStart(2, "0")}</span>
      <span className="gt-rankname">{displayName(name)}</span>
      <strong>{compact(amount)}</strong>
      <span className="gt-track"><span style={{width: width + "%"}} /></span>
    </button>
    <div className="gt-extra" id={id} hidden={!open}>
      <div>{name}{code && (vendor ? " · UEI " : " · Code ") + code}</div>
      <div>{count(awards)} {awards === 1 ? "award" : "awards"} · {precise(amount)}
        {total > 0 && " · " + (amount * 100 / total).toFixed(2) + "% of total"}</div>
    </div>
  </li>;
}

export function Rankings({ group, items, total }: { group: "agency" | "company"; items: Rank[]; total: number }) {
  const [expanded, setExpanded] = useState(false);
  const rows = expanded ? items : items.slice(0, 5);
  const share = rows.reduce((sum, row) => sum + row.amount, 0);
  const vendor = group === "company";
  const id = vendor ? "gt-companies" : "gt-agencies";
  return <section className="gt-panel gt-ranking" data-rank={group}>
    <div className="gt-head">
      <h2><Icon name={group} />{vendor ? "Top awardees" : "Top awarding agencies"}</h2>
      <More id={id} size={items.length} limit={5} expanded={expanded} toggle={() => setExpanded(!expanded)} />
    </div>
    {total > 0 && rows.length > 0 && <p className="gt-insight">Top {rows.length} account for <b>{(100 * share / total).toFixed(1)}%</b> of total obligations</p>}
    <ol id={id} className="gt-group">{rows.map((item, i) =>
      <RankedRow key={i} id={id + "-" + i} item={item} maximum={rows[0].amount} total={total} position={i + 1} vendor={vendor} />
    )}</ol>
  </section>;
}

export function RecentAwards({ items }: { items: Award[] }) {
  const [expanded, setExpanded] = useState(false);
  const rows = expanded ? items : items.slice(0, 3);
  return <section className="gt-panel gt-table">
    <div className="gt-head">
      <h2>Recent awards</h2>
      <More id="gt-recent" size={items.length} limit={3} expanded={expanded} toggle={() => setExpanded(!expanded)} />
    </div>
    <table aria-label="Most recent awards">
      <thead><tr><th>Award ID</th><th>Awardee</th><th>Agency</th><th>Award date</th><th>Obligations</th></tr></thead>
      <tbody id="gt-recent">{rows.map(row => <tr key={row.id}>
        <td>{row.source_url && /^https:\/\/(?:(?:www|api)\.)?usaspending\.gov\//i.test(row.source_url)
          ? <a href={row.source_url} rel="noreferrer" target="_blank">{row.award_id}</a> : row.award_id}</td>
        <td title={row.vendor ?? undefined}>{displayName(row.vendor)}</td>
        <td>{row.agency ?? "Unspecified"}</td>
        <td>{row.base_obligation_date ? dayLabel(row.base_obligation_date) : "—"}</td>
        <td>{row.obligation_amount == null ? "—" : precise(row.obligation_amount)}</td>
      </tr>)}</tbody>
    </table>
  </section>;
}
