const paths = {
  radar: "M21 12a9 9 0 1 1-9-9 M17 12a5 5 0 1 1-5-5 M12 12l8-8 M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0",
  external: "M7 17 17 7M7 7h10v10",
  agency: "m2 8 10-5 10 5v2H2zM5 13v5m4.7-5v5m4.6-5v5m4.7-5v5M2 21h20",
  company: "M3 21h18M5 21V4c0-.6.4-1 1-1h8c.6 0 1 .4 1 1v17M15 9h4c.6 0 1 .4 1 1v11M8.5 7h.2m2.7 0h.2m-3.1 4h.2m2.7 0h.2m-3.1 4h.2m2.7 0h.2M10 21v-2",
  award: "M5 3h9l5 5v12c0 .6-.4 1-1 1H5c-.6 0-1-.4-1-1V4c0-.6.4-1 1-1ZM14 3v6h5M8 12h7m-7 4h6",
  money: "M15.5 8.5c-1-1.7-6.7-1.7-6.7 1.1 0 3.5 6.5 1.3 6.5 4.5 0 2.8-5.4 3-7.1.7M12 5.5V7m0 10v1.5",
  search: "m16 16 5 5",
  close: "m6 6 12 12M6 18 18 6",
  calendar: "M7 3v4m10-4v4M3 10h18",
  chevron: "m6 9 6 6 6-6",
  bars: "M3 4v16h18M8 16v-5m5 5V5m5 11V9",
  line: "M3 4v16h18M6 15l5-6 4 3 6-8",
};

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg className="gt-ico" viewBox="0 0 24 24" aria-hidden="true">
    {name === "money" && <circle cx="12" cy="12" r="9.5" />}
    {name === "search" && <circle cx="10.5" cy="10.5" r="7" />}
    {name === "calendar" && <rect x="3" y="5" width="18" height="16" rx="2" />}
    <path d={paths[name]} strokeWidth={name === "bars" ? 2.1 : undefined} />
  </svg>;
}
