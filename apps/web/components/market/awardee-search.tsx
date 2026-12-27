"use client";

import { useEffect, useRef, useState } from "react";
import type { Awardee, SearchResults } from "../../lib/api";
import { compact, count, precise } from "./format";
import { Icon } from "./icon";

function awardCount(row: Awardee) {
  return count(row.awards) + (row.awards === 1 ? " award" : " awards");
}

export function AwardeeSearch() {
  const field = useRef<HTMLInputElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResults | null>(null);
  const [profile, setProfile] = useState<Awardee | null>(null);
  const [failed, setFailed] = useState(false);
  const term = query.trim();

  function dismiss() {
    field.current?.focus({ preventScroll: true });
    setOpen(false);
  }

  useEffect(() => {
    function outside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    function shortcut(event: KeyboardEvent) {
      if (event.key === "/" && !event.ctrlKey && !event.altKey && !event.metaKey &&
          !(event.target instanceof HTMLInputElement) && !(event.target instanceof HTMLTextAreaElement)) {
        event.preventDefault();
        field.current?.focus();
        setOpen(true);
      }
    }
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", shortcut);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", shortcut);
    };
  }, []);

  useEffect(() => {
    if (!open || profile) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await fetch("/market/awardees?" + new URLSearchParams({ q: term }), {
          cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw new Error("Search unavailable");
        const data: SearchResults = await response.json();
        if (!controller.signal.aborted) {
          setFailed(false);
          setResult(data);
        }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      }
    }, term.length === 1 ? 85 : 0);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, term, profile]);

  function showProfile(row: Awardee) {
    close.current?.focus({ preventScroll: true });
    setProfile(row);
  }

  const status = profile ? "Awardee summary" : failed ? "Search unavailable" : !result ? "Searching…"
    : !result.count ? "No matching awardees" : !term ? "Top awardees by obligations"
      : count(result.count) + (result.count === 1 ? " match" : " matches") +
        (result.count > result.rows.length ? " · top 5 by relevance" : "");

  return <div className="gt-find" role="search" ref={root}
    onBlur={e => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}
    onKeyDown={e => {
      if (e.key === "Escape" && open) {
        e.preventDefault();
        dismiss();
      } else if (e.key === "Enter" && e.target === field.current) {
        e.preventDefault();
        if (!open) setOpen(true);
        else if (result?.rows[0] && !failed) showProfile(result.rows[0]);
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        setOpen(true);
        const targets = Array.from(e.currentTarget.querySelectorAll<HTMLElement>("input,.gt-match"));
        const index = targets.indexOf(e.target as HTMLElement);
        const offset = e.key === "ArrowDown" ? 1 : -1;
        targets[(index + offset + targets.length) % targets.length]?.focus();
      }
    }}>
    <label className="gt-field">
      <Icon name="search" />
      <input type="search" ref={field} id="gt-search" autoComplete="off" maxLength={200} spellCheck={false}
        placeholder="Search awardees" aria-label="Search awardees by name or UEI" aria-controls="gt-suggest"
        value={query} onFocus={() => { setProfile(null); setOpen(true); }}
        onClick={() => { setProfile(null); setOpen(true); }}
        onChange={e => {
          const next = e.currentTarget.value;
          if (next.trim() !== term) { setResult(null); setFailed(false); }
          setQuery(next);
          setProfile(null);
          setOpen(true);
        }} />
      <kbd aria-hidden="true">/</kbd>
    </label>
    <div className="gt-suggest" id="gt-suggest" hidden={!open}>
      <div className="gt-found">
        <span aria-live="polite">{status}</span>
        <button ref={close} type="button" className="gt-x" aria-label="Close results" onClick={dismiss}><Icon name="close" /></button>
      </div>
      <div className="gt-matches">
        {profile ? <div className="gt-profile">
          <h3>{profile.name}</h3>
          {profile.uei && <div>UEI {profile.uei}</div>}
          <strong>{precise(profile.amount)}</strong>
          <span>{awardCount(profile)} · {profile.agencies} {profile.agencies === 1 ? "awarding agency" : "awarding agencies"}</span>
        </div> : !failed && result?.rows.map((row, i) =>
          <button type="button" className="gt-match" key={row.uei ?? i} onClick={() => showProfile(row)}>
            <span>{row.name}</span><strong>{compact(row.amount)}</strong>
            <small>{row.uei && "UEI " + row.uei + " · "}{awardCount(row)}</small>
          </button>)}
      </div>
    </div>
  </div>;
}
