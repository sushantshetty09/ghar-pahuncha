/** Bengaluru areas, for picking a place without sharing an exact location. */

export interface Area {
  label: string;
  lat: number;
  lng: number;
}

export const AREAS: Area[] = [
  { label: "Indiranagar", lat: 12.97, lng: 77.64 },
  { label: "Koramangala", lat: 12.93, lng: 77.62 },
  { label: "Jayanagar", lat: 12.93, lng: 77.58 },
  { label: "HSR Layout", lat: 12.91, lng: 77.64 },
  { label: "Whitefield", lat: 12.97, lng: 77.75 },
  { label: "Malleshwaram", lat: 13.0, lng: 77.57 },
  { label: "BTM Layout", lat: 12.92, lng: 77.61 },
  { label: "JP Nagar", lat: 12.91, lng: 77.59 },
  { label: "Hebbal", lat: 13.04, lng: 77.59 },
  { label: "Banashankari", lat: 12.93, lng: 77.55 },
  { label: "Electronic City", lat: 12.84, lng: 77.68 },
  { label: "Marathahalli", lat: 12.96, lng: 77.7 },
  { label: "Rajajinagar", lat: 12.99, lng: 77.55 },
  { label: "Yelahanka", lat: 13.1, lng: 77.59 },
  { label: "MG Road", lat: 12.98, lng: 77.61 },
  { label: "Bellandur", lat: 12.93, lng: 77.68 },
];

export function searchAreas(query: string, limit = 6): Area[] {
  const q = query.trim().toLowerCase();
  if (!q) return AREAS.slice(0, limit);
  return AREAS.filter((a) => a.label.toLowerCase().includes(q)).slice(0, limit);
}

export function nearestArea(lat: number, lng: number): Area {
  let best = AREAS[0];
  let bestD = Infinity;
  for (const a of AREAS) {
    const d = (a.lat - lat) ** 2 + ((a.lng - lng) * Math.cos((lat * Math.PI) / 180)) ** 2;
    if (d < bestD) {
      best = a;
      bestD = d;
    }
  }
  return best;
}

export const round = (n: number, decimals: number) => Math.round(n * 10 ** decimals) / 10 ** decimals;
