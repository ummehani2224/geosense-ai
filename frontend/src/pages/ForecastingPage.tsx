import React, { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  Calendar,
  CloudRain,
  Compass,
  Info,
  Play,
  ShieldAlert,
  Thermometer,
  TrendingDown,
  TrendingUp,
  Wind,
} from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatCard, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { DailyForecastItem } from '@/types/api';

const HORIZON_OPTIONS = [
  { value: '24h', label: '24h' },
  { value: '48h', label: '48h' },
  { value: '3d', label: '3 Days' },
  { value: '5d', label: '5 Days' },
  { value: '7d', label: '7 Days' },
  { value: '10d', label: '10 Days' },
] as const;

const POLLUTANT_OPTIONS = ['NO2', 'PM2.5', 'PM10', 'SO2', 'CO', 'O3'] as const;

function aqiBadgeTone(category: string | null | undefined): string {
  switch (category) {
    case 'Good':
      return 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800';
    case 'Satisfactory':
      return 'bg-lime-50 text-lime-800 border-lime-200 dark:bg-lime-950/50 dark:text-lime-300 dark:border-lime-800';
    case 'Moderate':
      return 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800';
    case 'Poor':
      return 'bg-orange-50 text-orange-800 border-orange-200 dark:bg-orange-950/50 dark:text-orange-300 dark:border-orange-800';
    case 'Very Poor':
      return 'bg-red-50 text-red-800 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-800';
    case 'Severe':
      return 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-950/70 dark:text-rose-200 dark:border-rose-800';
    default:
      return 'bg-surface-subtle text-muted border-border';
  }
}

