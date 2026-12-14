export type Parcel = {
  id: string;
  code: string;
  lat: number;
  lon: number;
  address: string | null;
  match?: string;
  grade: string | null;
  total: number;
  whole: number;
  observed: string | null;
  shape?: GeoJSON.Geometry;
};
export type Page = { items: Parcel[]; next: number | null };
export type City = { name: string; code: string };
export type Stats = {
  bounds: number[];
  parcels: number;
  energy: number;
  whole: number;
  rated: number;
  links: number;
};
export type Source = { name: string; license: string; url: string };
export type Info = { revision: string; version: string; date: string; sources: Source[] };
export const colors: Record<string, string> = {
  A: "#137557",
  B: "#49a573",
  C: "#90b85b",
  D: "#dcb947",
  E: "#ea9940",
  F: "#dc7040",
  G: "#c44942",
};
export const centers: Record<string, [number, number]> = {
  "28079": [40.424, -3.702],
  "28005": [40.482, -3.366],
  "28007": [40.346, -3.828],
  "28065": [40.306, -3.731],
  "28074": [40.327, -3.765],
  "28092": [40.323, -3.865],
};
export const fmt = (n: number) =>
  n.toLocaleString("es-ES", { useGrouping: "always" });
export const title = (v: string) =>
  v
    .toLowerCase()
    .replace(/(^|\s)(\p{L})/gu, (s) => s.toUpperCase())
    .replace(/ (De|Del|La|Los|Las) /g, (s) => s.toLowerCase());
export const root = process.env.NEXT_PUBLIC_API_URL!;
export async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(root + path, { signal, cache: "no-store" });
  if (!res.ok) throw Error("Datos no disponibles");
  return res.json();
}
