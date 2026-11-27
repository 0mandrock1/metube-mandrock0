export interface TubeProbe {
  kind?: 'single' | 'playlist';
  title: string;
  uploader: string;
  duration: number | null;
  heights: number[];
  hasAudio: boolean | null;
  videoKnown: boolean;
  count?: number;
  entries?: {title: string; duration: number | null}[];
}

export interface TubeResult {
  source: 'youtube' | 'music';
  kind: 'video' | 'track' | 'album' | 'playlist';
  id: string;
  url: string;
  title: string;
  author: string;
  year?: string;
  duration: number | null;
  count: number | null;
  thumbnail: string;
}

export interface TubeSearch {
  query: string;
  youtube: TubeResult[];
  music: TubeResult[];
  errors: Partial<Record<'youtube' | 'music', string>>;
}

export function isListKind(kind: string): boolean {
  return kind === 'album' || kind === 'playlist';
}

export function formatDuration(total: number | null | undefined): string {
  if (total == null || !Number.isFinite(total) || total < 0) return '';
  const s = Math.round(total);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`;
}

/** Alternate two result lists so the mixed view shows both sources near the top. */
export function interleave<T>(a: T[], b: T[]): T[] {
  const out: T[] = [];
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if (i < a.length) out.push(a[i]);
    if (i < b.length) out.push(b[i]);
  }
  return out;
}