export const ForecastingPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, setSelectedCityId, pollutant, setPollutant, user } = useAppStore();
  const [horizon, setHorizon] = useState<'24h' | '48h' | '3d' | '5d' | '7d' | '10d'>('10d');
  const [selectedDay, setSelectedDay] = useState<DailyForecastItem | null>(null);
  const [trainError, setTrainError] = useState<string | null>(null);

  const { data: cities = [] } = useQuery({
    queryKey: ['cities'],
    queryFn: api.listCities,
  });

  const {
    data: forecast,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['forecast-10day', selectedCityId, pollutant, horizon],
    queryFn: () => api.get10DayForecast(selectedCityId, pollutant, horizon),
    enabled: Boolean(selectedCityId),
  });

  const { data: metricsData } = useQuery({
    queryKey: ['forecast-metrics', selectedCityId, pollutant],
    queryFn: () => api.getForecastMetrics(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const { data: history } = useQuery({
    queryKey: ['history', selectedCityId, pollutant],
    queryFn: () => api.getAirQualityHistory(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const canTrain = user && ['researcher', 'environmental_analyst', 'administrator'].includes(user.role);

  const trainMutation = useMutation({
    mutationFn: () => api.train10DayForecasts({ city_id: selectedCityId, run_sync: true }),
    onMutate: () => setTrainError(null),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['forecast-10day'] });
      queryClient.invalidateQueries({ queryKey: ['forecast-metrics'] });
      queryClient.invalidateQueries({ queryKey: ['models'] });
    },
    onError: (err) => {
      setTrainError(err instanceof ApiError ? err.message : 'Unable to train 10-day forecast models.');
    },
  });

  const activeDay = useMemo(() => {
    const days = forecast?.daily_forecasts || [];
    if (!days.length) return null;
    if (selectedDay && days.some((d) => d.valid_date === selectedDay.valid_date)) {
      return days.find((d) => d.valid_date === selectedDay.valid_date) || days[0];
    }
    return days[0];
  }, [forecast, selectedDay]);

  const combinedSeries = useMemo(() => {
    // Aggregate historical observations by date so historical vs predicted chart aligns cleanly on daily scale
    const histByDate = new Map<string, number[]>();
    for (const pt of history?.points || []) {
      const dkey = new Date(pt.timestamp).toISOString().slice(0, 10);
      const list = histByDate.get(dkey) || [];
      list.push(pt.mean_ug_m3);
      histByDate.set(dkey, list);
    }
    const histRows = Array.from(histByDate.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .slice(-10)
      .map(([d, vals]) => ({
        label: new Date(`${d}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }),
        observed: Number((vals.reduce((acc, v) => acc + v, 0) / vals.length).toFixed(2)),
        predicted: null as number | null,
        bandBase: null as number | null,
        bandWidth: null as number | null,
        lower: null as number | null,
        upper: null as number | null,
      }));

    const fcstRows = (forecast?.daily_forecasts || []).map((d) => ({
      label: `D+${d.horizon_days} (${new Date(`${d.valid_date}T00:00:00Z`).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
      })})`,
      observed: null as number | null,
      predicted: d.predicted_concentration,
      bandBase: d.lower_bound,
      bandWidth: Number(Math.max(0, d.upper_bound - d.lower_bound).toFixed(2)),
      lower: d.lower_bound,
      upper: d.upper_bound,
    }));

    return [...histRows, ...fcstRows];
  }, [history, forecast]);

  const isAvailable = forecast?.status === 'available' && (forecast.daily_forecasts?.length || 0) > 0;
  const currentAqi = forecast?.current_aqi;

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">10-Day AQI Forecast Intelligence</h1>
            {forecast?.is_demonstration_data && <StatusPill status="demo" label="Synthetic Demo Data" />}
          </div>
          <p className="mt-1 text-xs text-muted">
            Validated direct multi-horizon forecasting (Days 1–10) with conformal 80% prediction intervals, CPCB NAQI
            sufficiency checks, and rolling-origin backtesting.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select forecast city"
            value={selectedCityId}
            onChange={(e) => {
              setSelectedCityId(Number(e.target.value));
              setSelectedDay(null);
            }}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink"
          >
            {cities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.state})
              </option>
            ))}
          </select>

          <select
            aria-label="Select forecast pollutant"
            value={pollutant}
            onChange={(e) => {
              setPollutant(e.target.value);
              setSelectedDay(null);
            }}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink"
          >
            {POLLUTANT_OPTIONS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <div className="inline-flex max-w-full overflow-x-auto rounded-md border border-border bg-surface-subtle p-0.5 text-xs">
            {HORIZON_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setHorizon(opt.value)}
                className={`whitespace-nowrap rounded px-2 py-1 font-medium transition-colors ${
                  horizon === opt.value ? 'bg-accent text-white' : 'text-muted hover:text-ink'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {canTrain && (
            <Button
              size="sm"
              variant="secondary"
              disabled={trainMutation.isPending}
              onClick={() => trainMutation.mutate()}
            >
              <Play className="h-3.5 w-3.5" />
              {trainMutation.isPending ? 'Training 10-Day Suite...' : 'Train / Refresh Models'}
            </Button>
          )}
        </div>
      </div>

      {trainError && (
        <Card className="border-red-200 bg-red-50/70 p-3 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200">
          <strong>Training Notice:</strong> {trainError}
        </Card>
      )}

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
          <SkeletonBlock className="h-28" />
        </div>
      ) : isError ? (
        <EmptyState
          title="Unable to load 10-day forecast data"
          description={error instanceof ApiError ? error.message : 'Backend forecast service returned an error.'}
          icon={<AlertTriangle className="h-4 w-4 text-red-600" />}
        />
      ) : !isAvailable ? (
        <EmptyState
          title={`No trained 10-day forecast model for ${forecast?.city_name || 'selected city'} (${pollutant})`}
          description={
            forecast?.message ||
            'GeoSense AI never substitutes hardcoded or synthetic forecasts when validated model artifacts are absent. Train the 10-day multi-horizon suite below using persisted historical observations.'
          }
          icon={<TrendingUp className="h-4 w-4" />}
          action={
            canTrain ? (
              <Button size="sm" disabled={trainMutation.isPending} onClick={() => trainMutation.mutate()}>
                <Play className="h-3.5 w-3.5" />
                {trainMutation.isPending ? 'Training Models...' : 'Train 10-Day Forecast Models Now'}
              </Button>
            ) : (
              <p className="text-xs text-muted">Sign in as Researcher, Analyst, or Administrator to train models.</p>
            )
          }
        />
      ) : (
        <>
          {/* CPCB AQI Sufficiency Notice when overall AQI is not calculable */}
          {!forecast.aqi_supported && forecast.aqi_unavailable_reason && (
            <Card className="border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200 flex items-start gap-2.5">
              <Info className="h-4 w-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">Overall Indian AQI Unavailable (CPCB Data Sufficiency Guardrail)</p>
                <p className="mt-0.5">{forecast.aqi_unavailable_reason}</p>
              </div>
            </Card>
          )}

          {/* Top KPI Row */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Current Measured AQI (CPCB)"
              value={currentAqi?.aqi_available && currentAqi.overall_aqi !== null ? String(Math.round(currentAqi.overall_aqi)) : 'N/A'}
              unit={currentAqi?.aqi_available ? currentAqi.category || '' : 'Sub-index only'}
              sublabel={
                currentAqi?.aqi_available
                  ? `Dominant: ${currentAqi.dominant_pollutant} · Latest obs: ${
                      currentAqi.latest_observed_at ? new Date(currentAqi.latest_observed_at).toLocaleString() : '—'
                    }`
                  : `Available: ${(currentAqi?.available_pollutants || []).join(', ') || 'none'}`
              }
              badge={
                <span className={`inline-flex rounded-md border px-2 py-0.5 text-[11px] font-medium ${aqiBadgeTone(currentAqi?.category)}`}>
                  {currentAqi?.category || 'Measured'}
                </span>
              }
            />

            <StatCard
              label="Predicted Peak Pollution Day"
              value={
                forecast.summary?.highest_pollution_day
                  ? forecast.summary.highest_pollution_day.aqi !== null
                    ? `AQI ${Math.round(forecast.summary.highest_pollution_day.aqi)}`
                    : `${forecast.summary.highest_pollution_day.predicted_concentration} ${forecast.summary.highest_pollution_day.unit}`
                  : '—'
              }
              sublabel={
                forecast.summary?.highest_pollution_day
                  ? `${forecast.summary.highest_pollution_day.valid_date} (Day +${forecast.summary.highest_pollution_day.horizon_days}) · ${
                      forecast.summary.highest_pollution_day.aqi_category || pollutant
                    }`
                  : 'Unavailable'
              }
              badge={
                <span
                  className={`inline-flex rounded-md border px-2 py-0.5 text-[11px] font-medium ${aqiBadgeTone(
                    forecast.summary?.highest_pollution_day?.aqi_category
                  )}`}
                >
                  Peak Risk
                </span>
              }
            />

            <StatCard
              label="Predicted Lowest Pollution Day"
              value={
                forecast.summary?.lowest_pollution_day
                  ? forecast.summary.lowest_pollution_day.aqi !== null
                    ? `AQI ${Math.round(forecast.summary.lowest_pollution_day.aqi)}`
                    : `${forecast.summary.lowest_pollution_day.predicted_concentration} ${forecast.summary.lowest_pollution_day.unit}`
                  : '—'
              }
              sublabel={
                forecast.summary?.lowest_pollution_day
                  ? `${forecast.summary.lowest_pollution_day.valid_date} (Day +${forecast.summary.lowest_pollution_day.horizon_days}) · Lower expected exposure`
                  : 'Unavailable'
              }
              badge={<StatusPill status="available" label="Lowest" />}
            />

            <StatCard
              label="10-Day Trend & Validation"
              value={forecast.summary?.trend_direction ? forecast.summary.trend_direction.toUpperCase() : '—'}
              unit={
                forecast.summary
                  ? `${forecast.summary.trend_delta_pct >= 0 ? '+' : ''}${forecast.summary.trend_delta_pct}%`
                  : ''
              }
              sublabel={
                forecast.validation_metrics
                  ? `Backtest MAE ${forecast.validation_metrics.mean_mae ?? '—'} · 80% Cov ${
                      forecast.validation_metrics.mean_interval_coverage_80pct !== null
                        ? `${Math.round((forecast.validation_metrics.mean_interval_coverage_80pct || 0) * 100)}%`
                        : '—'
                    }`
                  : 'Validation summary unavailable'
              }
              badge={
                forecast.summary?.trend_direction === 'decreasing' ? (
                  <TrendingDown className="h-4 w-4 text-emerald-700" />
                ) : (
                  <TrendingUp className="h-4 w-4 text-amber-700" />
                )
              }
            />
          </div>

          {/* Forecast Provenance & High-Risk Alert Strip */}
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="p-4 lg:col-span-2">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-display text-sm font-semibold text-ink">
                    Historical Measured vs. Direct {horizon.toUpperCase()} {pollutant} Forecast (80% Conformal Uncertainty Band)
                  </h2>
                  <p className="text-xs text-muted">
                    Model <code className="font-mono">{forecast.model_version}</code> ({forecast.model_type}) · Issued{' '}
                    {forecast.issued_at ? new Date(forecast.issued_at).toLocaleString() : '—'} · Source: {forecast.data_source}
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  <StatusPill status="ready" label="Measured History" />
                  <StatusPill status="running" label="Forecast ±80% Band" />
                </div>
              </div>

              <div className="h-64 sm:h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={combinedSeries} margin={{ top: 10, right: 16, left: -8, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: 'var(--color-muted)' }} minTickGap={18} />
                    <YAxis tick={{ fontSize: 11, fill: 'var(--color-muted)' }} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="bandBase"
                      stackId="band"
                      stroke="none"
                      fill="transparent"
                      name="Lower 80% Bound"
                    />
                    <Area
                      type="monotone"
                      dataKey="bandWidth"
                      stackId="band"
                      stroke="none"
                      fill="#0F766E"
                      fillOpacity={0.18}
                      name="80% Uncertainty Width"
                    />
                    <Line
                      type="monotone"
                      dataKey="observed"
                      stroke="#142820"
                      strokeWidth={2.2}
                      dot={{ r: 2.5 }}
                      name={`Measured ${pollutant}`}
                    />
                    <Line
                      type="monotone"
                      dataKey="predicted"
                      stroke="#0F766E"
                      strokeWidth={2.5}
                      strokeDasharray="6 3"
                      dot={{ r: 3 }}
                      name={`Forecast ${pollutant}`}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <p className="mt-2 text-[11px] text-muted">{forecast.validation_metrics?.uncertainty_notice}</p>
            </Card>

            {/* Pollutant Contributions & High-Risk Periods */}
            <div className="space-y-4">
              <Card className="p-4">
                <h3 className="font-display text-sm font-semibold text-ink mb-2">
                  Pollutant Contribution (Mean Forecast Sub-Index)
                </h3>
                {forecast.pollutant_contributions.length > 0 ? (
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={forecast.pollutant_contributions} layout="vertical" margin={{ left: 8, right: 16 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                        <XAxis type="number" domain={[0, 500]} tick={{ fontSize: 10 }} />
                        <YAxis dataKey="pollutant" type="category" tick={{ fontSize: 11 }} width={48} />
                        <Tooltip />
                        <Bar dataKey="mean_sub_index" fill="#176B50" radius={[0, 4, 4, 0]} name="CPCB Sub-Index" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="text-xs text-muted">Train additional pollutants to compare CPCB sub-index contributions.</p>
                )}
              </Card>

              <Card className="p-4">
                <h3 className="font-display text-sm font-semibold text-ink mb-2 flex items-center gap-1.5">
                  <ShieldAlert className="h-4 w-4 text-amber-700" /> High-Risk Forecast Periods ({forecast.high_risk_periods.length})
                </h3>
                {forecast.high_risk_periods.length === 0 ? (
                  <p className="text-xs text-muted">
                    No Poor/Very Poor/Severe periods (AQI ≥ 201) predicted within the selected {horizon} horizon.
                  </p>
                ) : (
                  <div className="space-y-2 max-h-36 overflow-y-auto pr-1">
                    {forecast.high_risk_periods.map((hr) => (
                      <div key={hr.valid_date} className="rounded-md border border-border bg-surface-subtle/60 p-2 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-medium text-ink">
                            {hr.valid_date} (Day +{hr.horizon_days})
                          </span>
                          <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${aqiBadgeTone(hr.aqi_category)}`}>
                            {hr.aqi_category}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11px] text-muted">{hr.reason}</p>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          </div>

          {/* 10 Daily Forecast Cards */}
          <div>
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
                <Calendar className="h-4 w-4 text-accent shrink-0" /> Daily Forecast Outlook (Click any day for interpretation)
              </h2>
              <span className="text-[11px] text-muted">
                Model Confidence: {forecast.summary?.confidence_label || 'Validated'}
              </span>
            </div>

            <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
              {forecast.daily_forecasts.map((day) => {
                const isSelected = activeDay?.valid_date === day.valid_date;
                const temp = day.weather?.temperature;
                const wind = day.weather?.wind_speed;
                return (
                  <button
                    key={day.valid_date}
                    type="button"
                    onClick={() => setSelectedDay(day)}
                    className={`text-left rounded-lg border p-3.5 transition-all bg-surface hover:border-accent ${
                      isSelected ? 'border-accent ring-2 ring-accent/25' : 'border-border'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-xs font-semibold text-ink">
                        Day +{day.horizon_days}
                      </span>
                      <span className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${aqiBadgeTone(day.aqi_category)}`}>
                        {day.aqi_category || `Sub ${Math.round(day.pollutant_sub_index || 0)}`}
                      </span>
                    </div>
                    <p className="text-[11px] text-muted mt-0.5">{day.valid_date}</p>

                    <div className="mt-2.5 flex items-baseline justify-between">
                      <div>
                        <p className="font-display text-xl font-semibold text-ink tabular-nums">
                          {day.aqi !== null ? Math.round(day.aqi) : day.predicted_concentration}
                        </p>
                        <p className="text-[10px] text-muted">
                          {day.aqi !== null ? 'Predicted CPCB AQI' : `${day.pollutant} (${day.unit})`}
                        </p>
                      </div>
                      <div className="text-right text-[11px] text-muted tabular-nums">
                        <p className="font-medium text-ink">
                          {day.predicted_concentration} {day.unit}
                        </p>
                        <p className="text-[10px]">
                          [{day.lower_bound}–{day.upper_bound}]
                        </p>
                      </div>
                    </div>

                    <div className="mt-2.5 flex items-center justify-between border-t border-border/70 pt-2 text-[11px] text-muted">
                      <span className="inline-flex items-center gap-1">
                        <Thermometer className="h-3 w-3" /> {temp !== undefined && temp !== null ? `${temp}°C` : '—'}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Wind className="h-3 w-3" /> {wind !== undefined && wind !== null ? `${wind} m/s` : '—'}
                      </span>
                    </div>
                    <p className="mt-2 line-clamp-2 text-[11px] text-muted leading-snug">{day.precaution}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Selected Day Detailed Interpretation */}
          {activeDay && (
            <Card className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-3">
                <div>
                  <h3 className="font-display text-sm font-semibold text-ink">
                    Detailed Day Interpretation — {activeDay.valid_date} (Horizon: Day +{activeDay.horizon_days} / +{activeDay.horizon_hours}h)
                  </h3>
                  <p className="text-xs text-muted mt-0.5">
                    Uncertainty Level: <strong className="uppercase">{activeDay.uncertainty_level}</strong> (±
                    {activeDay.uncertainty_halfwidth} {activeDay.unit}, 80% conformal interval [{activeDay.lower_bound} –{' '}
                    {activeDay.upper_bound} {activeDay.unit}])
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Link to="/app/health">
                    <Button size="sm" variant="secondary">
                      Personal Exposure Guidance
                    </Button>
                  </Link>
                  <Link to="/app/ai-reports">
                    <Button size="sm">Generate AI Report</Button>
                  </Link>
                </div>
              </div>

              <div className="mt-3 grid gap-4 md:grid-cols-3">
                <div className="space-y-2 text-xs">
                  <p className="font-semibold text-ink">Pollutant Forecast Breakdown</p>
                  {Object.entries(activeDay.pollutant_breakdown || {}).map(([p, vals]) => (
                    <div key={p} className="flex items-center justify-between rounded bg-surface-subtle px-2.5 py-1.5 tabular-nums">
                      <span className="font-medium text-ink">{p}</span>
                      <span className="text-muted">
                        {vals.concentration} {vals.unit}{' '}
                        {vals.sub_index !== null ? `(Sub-index ${vals.sub_index})` : ''}
                      </span>
                    </div>
                  ))}
                  {activeDay.dominant_pollutant && (
                    <p className="text-[11px] text-muted">
                      Dominant AQI driver: <strong className="text-ink">{activeDay.dominant_pollutant}</strong>
                    </p>
                  )}
                </div>

                <div className="space-y-2 text-xs">
                  <p className="font-semibold text-ink flex items-center gap-1.5">
                    <Compass className="h-3.5 w-3.5 text-accent" /> Forecast Meteorological Context
                  </p>
                  <div className="grid grid-cols-2 gap-2 tabular-nums">
                    <div className="rounded bg-surface-subtle p-2">
                      <span className="text-[10px] text-muted">Temperature</span>
                      <p className="font-semibold text-ink">{String(activeDay.weather?.temperature ?? '—')} °C</p>
                    </div>
                    <div className="rounded bg-surface-subtle p-2">
                      <span className="text-[10px] text-muted">Humidity</span>
                      <p className="font-semibold text-ink">{String(activeDay.weather?.humidity ?? '—')} %</p>
                    </div>
                    <div className="rounded bg-surface-subtle p-2">
                      <span className="text-[10px] text-muted">Wind Speed</span>
                      <p className="font-semibold text-ink">{String(activeDay.weather?.wind_speed ?? '—')} m/s</p>
                    </div>
                    <div className="rounded bg-surface-subtle p-2">
                      <span className="text-[10px] text-muted">Boundary Layer</span>
                      <p className="font-semibold text-ink">
                        {String(activeDay.weather?.boundary_layer_height ?? '—')} m
                      </p>
                    </div>
                  </div>
                  <p className="text-[11px] text-muted flex items-center gap-1">
                    <CloudRain className="h-3 w-3" /> Precipitation: {String(activeDay.weather?.precipitation ?? 0)} mm ·
                    Pressure: {String(activeDay.weather?.pressure ?? '—')} hPa
                  </p>
                </div>

                <div className="space-y-2 text-xs">
                  <p className="font-semibold text-ink">Informational Exposure Guidance</p>
                  <p className="rounded-md border border-border bg-surface-subtle/60 p-2.5 text-xs text-ink leading-relaxed">
                    {activeDay.precaution}
                  </p>
                  <p className="text-[11px] text-muted">
                    {activeDay.has_hourly_weather
                      ? `Hourly meteorological profile available (${activeDay.hourly_weather.length} hourly steps).`
                      : 'Hourly pollutant observations are not inferred from daily averages.'}
                  </p>
                </div>
              </div>
            </Card>
          )}

          {/* Model Comparison & Methodology */}
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h3 className="font-display text-sm font-semibold text-ink">
                  Rolling-Origin Backtesting Model Comparison ({pollutant})
                </h3>
                <p className="text-xs text-muted">
                  {forecast.validation_metrics?.methodology} · Version {metricsData?.model_version || forecast.model_version}
                </p>
              </div>
              <StatusPill status="validated" label="Strictly Causal Features" />
            </div>

            {metricsData?.by_model && metricsData.by_model.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-border text-muted">
                    <tr>
                      <th className="py-2 pr-3">Model Family</th>
                      <th className="py-2 px-3">Mean MAE</th>
                      <th className="py-2 px-3">Mean RMSE</th>
                      <th className="py-2 px-3">Mean R²</th>
                      <th className="py-2 px-3">Mean Bias (MBE)</th>
                      <th className="py-2 px-3">80% Coverage</th>
                      <th className="py-2 pl-3">Selected Horizons</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border tabular-nums">
                    {metricsData.by_model.map((m) => (
                      <tr key={m.model_type}>
                        <td className="py-2 pr-3 font-medium text-ink capitalize">{m.model_type.replace(/_/g, ' ')}</td>
                        <td className="py-2 px-3">{m.mean_mae}</td>
                        <td className="py-2 px-3">{m.mean_rmse}</td>
                        <td className="py-2 px-3">{m.mean_r2}</td>
                        <td className="py-2 px-3">{m.mean_mbe}</td>
                        <td className="py-2 px-3">{Math.round(m.mean_interval_coverage * 100)}%</td>
                        <td className="py-2 pl-3">{m.selected_horizons_count} / {m.horizons_evaluated}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-muted">Model comparison metrics will populate once training completes.</p>
            )}
          </Card>
        </>
      )}
    </div>
  );
};
