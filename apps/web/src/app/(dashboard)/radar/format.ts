// Romanian formatting (00 §11: the interface is in Romanian): 0,62 · 1.200 · 20 martie.
const MONTHS = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
  "octombrie", "noiembrie", "decembrie"];

// shorter city names, as on the map in the case study ("Cluj · 0,62 · «Ecou»")
const CITY_SHORT: Record<string, string> = { "Cluj-Napoca": "Cluj" };

export const cityName = (city: string) => CITY_SHORT[city] ?? city;

export function decimal(value: number, digits = 2): string {
  return value.toFixed(digits).replace(".", ",");
}

export function integer(value: number): string {
  return Math.round(value).toLocaleString("ro-RO").replace(/\s/g, ".");
}

export function percent(share: number, digits = 0): string {
  return `${(share * 100).toFixed(digits).replace(".", ",")}%`;
}

export function dayMonth(iso: string): string {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
}

export function dateTimeLocal(iso: string): string {
  // "2027-03-02T19:00:00+02:00" → "marți, 2 martie, 19:00" in the tour's time zone
  return new Intl.DateTimeFormat("ro-RO", {
    weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit",
    timeZone: "Europe/Bucharest",
  }).format(new Date(iso));
}
