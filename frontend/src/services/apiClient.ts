import type {
  AIReportDetail,
  AIReportSummaryItem,
  AirQualityHistory,
  AirQualitySummary,
  AlertEventItem,
  AlertItem,
  AssistantChatResponse,
  AuthTokenResponse,
  City,
  ConfigurationStatus,
  CopilotConversationSummary,
  CopilotMessageItem,
  DataSourceItem,
  EnvironmentalAlertItem,
  Forecast10DayResponse,
  ForecastMetricsResponse,
  ForecastResponse,
  GovernmentAnalysisResponse,
  HealthAdvisoryResponse,
  Hotspot,
  KnowledgeDocumentItem,
  KnowledgeSearchHit,
  LocationSearchItem,
  MLModel,
  NotificationPreferenceItem,
  PointSample,
  PolicyRecommendationItem,
  Prediction,
  ProcessingJob,
  ReportItem,
  SatelliteAsset,
  Station,
  User,
  UserHealthPreferences,
  WeatherForecast,
  WeatherObservation,
} from '@/types/api';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: unknown;

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function getStoredToken(): string | null {
  try {
    return localStorage.getItem('geosense_access_token');
  } catch {
    return null;
  }
}

function getStoredCsrf(): string | null {
  try {
    return localStorage.getItem('geosense_csrf_token');
  } catch {
    return null;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const csrf = getStoredCsrf();
  const headers = new Headers(init.headers || {});
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (csrf) {
    headers.set('X-CSRF-Token', csrf);
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    credentials: 'include',
  });

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    data = await response.json();
  } else {
    data = await response.text();
  }

  if (!response.ok) {
    const errObj = (data as { error?: { message?: string; code?: string; details?: unknown }; detail?: string }) || {};
    const msg =
      errObj.error?.message ||
      (typeof errObj.detail === 'string' ? errObj.detail : null) ||
      `Request failed with status ${response.status}`;
    throw new ApiError(msg, response.status, errObj.error?.code, errObj.error?.details);
  }
  return data as T;
}

