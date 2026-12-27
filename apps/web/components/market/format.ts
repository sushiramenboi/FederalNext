const dollars = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const whole = new Intl.NumberFormat("en-US");
const month = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", year: "numeric" });
const day = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric", year: "numeric" });

export const precise = (amount: number) => dollars.format(amount);
export const count = (n: number) => whole.format(n);
export const monthLabel = (value: string) => month.format(new Date(value));
export const dayLabel = (value: string) => day.format(new Date(value));

export function compact(amount: number) {
  const n = Math.abs(amount);
  const value = n >= 1e9 ? (n / 1e9).toFixed(2) + "B"
    : n >= 1e6 ? (n / 1e6).toFixed(2) + "M"
      : n >= 1000 ? (n / 1000).toFixed(1) + "K" : n.toFixed(0);
  return (amount < 0 ? "-$" : "$") + value;
}

export function displayName(name: string | null) {
  if (!name) return "Unspecified";
  if (name === "SCIENCE APPLICATIONS INTERNATIONAL CORPORATION") return "SAIC";
  if (name === "GENERAL DYNAMICS INFORMATION TECHNOLOGY, INC.") return "General Dynamics IT";
  if (name === "Department of Health and Human Services") return "Health and Human Services";
  if (name !== name.toUpperCase()) return name;
  const acronyms = ["cgi", "caci", "saic", "ibm", "it", "llc", "gsa", "jv"];
  return name.replace(/,? (?:INC\.?|LLC|CORPORATION|LLP)$/, "").toLowerCase().split(" ")
    .map(word => acronyms.includes(word) ? word.toUpperCase() : word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
