export type UserRole = 'viewer' | 'researcher' | 'environmental_analyst' | 'administrator';

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
  csrf_token: string;
  user: User;
}

export interface GeoJSONGeometry {
  type: string;
  coordinates: unknown;
}

export interface City {
  id: number;
  name: string;
  state: string;
  country: string;
  timezone: string;
  center: GeoJSONGeometry | null;
  boundary: GeoJSONGeometry | null;
  bounds: [number, number, number, number] | null;
  station_count: number;
  is_primary_region: boolean;
}

export interface Station {
  id: number;
  external_id: string;
  city_id: number;
  name: string;
  provider: string;
  longitude: number | null;
  latitude: number | null;
  geometry: GeoJSONGeometry | null;
  metadata: Record<string, unknown> | null;
  is_active: boolean;
  latest_no2_ug_m3: number | null;
  latest_observed_at: string | null;
}

export interface LocationSearchItem {
  entity_type: 'city' | 'station';
  id: number;
  name: string;
  subtitle: string;
  longitude: number | null;
  latitude: number | null;
  city_id: number | null;
}

export interface AirQualitySummary {
  city_id: number;
  city_name: string;
  pollutant: string;
  data_status: string;
  data_provenance: string;
  is_demonstration_data: boolean;
  latest_observed_at: string | null;
  freshness_label: string;
  observed_mean_ug_m3: number | null;
  observed_min_ug_m3: number | null;
  observed_max_ug_m3: number | null;
  estimated_ground_mean_ug_m3: number | null;
  latest_satellite_column_mol_m2: number | null;
  satellite_observed_at: string | null;
  monitoring_station_count: number;
  active_station_count: number;
  high_pollution_area_count: number;
  model_availability: string;
  active_model_version: string | null;
  forecast_available: boolean;
  forecast_24h_mean_ug_m3: number | null;
  notes: string[];
}

export interface HistoryPoint {
  timestamp: string;
  mean_ug_m3: number;
  min_ug_m3: number;
  max_ug_m3: number;
  sample_count: number;
}

export interface AirQualityHistory {
  city_id: number;
  pollutant: string;
  unit: string;
  data_status: string;
  is_demonstration_data: boolean;
  points: HistoryPoint[];
}

export interface SatelliteAsset {
  id: number;
  city_id: number;
  dataset_name: string;
  pollutant: string;
  observation_time: string;
  raster_uri: string;
  bounding_geometry: GeoJSONGeometry | null;
  native_resolution_metadata: Record<string, unknown> | null;
  quality_metadata: Record<string, unknown> | null;
  unit: string;
  physical_quantity: string;
}

export interface WeatherObservation {
  id: number;
  city_id: number | null;
  observed_at: string;
  temperature: number | null;
  humidity: number | null;
  wind_speed: number | null;
  wind_direction: number | null;
  precipitation: number | null;
  pressure: number | null;
  boundary_layer_height: number | null;
}

export interface WeatherForecast {
  id: number;
  city_id: number | null;
  issued_at: string;
  valid_at: string;
  forecast_variables: Record<string, number | string | null>;
}

export interface MLModel {
  id: number;
  model_name: string;
  model_type: string;
  version: string;
  artifact_uri: string;
  dataset_version: string;
  evaluation_metrics: {
    mae?: number;
    rmse?: number;
    r2?: number;
    mbe?: number;
    primary_unit?: string;
    spatial_validation?: { method: string; mae: number; rmse: number; r2: number; mbe: number };
    temporal_validation?: { method: string; mae: number; rmse: number; r2: number; mbe: number };
    uncertainty?: { method: string; empirical_coverage_80pct: number; mean_interval_width_ug_m3: number };
    scatter_samples?: Array<{ actual: number; predicted: number }>;
    residual_distribution?: Array<{ bin_start: number; bin_end: number; count: number }>;
    shap_importance?: Array<{ feature: string; mean_abs_shap: number; method: string }>;
    dataset_metadata?: Record<string, unknown>;
    horizons?: Record<string, unknown>;
    training_samples?: number;
    test_samples?: number;
  } | null;
  feature_schema: Record<string, unknown> | null;
  training_date: string;
  status: string;
}