export const api = {
  // System
  getHealth: () => request<{ status: string; demo_mode: boolean; environment: string; timestamp: string }>('/system/health'),
  getReadiness: () => request<Record<string, unknown>>('/system/readiness'),
  getDataSources: () => request<{ items: DataSourceItem[] }>('/system/data-sources'),
  getConfigurationStatus: () => request<ConfigurationStatus>('/system/configuration-status'),
  listUsers: () => request<User[]>('/system/users'),
  updateUser: (userId: number, payload: { role?: string; is_active?: boolean }) =>
    request<User>(`/system/users/${userId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  listJobs: () => request<{ items: ProcessingJob[] }>('/system/jobs'),
  flushCache: () => request<{ status: string; deleted_keys: number }>('/system/cache/flush', { method: 'POST' }),

  // Auth
  register: (payload: { name: string; email: string; password: string; role?: string }) =>
    request<AuthTokenResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (payload: { email: string; password: string }) =>
    request<AuthTokenResponse>('/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  refresh: (refreshToken?: string) =>
    request<AuthTokenResponse>('/auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
  logout: () => request<{ status: string }>('/auth/logout', { method: 'POST' }),
  getMe: () => request<User>('/auth/me'),

  // Geo & Environmental
  listCities: () => request<City[]>('/cities'),
  getCity: (id: number) => request<City>(`/cities/${id}`),
  createCity: (payload: {
    name: string;
    state: string;
    country: string;
    timezone: string;
    center_lon: number;
    center_lat: number;
  }) => request<City>('/cities', { method: 'POST', body: JSON.stringify(payload) }),
  listStations: (cityId?: number, pollutant = 'NO2') =>
    request<Station[]>(`/stations?${new URLSearchParams({ ...(cityId ? { city_id: String(cityId) } : {}), pollutant })}`),
  searchLocations: (q: string) =>
    request<LocationSearchItem[]>(`/locations/search?${new URLSearchParams({ q })}`),
  getAirQualitySummary: (cityId: number, pollutant = 'NO2', startDate?: string, endDate?: string) => {
    const params = new URLSearchParams({ city_id: String(cityId), pollutant });
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    return request<AirQualitySummary>(`/air-quality/summary?${params}`);
  },
  getAirQualityHistory: (cityId: number, pollutant = 'NO2', stationId?: number) => {
    const params = new URLSearchParams({ city_id: String(cityId), pollutant });
    if (stationId) params.set('station_id', String(stationId));
    return request<AirQualityHistory>(`/air-quality/history?${params}`);
  },
  listSatelliteAssets: (cityId: number, pollutant = 'NO2') =>
    request<SatelliteAsset[]>(`/satellite/assets?city_id=${cityId}&pollutant=${pollutant}`),
  getWeather: (cityId: number) => request<WeatherObservation[]>(`/weather?city_id=${cityId}`),
  getWeatherForecast: (cityId: number) => request<WeatherForecast[]>(`/weather/forecast?city_id=${cityId}`),

  // ML, Downscaling, Forecasting, Hotspots & Jobs
  startDownscalingJob: (payload: {
    city_id: number;
    pollutant: string;
    model_id?: number;
    grid_resolution: 500 | 100;
    target_date?: string;
  }) => request<ProcessingJob>('/downscaling/jobs', { method: 'POST', body: JSON.stringify(payload) }),
  startTrainingJob: (payload: { city_id: number; pollutant?: string; include_forecasting?: boolean }) =>
    request<ProcessingJob>('/training/jobs', { method: 'POST', body: JSON.stringify(payload) }),
  startIngestionJob: (payload: { provider: string; city_id: number; start_date?: string; end_date?: string }) =>
    request<ProcessingJob>('/ingestion/jobs', { method: 'POST', body: JSON.stringify(payload) }),
  uploadCpcbCsv: (cityId: number, file: File) => {
    const form = new FormData();
    form.append('city_id', String(cityId));
    form.append('file', file);
    return request<Record<string, unknown>>('/ingestion/cpcb/upload', { method: 'POST', body: form });
  },
  getJob: (jobId: number) => request<ProcessingJob>(`/jobs/${jobId}`),
  listPredictions: (cityId?: number, predictionType?: string) => {
    const params = new URLSearchParams();
    if (cityId) params.set('city_id', String(cityId));
    if (predictionType) params.set('prediction_type', predictionType);
    return request<Prediction[]>(`/predictions?${params}`);
  },
  samplePrediction: (predictionId: number, lon: number, lat: number) =>
    request<PointSample>(`/predictions/${predictionId}/sample?lon=${lon}&lat=${lat}`),
  getForecasts: (cityId: number, pollutant = 'NO2') =>
    request<ForecastResponse>(`/forecasts?city_id=${cityId}&pollutant=${pollutant}`),
  listHotspots: (cityId?: number) =>
    request<Hotspot[]>(`/hotspots${cityId ? `?city_id=${cityId}` : ''}`),
  listModels: () => request<MLModel[]>('/models'),
  getModelExplanations: (modelId: number) =>
    request<{
      model_id: number;
      model_name: string;
      version: string;
      status: string;
      global_feature_importance: Array<{ feature: string; mean_abs_shap: number; method: string }>;
      uncertainty?: { method: string; empirical_coverage_80pct: number; mean_interval_width_ug_m3: number };
      scientific_notice: string;
    }>(`/models/${modelId}/explanations`),

  // Alerts & Reports
  listAlerts: () => request<AlertItem[]>('/alerts'),
  createAlert: (payload: { city_id: number; pollutant: string; threshold: number; enabled?: boolean }) =>
    request<AlertItem>('/alerts', { method: 'POST', body: JSON.stringify(payload) }),
  updateAlert: (id: number, payload: { threshold?: number; enabled?: boolean }) =>
    request<AlertItem>(`/alerts/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteAlert: (id: number) => request<void>(`/alerts/${id}`, { method: 'DELETE' }),
  listAlertHistory: () => request<AlertEventItem[]>('/alerts/history'),
  evaluateAlerts: () => request<{ evaluated: number; triggered: number }>('/alerts/evaluate', { method: 'POST' }),
  listReports: () => request<ReportItem[]>('/reports'),
  createReport: (payload: {
    city_id: number;
    report_type: 'daily_pdf' | 'weekly_pdf' | 'csv_export' | 'geojson_export' | 'geotiff_export';
    pollutant?: string;
    start_date?: string;
    end_date?: string;
  }) => request<ReportItem>('/reports', { method: 'POST', body: JSON.stringify(payload) }),

  // Copilot (legacy & upgraded RAG)
  chatCopilot: (payload: {
    message: string;
    city_id?: number;
    pollutant?: string;
    history?: Array<{ role: string; content: string }>;
  }) => request<AssistantChatResponse>('/assistant/chat', { method: 'POST', body: JSON.stringify(payload) }),
  chatRagCopilot: (payload: {
    message: string;
    city_id?: number;
    pollutant?: string;
    conversation_id?: number;
    include_health_context?: boolean;
  }) =>
    request<{
      conversation_id: number;
      message_id: number;
      status: string;
      route_type: string;
      reply: string;
      citations: Array<Record<string, unknown>>;
      tools_used: string[];
      model: string | null;
      disclaimer: string;
    }>('/copilot/chat', { method: 'POST', body: JSON.stringify(payload) }),
  listCopilotConversations: () => request<{ items: CopilotConversationSummary[] }>('/copilot/conversations'),
  getCopilotConversation: (conversationId: number) =>
    request<{ conversation: CopilotConversationSummary; messages: CopilotMessageItem[] }>(
      `/copilot/conversations/${conversationId}`
    ),

  // 10-Day AQI Forecasting
  get10DayForecast: (cityId: number, pollutant = 'NO2', horizon = '10d') =>
    request<Forecast10DayResponse>(
      `/forecasts/10-day?${new URLSearchParams({ city_id: String(cityId), pollutant, horizon })}`
    ),
  getDailyForecasts: (cityId: number, pollutant = 'NO2', horizonDays = 10) =>
    request<Forecast10DayResponse>(
      `/forecasts/daily?${new URLSearchParams({ city_id: String(cityId), pollutant, horizon_days: String(horizonDays) })}`
    ),
  listForecastModels: (cityId?: number, pollutant?: string) => {
    const params = new URLSearchParams();
    if (cityId) params.set('city_id', String(cityId));
    if (pollutant) params.set('pollutant', pollutant);
    return request<{ items: MLModel[]; total: number }>(`/forecasts/models?${params}`);
  },
  getForecastMetrics: (cityId: number, pollutant = 'NO2') =>
    request<ForecastMetricsResponse>(
      `/forecasts/metrics?${new URLSearchParams({ city_id: String(cityId), pollutant })}`
    ),
  train10DayForecasts: (payload: { city_id: number; pollutants?: string[]; run_sync?: boolean }) =>
    request<Record<string, unknown>>('/forecasts/train', { method: 'POST', body: JSON.stringify(payload) }),

  // RAG Knowledge Base
  listKnowledgeDocuments: (category?: string, jurisdiction?: string) => {
    const params = new URLSearchParams();
    if (category) params.set('category', category);
    if (jurisdiction) params.set('jurisdiction', jurisdiction);
    return request<{ items: KnowledgeDocumentItem[]; total: number; vector_backend: string; embedding_model: string }>(
      `/knowledge/documents?${params}`
    );
  },
  uploadKnowledgeDocument: (form: FormData) =>
    request<KnowledgeDocumentItem>('/knowledge/documents', { method: 'POST', body: form }),
  deleteKnowledgeDocument: (documentId: number) =>
    request<void>(`/knowledge/documents/${documentId}`, { method: 'DELETE' }),
  reindexKnowledgeBase: (documentId?: number) =>
    request<Record<string, unknown>>('/knowledge/reindex', {
      method: 'POST',
      body: JSON.stringify({ document_id: documentId ?? null }),
    }),
  searchKnowledgeBase: (payload: {
    query: string;
    top_k?: number;
    category?: string;
    jurisdiction?: string;
  }) =>
    request<{ query: string; hits: KnowledgeSearchHit[]; retrieval_backend: string }>('/knowledge/search', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Personal Health Preferences & Advisory
  getHealthPreferences: () => request<UserHealthPreferences>('/health/preferences'),
  updateHealthPreferences: (payload: Partial<UserHealthPreferences>) =>
    request<UserHealthPreferences>('/health/preferences', { method: 'PUT', body: JSON.stringify(payload) }),
  deleteHealthPreferences: () => request<void>('/health/preferences', { method: 'DELETE' }),
  getHealthAdvisory: (cityId: number, pollutant = 'NO2') =>
    request<HealthAdvisoryResponse>(
      `/health/advisory?${new URLSearchParams({ city_id: String(cityId), pollutant })}`
    ),

  // Government Intelligence & Mitigation Action Plans
  getGovernmentAnalysis: (cityId: number, pollutant = 'NO2') =>
    request<GovernmentAnalysisResponse>(
      `/government/analysis?${new URLSearchParams({ city_id: String(cityId), pollutant })}`
    ),
  getGovernmentRecommendations: (cityId: number, horizonTier?: string, category?: string) => {
    const params = new URLSearchParams({ city_id: String(cityId) });
    if (horizonTier) params.set('horizon_tier', horizonTier);
    if (category) params.set('category', category);
    return request<{ items: PolicyRecommendationItem[]; total: number }>(`/government/recommendations?${params}`);
  },
  createGovernmentActionPlan: (payload: { city_id: number; title?: string; pollutant?: string }) =>
    request<Record<string, unknown>>('/government/action-plan', { method: 'POST', body: JSON.stringify(payload) }),
  updateGovernmentActionStatus: (actionId: number, status: 'proposed' | 'planned' | 'in_progress' | 'completed') =>
    request<PolicyRecommendationItem>(`/government/actions/${actionId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  // AI Report Studio
  generateAIReport: (payload: {
    city_id: number;
    report_type: 'personal' | 'government' | 'comprehensive';
    pollutant?: string;
    observation_date?: string;
    forecast_horizon_days?: number;
    included_sections?: string[];
    include_personal_preferences?: boolean;
  }) => request<AIReportDetail>('/ai-reports/generate', { method: 'POST', body: JSON.stringify(payload) }),
  listAIReports: (cityId?: number) =>
    request<{ items: AIReportSummaryItem[] }>(`/ai-reports${cityId ? `?city_id=${cityId}` : ''}`),
  getAIReport: (reportId: number) => request<AIReportDetail>(`/ai-reports/${reportId}`),
  getAIReportCitations: (reportId: number) =>
    request<{ report_id: number; citations: AIReportDetail['citations'] }>(`/ai-reports/${reportId}/citations`),
  regenerateAIReportSection: (reportId: number, sectionCode: string) =>
    request<AIReportDetail>(`/ai-reports/${reportId}/regenerate-section`, {
      method: 'POST',
      body: JSON.stringify({ section_code: sectionCode }),
    }),

  // Extended Notification Preferences & Environmental Alerts
  getNotificationPreferences: () => request<NotificationPreferenceItem>('/alerts/preferences'),
  updateNotificationPreferences: (payload: Partial<NotificationPreferenceItem>) =>
    request<NotificationPreferenceItem>('/alerts/preferences', { method: 'PUT', body: JSON.stringify(payload) }),
  listEnvironmentalAlerts: (cityId?: number) =>
    request<{ items: EnvironmentalAlertItem[] }>(`/alerts/notifications${cityId ? `?city_id=${cityId}` : ''}`),
  evaluateForecastAlerts: (cityId?: number) =>
    request<{ evaluated: number; created: number; skipped_cooldown: number }>(
      `/alerts/evaluate-forecasts${cityId ? `?city_id=${cityId}` : ''}`,
      { method: 'POST' }
    ),
};

export function resolveTileUrl(pathOrTemplate: string): string {
  if (pathOrTemplate.startsWith('http://') || pathOrTemplate.startsWith('https://')) {
    return pathOrTemplate;
  }
  const baseOrigin = API_BASE_URL.replace(/\/api\/v1\/?$/, '');
  return `${baseOrigin}${pathOrTemplate}`;
}
