// Typed client for the AAV Viewer backend. All requests go through the Vite
// dev proxy at /api (see vite.config.ts).

export type Palette = 'diverging' | 'sequential' | 'hydrophobicity' | 'electrostatic';

export interface PropertyMeta {
  name: string;
  label: string;
  units: string;
  palette: Palette;
}

export interface Annotation {
  label: string;
  chain: string;
  start: number;
  end: number;
  note?: string;
}

export interface StructureEntry {
  id: string;
  label: string;
  serotype?: string;
  pdb_id?: string;
  uploaded?: boolean;
  properties?: PropertyMeta[];
  annotations?: Annotation[];
}

export interface PropertyData {
  id: string;
  property: string;
  label: string;
  units: string;
  palette: Palette;
  min: number;
  max: number;
  /** values[authChainId][authSeqId] = value */
  values: Record<string, Record<string, number>>;
}

export interface AssemblyStep {
  /** Stepper identity: 'monomer' | 'pentamer' | 'full'. */
  key: string;
  label: string;
  copies: number;
}

export interface AssemblyInfo {
  id: string;
  /** mmCIF assembly id that generates the full capsid, or null if none. */
  fullAssemblyId: string | null;
  asymCopies: number;
  totalCopies: number;
  steps: AssemblyStep[];
}

async function getJson<T>(url: string): Promise<T> {
  const resp = await fetch(url);
  if (!resp.ok) {
    const text = await resp.text().catch(() => '');
    throw new Error(`${resp.status} ${resp.statusText}: ${text}`);
  }
  return resp.json() as Promise<T>;
}

export async function fetchStructures(): Promise<StructureEntry[]> {
  const data = await getJson<{ structures: StructureEntry[] }>('/api/structures');
  return data.structures;
}

export function cifUrl(id: string): string {
  return `/api/structures/${id}/cif`;
}

export function volumeUrl(id: string, name: string): string {
  return `/api/structures/${id}/volume/${name}`;
}

export function fetchAssemblyInfo(id: string): Promise<AssemblyInfo> {
  return getJson<AssemblyInfo>(`/api/structures/${id}/assemblies`);
}

export function fetchProperty(id: string, name: string): Promise<PropertyData> {
  return getJson<PropertyData>(`/api/structures/${id}/property/${name}`);
}

export async function uploadStructure(file: File): Promise<StructureEntry> {
  const form = new FormData();
  form.append('file', file);
  const resp = await fetch('/api/upload', { method: 'POST', body: form });
  if (!resp.ok) throw new Error(`Upload failed: ${resp.status}`);
  return resp.json() as Promise<StructureEntry>;
}