export interface Prediction {
  id: number;
  city_id: number;
  model_id: number | null;
  model_name: string | null;
  model_version: string | null;
  pollutant: string;
  prediction_type: string;
  issued_at: string;
  valid_at: string;
  grid_resolution: number;
  raster_uri: string | null;
  uncertainty_raster_uri: string | null;
  metadata: Record<string, unknown> | null;
  tile_url_template: string | null;
}

export interface PointSample {
  prediction_id: number;
  longitude: number;
  latitude: number;
  status: string;
  pollutant?: string;
  estimated_no2_ug_m3: number | null;
  uncertainty_halfwidth_ug_m3: number | null;
  unit?: string;
  grid_resolution_m?: number;
  provenance_notice?: string;
}

export interface Hotspot {
  id: number;
  city_id: number;
  prediction_id: number | null;
  geometry: GeoJSONGeometry;
  intensity: number;
  persistence: number;
  detected_at: string;
  centroid: [number, number] | null;
  area_km2: number | null;
  severity: 'elevated' | 'high' | 'critical' | string;
  attribution_disclaimer: string;
}

export interface ForecastResponse {
  city_id: number;
  pollutant: string;
  status: string;
  message?: string;
  prediction_id?: number;
  issued_at?: string;
  model_id?: number;
  model_name?: string;
  model_version?: string;
  unit?: string;
  horizons: Record<
    string,
    {
      horizon: string;
      horizon_hours: number;
      valid_at: string;
      mean_ug_m3: number;
      lower_80_ug_m3: number;
      upper_80_ug_m3: number;
      weather_context: Record<string, number | string | null>;
    }
  >;
  points: Array<{
    horizon: string;
    horizon_hours: number;
    valid_at: string;
    mean_ug_m3: number;
    lower_80_ug_m3: number;
    upper_80_ug_m3: number;
  }>;
  evaluation_metrics?: Record<string, unknown> | null;
}

