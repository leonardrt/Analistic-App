// ─── Auth ─────────────────────────────────────────────────────────────────

export interface UserOut {
  id: number;
  email: string;
  role: string;
  subscription_tier: "free" | "premium";
  is_premium: boolean;
  created_at: string;
}

export interface TokenOut {
  access_token: string;
  token_type: string;
  subscription_tier: "free" | "premium";
}

// ─── Sports ───────────────────────────────────────────────────────────────

export type Sport = "nba" | "mlb" | "soccer" | "nfl";

// ─── Alerts ───────────────────────────────────────────────────────────────

export interface AlertPreference {
  id: number;
  user_id: number;
  sport: string;
  min_confidence: string;
  min_ev: number | null;
  active: boolean;
  created_at: string;
}

export interface PendingAlertItem {
  id: number;
  preference_id: number;
  game_id: number;
  prediction_id: number;
  alert_reason: string;
  summary: string | null;
  created_at: string;
  sent_at: string | null;
}

export interface Team {
  id: number;
  name: string;
  full_name: string;
  abbreviation: string;
  city: string;
  conference: string | null;
  division: string | null;
}

export interface Game {
  id: number;
  home_team: Team;
  away_team: Team;
  scheduled_at: string;
  status: "scheduled" | "in_progress" | "final" | "postponed";
  home_score: number | null;
  away_score: number | null;
  season: number;
  season_type: string;
  is_demo: boolean;
}

export interface OddsSnapshot {
  bookmaker: string;
  home_odds: number | null;
  away_odds: number | null;
  home_implied_prob: number | null;
  away_implied_prob: number | null;
  observed_at: string;
}

export interface ValueIndicator {
  bookmaker: string;
  home_ev: number | null;
  away_ev: number | null;
  home_fair_odds: number | null;
  away_fair_odds: number | null;
}

export interface RankingEntry {
  rank: number | null;
  team_id: number;
  abbreviation: string;
  full_name: string;
  city: string;
  conference: string | null;
  division: string | null;
  elo: number | null;
  games_played: number | null;
  updated_at: string | null;
}

export interface RankingsOut {
  season: number;
  total_teams: number;
  teams_with_elo: number;
  is_provisional: boolean;
  generated_at: string;
  entries: RankingEntry[];
}

export type DataQuality = "ok" | "degraded" | "insufficient";
export type Confidence = "low" | "medium" | "high";

export interface Prediction {
  id: number;
  game_id: number;
  model_version: string;
  home_win_prob: number | null;
  away_win_prob: number | null;
  confidence: Confidence | null;
  data_quality: DataQuality;
  data_quality_label: string;
  is_demo: boolean;
  issued_at: string;
  key_factors: Record<string, number | null | boolean> | null;
  latest_odds: OddsSnapshot[];
  value_indicators: ValueIndicator[];
  brier_score: number | null;
}

// ─── Validación del modelo ────────────────────────────────────────────────

export interface ConfidenceBand {
  total: number;
  correct: number;
  accuracy: number | null;
  mean_brier: number | null;
}

export interface CalibrationBucket {
  bucket: string;
  predicted_avg: number;
  actual_win_rate: number;
  n: number;
}

export interface AccuracyStats {
  season: number | null;
  total_resolved: number;
  correct_predictions: number;
  accuracy: number | null;
  mean_brier: number | null;
  brier_reference: Record<string, number>;
  by_confidence: Record<string, ConfidenceBand>;
  calibration: CalibrationBucket[];
  generated_at: string;
  is_demo: boolean;
}
