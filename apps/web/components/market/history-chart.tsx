"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { Annual, Monthly } from "../../lib/api";
import { compact, count, monthLabel, precise } from "./format";
import { Icon } from "./icon";

const gold = "#edc16f";
const pct = (fraction: number) => (100 * fraction).toFixed(4) + "%";

export function HistoryChart({ years, months, end }: { years: Annual[]; months: Monthly[]; end: string }) {
  const [monthly, setMonthly] = useState(false);
  const [bars, setBars] = useState(false);
  const [active, setActive] = useState<number | null>(null);
  const locked = useRef(false);
  const graph = useRef<HTMLDivElement>(null);
  const plot = useRef<SVGSVGElement>(null);

  function reset() {
    setActive(null);
    locked.current = false;
  }

  useEffect(() => {
    function outside(event: PointerEvent) {
      if (!graph.current?.contains(event.target as Node)) reset();
    }
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, []);

  const rows = monthly ? months : years;
  const last = rows.length - 1;
  const peak = rows.reduce<number>((best, row, i) => row.amount > rows[best].amount ? i : best, 0);
  const day = new Date(end);
  const through = day.toLocaleDateString("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
  const partial = monthly ? new Date(day.getTime() + 86400000).getUTCDate() !== 1 : !end.endsWith("-12-31");
  const ticks = monthly ? 5 : 6;
  const billion = 1e9;
  const step = billion * Math.max(1, Math.ceil(rows[peak].amount / (ticks * billion)));
  const maximum = step * ticks;
  const minimum = step * Math.floor(Math.min(0, ...rows.map(r => r.amount)) / step);
  const x = (i: number) => bars ? (i + 0.5) / rows.length : i / last;
  const y = (amount: number) => (maximum - amount) / (maximum - minimum);
  const baseline = y(0);
  const points = rows.map((row, i) => [x(i) * 1000, y(row.amount) * 1000]);
  const selected = active ?? peak;
  const current = rows[selected];
  const cx = pct(x(selected));
  const cy = pct(y(current.amount));
  const label = ("year" in current ? current.year : monthLabel(current.period + "-01")) +
    (selected === last && partial ? " through " + through : "");
  const details = count(current.awards) + (current.awards === 1 ? " award" : " awards");
  const nearest = (clientX: number) => {
    const bounds = plot.current!.getBoundingClientRect();
    const fraction = (clientX - bounds.left) / bounds.width;
    return Math.max(0, Math.min(last, bars ? Math.floor(fraction * rows.length) : Math.round(fraction * last)));
  };
  const atRight = x(selected) > 0.54;
  const columnWidth = (monthly ? 0.77 : 0.64) / rows.length;

  return <section className="gt-panel gt-main" aria-labelledby="gt-history-title">
    <div className="gt-head">
      <div className="gt-chart-title">
        <h2 id="gt-history-title">Cumulative obligations by original award date</h2>
        <p className="gt-sub">Latest award date · {through}, {end.slice(0, 4)}</p>
      </div>
      <div className="gt-control">
        <div className="gt-segment" role="group" aria-label="Time interval">
          <button type="button" data-freq="year" aria-pressed={!monthly} onClick={() => { reset(); setMonthly(false); }}>Yearly</button>
          <button type="button" data-freq="months" aria-pressed={monthly} onClick={() => { reset(); setMonthly(true); }}>Monthly</button>
        </div>
        <div className="gt-segment" role="group" aria-label="Chart style">
          <button type="button" data-style="line" aria-label="Line chart" aria-pressed={!bars} onClick={() => { reset(); setBars(false); }}><Icon name="line" /></button>
          <button type="button" data-style="bars" aria-label="Column chart" aria-pressed={bars} onClick={() => { reset(); setBars(true); }}><Icon name="bars" /></button>
        </div>
      </div>
    </div>
    <div className="gt-graph" ref={graph}>
      <svg className={"gt-history" + (monthly ? " gt-months" : "")} data-testid="spending-trend-chart" aria-hidden="true" width="100%" height="100%">
        <defs>
          <linearGradient id="gt-fill" x1="0" y1="0" x2="0" y2="1">
            <stop stopColor={gold} stopOpacity=".32" /><stop offset="1" stopColor={gold} stopOpacity=".012" />
          </linearGradient>
          <pattern width="6" height="6" patternUnits="userSpaceOnUse" id="gt-hatch" patternTransform="rotate(40)">
            <rect width="6" height="6" fill="#53452e" /><rect width="2" height="6" fill={gold} />
          </pattern>
        </defs>
        {Array.from({ length: (maximum - minimum) / step + 1 }, (_, i) => {
          const value = minimum + i * step;
          const top = pct(y(value));
          return <g key={i} className={!monthly && value % (step * 2) !== 0 ? "gt-mid-grid" : undefined}>
            <line x2="100%" y1={top} y2={top} stroke={value ? "#313236" : "#454547"} strokeDasharray={value ? "3 4" : undefined} />
            <text x="-10" y={top} dy="4" fill="#adb0b7" textAnchor="end">{value ? "$" + value / billion + "B" : "$0"}</text>
          </g>;
        })}
        {monthly ? months.map((row, i) => i % 12 === 0 && <Fragment key={i}>
          <text x={pct(x(Math.min(i + 5.5, last)))} y="100%" dy="23" textAnchor="middle" fill="#b4b6bd">{row.period.slice(0, 4)}</text>
          {i > 0 && <line x1={pct(x(i - 0.5))} x2={pct(x(i - 0.5))} y2="100%" stroke="#303134" strokeDasharray="3 5" />}
        </Fragment>) : years.map((row, i) =>
          <text key={i} className={i % 3 !== 0 && i !== last ? "gt-skip" : undefined} x={pct(x(i))}
            y="100%" dy="23" textAnchor="middle" fill="#b4b6bd">{row.year}</text>)}
        <svg ref={plot} width="100%" height="100%" viewBox="0 0 1000 1000" preserveAspectRatio="none" overflow="visible">
          {!bars && <>
            <path fill="url(#gt-fill)" d={"M" + points.join(" L") + " V" + baseline * 1000 + " H0 Z"} />
            <g stroke={gold} fill="none" strokeWidth={monthly ? 2 : 2.65} strokeLinecap="round" strokeLinejoin="round">
              <path vectorEffect="non-scaling-stroke" d={"M" + points.slice(0, last).join(" L")} />
              <path vectorEffect="non-scaling-stroke" d={"M" + points.slice(-2).join(" L")} strokeDasharray={partial ? (monthly ? "2 3" : "6 5") : undefined} />
            </g>
          </>}
        </svg>
        {rows.map((row, i) => bars
          ? <rect key={i} x={pct(x(i) - columnWidth / 2)} y={pct(Math.min(baseline, y(row.amount)))}
            width={pct(columnWidth)} height={pct(Math.abs(baseline - y(row.amount)))} rx={monthly ? 1 : 3}
            fill={i === last && partial ? "url(#gt-hatch)" : gold} opacity={i === selected ? 1 : 0.8} />
          : (!monthly || i === last) && <circle key={i} cx={pct(x(i))} cy={pct(y(row.amount))} r={i === last ? 4 : 3.3} fill="#111215" stroke={gold} strokeWidth="1.8" />)}
        {!bars && <g>
          <line x1={cx} x2={cx} y1={active === null ? cy : 0} y2="100%" stroke={gold} opacity=".5" strokeDasharray="3 4" />
          <circle cx={cx} cy={cy} r="10" fill={gold} opacity=".16" />
          <circle cx={cx} cy={cy} r="4.65" fill={gold} stroke="#171614" strokeWidth="1.75" />
        </g>}
      </svg>
      <div className="gt-overlay">
        {active === null ? <span className="gt-peak" style={{left: "clamp(16px, " + cx + ", 100% - 30px)", top: cy}}>{compact(current.amount)}</span> :
          <div className={"gt-tip " + (y(current.amount) > 0.5 ? "gt-above" : "gt-below")} style={{
            [atRight ? "right" : "left"]: "clamp(0px, " + pct(atRight ? 1 - x(selected) : x(selected)) + " + 14px, 100% - 155px)",
            top: "clamp(0px, " + cy + " - 38px, 100% - 76px)",
          }}>
            <div>{label}</div><strong>{precise(current.amount)}</strong><div>{details}</div>
          </div>}
      </div>
      <input type="range" step="1" min="0" max={last} value={selected} id="gt-index" aria-label="Inspect period and cumulative obligations"
        aria-valuetext={label + ", " + precise(current.amount) + ", " + details}
        onPointerMove={e => { if (!locked.current && e.pointerType !== "touch") setActive(nearest(e.clientX)); }}
        onPointerLeave={e => { if (!locked.current && !e.currentTarget.matches(":focus-visible")) setActive(null); }}
        onPointerDown={e => {
          e.preventDefault();
          const chosen = nearest(e.clientX);
          if (e.pointerType !== "touch") e.currentTarget.focus({ preventScroll: true });
          locked.current = !(locked.current && active === chosen);
          setActive(locked.current ? chosen : null);
        }}
        onChange={e => { locked.current = true; setActive(e.currentTarget.valueAsNumber); }}
        onFocus={() => setActive(selected)} onBlur={reset} onKeyDown={e => { if (e.key === "Escape") reset(); }} />
    </div>
    <p className="gt-sub">
      Each award’s total includes later changes. Historical coverage is incomplete, and periods with no tracked awards appear as $0.
      These totals do not show spending during each period.
    </p>
  </section>;
}