export interface ProcessingJob {
  id: number;
  job_type: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  progress: number;
  parameters: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface AlertItem {
  id: number;
  user_id: number;
  city_id: number;
  city_name: string | null;
  pollutant: string;
  threshold: number;
  enabled: boolean;
  created_at: string;
}

export interface AlertEventItem {
  id: number;
  alert_id: number;
  city_name: string | null;
  pollutant: string | null;
  threshold: number | null;
  observed_value: number;
  triggered_at: string;
  delivery_status: string;
}

export interface ReportItem {
  id: number;
  user_id: number | null;
  city_id: number;
  city_name: string | null;
  report_type: string;
  file_uri: string;
  generated_at: string;
  download_url: string;
}

export interface DataSourceItem {
  id: number;
  provider: string;
  dataset_name: string;
  license: string;
  attribution: string;
  last_successful_sync: string | null;
  status: string;
}

export interface ConfigurationStatus {
  app_name: string;
  environment: string;
  demo_mode: boolean;
  database_backend: string;
  storage_backend: string;
  warnings: string[];
  services: Record<string, { status: string; enabled: boolean; missing_fields: string[] }>;
}

export interface AssistantChatResponse {
  status: string;
  reply: string;
  citations: Array<Record<string, unknown>>;
  tools_used: string[];
  model: string | null;
  disclaimer: string;
}

// ---------------------------------------------------------------------------
// Upgrade Types: 10-Day AQI Forecasting, RAG Knowledge Base, Personal Health,
// Government Intelligence, AI Report Studio, Copilot & Extended Alerts
// ---------------------------------------------------------------------------

export interface CPCBCurrentAQI {
  aqi_available: boolean;
  overall_aqi: number | null;
  category: string | null;
  health_impact: string;
  dominant_pollutant: string | null;
  sub_indices: Record<
    string,
    {
      pollutant: string;
      concentration_normalized: number;
      cpcb_unit: string;
      averaging_period: string;
      sub_index: number;
      sub_index_category: string | null;
      health_impact: string;
    }
  >;
  available_pollutants: string[];
  insufficiency_reason: string | null;
  pollutant_averages?: Record<string, number>;
  latest_observed_at?: string | null;
  is_demonstration_data?: boolean;
}

export interface DailyForecastItem {
  id: number;
  valid_date: string;
  valid_at: string;
  horizon_days: number;
  horizon_hours: number;
  pollutant: string;
  predicted_concentration: number;
  lower_bound: number;
  upper_bound: number;
  uncertainty_halfwidth: number;
  uncertainty_level: 'low' | 'moderate' | 'elevated' | string;
  unit: string;
  aqi: number | null;
  aqi_category: string | null;
  pollutant_sub_index: number | null;
  dominant_pollutant: string | null;
  pollutant_breakdown: Record<
    string,
    { concentration: number; unit: string; sub_index: number | null }
  >;
  weather: Record<string, number | string | null>;
  has_hourly_weather: boolean;
  hourly_weather: Array<Record<string, number | string | null>>;
  precaution: string | null;
}

export interface Forecast10DayResponse {
  status: string;
  run_id?: number;
  city_id: number;
  city_name: string;
  state?: string;
  pollutant: string;
  horizon: string;
  max_days: number;
  message?: string;
  issued_at?: string;
  model_version?: string;
  model_type?: string;
  data_source?: string;
  input_data_freshness?: string | null;
  validation_status?: string;
  is_demonstration_data?: boolean;
  aqi_supported: boolean;
  aqi_unavailable_reason: string | null;
  current_aqi: CPCBCurrentAQI;
  summary: {
    highest_pollution_day: DailyForecastItem | null;
    lowest_pollution_day: DailyForecastItem | null;
    trend_direction: 'increasing' | 'decreasing' | 'stable' | string;
    trend_delta_pct: number;
    high_risk_day_count: number;
    confidence_label: string;
  } | null;
  high_risk_periods: Array<{
    valid_date: string;
    horizon_days: number;
    aqi: number | null;
    aqi_category: string;
    predicted_concentration: number;
    pollutant: string;
    uncertainty_level: string;
    reason: string;
  }>;
  daily_forecasts: DailyForecastItem[];
  pollutant_contributions: Array<{
    pollutant: string;
    mean_predicted_concentration: number;
    unit: string;
    mean_sub_index: number;
    category: string | null;
  }>;
  validation_metrics: {
    mean_mae: number | null;
    mean_rmse: number | null;
    mean_r2: number | null;
    mean_interval_coverage_80pct: number | null;
    methodology: string;
    uncertainty_notice: string;
  } | null;
}

export interface ForecastMetricsResponse {
  status: string;
  city_id: number;
  pollutant: string;
  model_version: string | null;
  by_model: Array<{
    model_type: string;
    model_name: string;
    horizons_evaluated: number;
    mean_mae: number;
    mean_rmse: number;
    mean_r2: number;
    mean_mbe: number;
    mean_interval_coverage: number;
    selected_horizons_count: number;
  }>;
  by_horizon: Array<{
    horizon_days: number;
    model_type: string;
    mae: number;
    rmse: number;
    r2: number;
    mbe: number;
    interval_coverage: number;
    backtest_folds: number;
    is_selected: boolean;
  }>;
}

export interface KnowledgeDocumentItem {
  id: number;
  title: string;
  organization: string;
  publication_date: string | null;
  source_url: string | null;
  jurisdiction: string;
  category: string;
  mime_type: string;
  content_hash: string;
  status: string;
  chunk_count: number;
  active_version: number;
  last_indexed_at: string | null;
  created_at: string;
}

export interface KnowledgeSearchHit {
  chunk_id: string;
  document_id: number | null;
  document_title: string;
  organization: string;
  publication_date: string | null;
  source_url: string | null;
  page_number: string | null;
  section_heading: string | null;
  jurisdiction: string;
  category: string;
  text: string;
  score: number;
  retrieval_method: string;
}

export interface UserHealthPreferences {
  configured: boolean;
  age_group: string | null;
  preferred_city_id: number | null;
  preferred_locality: string | null;
  outdoor_activities: string[];
  commute_pattern: string | null;
  exercise_preference: string | null;
  typical_outdoor_hours: number | null;
  respiratory_sensitivity: boolean;
  asthma_or_respiratory_condition: boolean;
  cardiovascular_sensitivity: boolean;
  pregnancy_disclosed: boolean;
  llm_personalization_consent: boolean;
  updated_at?: string | null;
}

export interface HealthAdvisoryResponse {
  city_id: number;
  city_name: string;
  generated_at: string;
  data_freshness: string | null;
  is_demonstration_data: boolean;
  llm_status: string;
  medical_disclaimer: string;
  urgent_care_notice: string;
  current_conditions: Record<string, unknown>;
  daily_precautions: Array<{
    valid_date: string;
    horizon_days: number;
    aqi: number | null;
    aqi_category: string | null;
    predicted_concentration: number | null;
    pollutant: string;
    exposure_level: string;
    precautions: string[];
    activity_guidance: Array<{ activity: string; recommendation: string; hourly_note: string }>;
  }>;
  indoor_air_guidance: string[];
  mask_guidance: string[];
  personal_exposure_tips: string[];
  emission_reduction_actions: string[];
  ai_synthesis: string | null;
  citations: Array<Record<string, unknown>>;
}

export interface PolicyRecommendationItem {
  id: number;
  city_id: number;
  action_plan_id: number | null;
  category: string;
  horizon_tier: 'immediate' | 'short_term' | 'medium_term' | 'long_term' | string;
  recommended_action: string;
  problem_addressed: string;
  supporting_evidence: string;
  responsible_authority: string;
  priority_level: string;
  timeframe: string;
  performance_indicator: string;
  citations: Array<Record<string, unknown>>;
  limitations: string | null;
  status: 'proposed' | 'planned' | 'in_progress' | 'completed' | string;
  updated_at: string;
}

export interface GovernmentAnalysisResponse {
  city_id: number;
  city_name: string;
  state: string;
  jurisdiction_grap_applicable: boolean;
  generated_at: string;
  llm_status: string;
  legal_disclaimer: string;
  current_statistics: Record<string, unknown>;
  forecast_overview: Record<string, unknown>;
  priority_hotspots: Array<Record<string, unknown>>;
  monitoring_coverage_gaps: Array<{ area: string; finding: string; recommendation: string }>;
  recommendations: PolicyRecommendationItem[];
  citations: Array<Record<string, unknown>>;
}

export interface AIReportSummaryItem {
  id: number;
  city_id: number;
  city_name: string;
  report_type: 'personal' | 'government' | 'comprehensive' | string;
  pollutant: string;
  observation_date: string | null;
  forecast_horizon_days: number;
  status: string;
  title: string;
  model_version: string | null;
  forecast_issue_timestamp: string | null;
  llm_status: string;
  generation_latency_ms: number | null;
  created_at: string;
  completed_at: string | null;
  pdf_url: string | null;
}

export interface AIReportDetail extends AIReportSummaryItem {
  sections: Array<{
    id: number;
    section_code: string;
    title: string;
    content_markdown: string;
    structured_data: Record<string, unknown> | null;
    status: string;
    agent_name: string;
    updated_at: string;
  }>;
  citations: Array<{
    id: number;
    citation_number: number;
    document_id: number | null;
    document_title: string;
    organization: string;
    publication_date: string | null;
    source_url: string | null;
    page_number: string | null;
    section_heading: string | null;
    snippet: string | null;
  }>;
  agent_logs: Array<{
    agent_name: string;
    status: string;
    duration_ms: number;
    error_message: string | null;
    executed_at: string;
  }>;
  report_metadata: Record<string, unknown> | null;
}

export interface CopilotConversationSummary {
  id: number;
  city_id: number | null;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface CopilotMessageItem {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  route_type: string | null;
  citations: Array<Record<string, unknown>>;
  tools_used: string[];
  model_used: string | null;
  status: string;
  created_at: string;
}

export interface NotificationPreferenceItem {
  forecast_alerts_enabled: boolean;
  aqi_threshold: number;
  pollutant_thresholds: Record<string, number>;
  high_pollution_day_enabled: boolean;
  forecast_shift_enabled: boolean;
  freshness_alert_enabled: boolean;
  personal_precaution_enabled: boolean;
  email_enabled: boolean;
  cooldown_hours: number;
}

export interface EnvironmentalAlertItem {
  id: number;
  city_id: number;
  city_name?: string | null;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  pollutant: string | null;
  predicted_value: number | null;
  aqi_value: number | null;
  forecast_issue_time: string | null;
  uncertainty_note: string | null;
  is_read: boolean;
  delivery_status: string;
  triggered_at: string;
}
