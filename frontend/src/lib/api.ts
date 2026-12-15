import type {
  AccuracyStats,
  Game,
  GameRoster,
  PlayerDetail,
  PlayerListItem,
  Prediction,
  RecentPrediction,
  RankingsOut,
  Sport,
  TokenOut,
  UserOut,
} from "@/types";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function get<T>(path: string, token?: string): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, {
    next: { revalidate: 60 },
    headers,
  });
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`);
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown, token?: string): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw Object.assign(new Error(`API ${path} → ${res.status}`), {
      status: res.status,
      detail,
    });
  }
  return res.json() as Promise<T>;
}

// ── Games ──────────────────────────────────────────────────────────────────

export function getTodayGames(date?: string, sport: Sport = "nba"): Promise<Game[]> {
  const params = new URLSearchParams({ sport });
  if (date) params.set("date", date);
  return get<Game[]>(`/api/v1/games?${params}`);
}

export function getGame(id: number): Promise<Game> {
  return get<Game>(`/api/v1/games/${id}`);
}

export function getPrediction(gameId: number, token?: string): Promise<Prediction> {
  return get<Prediction>(`/api/v1/games/${gameId}/prediction`, token);
}

export function getRecentPredictions(
  limit = 10,
  sport: Sport = "nba"
): Promise<RecentPrediction[]> {
  const params = new URLSearchParams({ limit: String(limit), sport });
  return get<RecentPrediction[]>(`/api/v1/predictions/recent?${params}`);
}

// ── Rankings ───────────────────────────────────────────────────────────────

export function getRankings(season?: number, sport: Sport = "nba"): Promise<RankingsOut> {
  const params = new URLSearchParams({ sport });
  if (season) params.set("season", String(season));
  return get<RankingsOut>(`/api/v1/rankings?${params}`);
}

// ── Validation ────────────────────────────────────────────────────────────

export function getAccuracy(season?: number): Promise<AccuracyStats> {
  const q = season ? `?season=${season}` : "";
  return get<AccuracyStats>(`/api/v1/validation/accuracy${q}`);
}

// ── Auth ──────────────────────────────────────────────────────────────────

export function register(email: string, password: string): Promise<UserOut> {
  return post<UserOut>("/api/v1/auth/register", { email, password });
}

export function login(email: string, password: string): Promise<TokenOut> {
  return post<TokenOut>("/api/v1/auth/login", { email, password });
}

export function getMe(token: string): Promise<UserOut> {
  return get<UserOut>("/api/v1/auth/me", token);
}

// ── Alerts ─────────────────────────────────────────────────────────────────

export function getAlertPreferences(token: string) {
  return get<import("@/types").AlertPreference[]>("/api/v1/alerts/preferences", token);
}

export function createAlertPreference(
  body: { sport: string; min_confidence: string; min_ev?: number | null },
  token: string
) {
  return post<import("@/types").AlertPreference>("/api/v1/alerts/preferences", body, token);
}

export function deleteAlertPreference(id: number, token: string) {
  return fetch(`${BASE}/api/v1/alerts/preferences/${id}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
}

// ── Players ────────────────────────────────────────────────────────────────

export function getPlayers(opts?: {
  teamId?: number;
  bdlTeamId?: number;
  season?: number;
  name?: string;
  limit?: number;
  offset?: number;
}): Promise<PlayerListItem[]> {
  const params = new URLSearchParams();
  if (opts?.teamId) params.set("team_id", String(opts.teamId));
  if (opts?.bdlTeamId) params.set("bdl_team_id", String(opts.bdlTeamId));
  if (opts?.season) params.set("season", String(opts.season));
  if (opts?.name) params.set("name", opts.name);
  if (opts?.limit) params.set("limit", String(opts.limit));
  if (opts?.offset) params.set("offset", String(opts.offset));
  return get<PlayerListItem[]>(`/api/v1/players?${params}`);
}

export function getPlayer(id: number): Promise<PlayerDetail> {
  return get<PlayerDetail>(`/api/v1/players/${id}`);
}

export function getGameRoster(gameId: number, season?: number): Promise<GameRoster> {
  const q = season ? `?season=${season}` : "";
  return get<GameRoster>(`/api/v1/games/${gameId}/players${q}`);
}

export function getPendingAlerts(token: string) {
  return get<import("@/types").PendingAlertItem[]>("/api/v1/alerts/pending", token);
}
