import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowUpRight, Bell, Clock, Cpu, Database } from 'lucide-react';

import { MapCanvas } from '@/components/MapCanvas';
import { Button, Card, EmptyState, SkeletonBlock, StatCard, StatusPill } from '@/components/ui/Primitives';
import { api, resolveTileUrl } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const OverviewDashboardPage: React.FC = () => {
  const { selectedCityId, pollutant } = useAppStore();

  const { data: cities = [] } = useQuery({ queryKey: ['cities'], queryFn: api.listCities });
  const activeCity = cities.find((c) => c.id === selectedCityId) || null;

  const { data: summary, isLoading: loadingSummary, error: summaryError } = useQuery({
    queryKey: ['summary', selectedCityId, pollutant],
    queryFn: () => api.getAirQualitySummary(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const { data: history } = useQuery({
    queryKey: ['history', selectedCityId, pollutant],
    queryFn: () => api.getAirQualityHistory(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const { data: stations = [] } = useQuery({
    queryKey: ['stations', selectedCityId, pollutant],
    queryFn: () => api.listStations(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const { data: hotspots = [] } = useQuery({
    queryKey: ['hotspots', selectedCityId],
    queryFn: () => api.listHotspots(selectedCityId),
    enabled: Boolean(selectedCityId),
  });

  const { data: predictions = [] } = useQuery({
    queryKey: ['predictions', selectedCityId, 'downscaling'],
    queryFn: () => api.listPredictions(selectedCityId, 'downscaling'),
    enabled: Boolean(selectedCityId),
  });

  const { data: dataSources } = useQuery({
    queryKey: ['data-sources'],
    queryFn: api.getDataSources,
  });

  const { data: alertHistory = [] } = useQuery({
    queryKey: ['alert-history'],
    queryFn: api.listAlertHistory,
    retry: false,
  });

  const latestPred = predictions[0] || null;
  const chartData = (history?.points || []).map((pt) => ({
    label: new Date(pt.timestamp).toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit' }),
    mean: pt.mean_ug_m3,
    max: pt.max_ug_m3,
    min: pt.min_ug_m3,
  }));

  if (loadingSummary) {
    return (
      <div className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <SkeletonBlock key={i} className="h-28" />
          ))}
        </div>
        <SkeletonBlock className="h-80" />
      </div>
    );
  }

  if (summaryError) {
    return (
      <EmptyState
        title="Backend API unreachable"
        description={`Could not fetch air quality summary: ${(summaryError as Error).message}. Start the FastAPI server and verify VITE_API_BASE_URL.`}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">
            {summary?.city_name || activeCity?.name || 'Regional'} Environmental Overview
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" />
              {summary?.freshness_label || 'Awaiting observations'}
            </span>
            <span>·</span>
            <StatusPill
              status={summary?.is_demonstration_data ? 'synthetic_demo' : summary?.data_status || 'no_data'}
              label={summary?.is_demonstration_data ? 'Synthetic Demo Data' : summary?.data_provenance}
            />
            <StatusPill
              status={summary?.model_availability || 'model_not_trained'}
              label={
                summary?.active_model_version
                  ? `Model ${summary.active_model_version}`
                  : 'Model not trained'
              }
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/app/downscaling">
            <Button variant="secondary" size="sm">
              Downscaling Lab <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
          <Link to="/app/explorer">
            <Button size="sm">
              Open GIS Explorer <ArrowUpRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label={`Observed Surface ${pollutant} (Mean)`}
          value={summary?.observed_mean_ug_m3 != null ? summary.observed_mean_ug_m3.toFixed(1) : '—'}
          unit="µg/m³"
          sublabel={
            summary?.observed_max_ug_m3 != null
              ? `Range ${summary.observed_min_ug_m3} – ${summary.observed_max_ug_m3} µg/m³`
              : 'No ground observations for selected window'
          }
          badge={<StatusPill status={summary?.data_status || 'no_data'} />}
        />
        <StatCard
          label="AI Downscaled Ground Estimate"
          value={summary?.estimated_ground_mean_ug_m3 != null ? summary.estimated_ground_mean_ug_m3.toFixed(1) : '—'}
          unit="µg/m³"
          sublabel={
            latestPred
              ? `${latestPred.grid_resolution} m grid · ${latestPred.model_version || 'trained model'}`
              : 'Run Downscaling Lab to generate 500 m estimate'
          }
          badge={
            <StatusPill
              status={summary?.estimated_ground_mean_ug_m3 != null ? 'available' : 'model_not_trained'}
              label={summary?.estimated_ground_mean_ug_m3 != null ? 'Estimated' : 'Pending'}
            />
          }
        />
        <StatCard
          label="Satellite Tropospheric NO₂"
          value={
            summary?.latest_satellite_column_mol_m2 != null
              ? (summary.latest_satellite_column_mol_m2 * 1e6).toFixed(1)
              : '—'
          }
          unit="µmol/m²"
          sublabel="Column density (distinct physical unit from surface µg/m³)"
          badge={<StatusPill status={summary?.latest_satellite_column_mol_m2 != null ? 'available' : 'no_data'} />}
        />
        <StatCard
          label="Stations & Elevated Hotspots"
          value={`${summary?.active_station_count ?? 0} / ${summary?.high_pollution_area_count ?? 0}`}
          sublabel={`${summary?.monitoring_station_count ?? 0} registered stations · ${summary?.high_pollution_area_count ?? 0} detected hotspot clusters`}
          badge={
            summary?.forecast_available && summary.forecast_24h_mean_ug_m3 != null ? (
              <StatusPill status="available" label={`24h: ${summary.forecast_24h_mean_ug_m3} µg/m³`} />
            ) : (
              <StatusPill status="model_not_trained" label="No forecast" />
            )
          }
        />
      </div>

      {/* Map + Trend Chart */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="p-4 lg:col-span-7 min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-sm font-semibold text-ink">
                Spatial Pollution Map — {activeCity?.name || 'Region'}
              </h2>
              <p className="text-xs text-muted">
                Monitoring stations, detected hotspots{latestPred ? `, and ${latestPred.grid_resolution} m AI grid` : ''}
              </p>
            </div>
            <Link to="/app/explorer" className="text-xs font-medium text-accent hover:underline">
              Full workspace
            </Link>
          </div>
          <MapCanvas
            city={activeCity}
            stations={stations}
            hotspots={hotspots}
            rasterTileUrl={latestPred?.tile_url_template ? resolveTileUrl(latestPred.tile_url_template) : null}
            heightClass="h-[260px] sm:h-[320px] lg:h-[340px]"
          />
        </Card>

        <Card className="p-4 lg:col-span-5 flex flex-col min-w-0">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-sm font-semibold text-ink">
                Historical Surface {pollutant} Trend
              </h2>
              <p className="text-xs text-muted">Station-aggregated mean & peak (µg/m³)</p>
            </div>
            <Link to="/app/forecasting" className="text-xs font-medium text-accent hover:underline">
              10-day forecast
            </Link>
          </div>
          {chartData.length > 0 ? (
            <div className="h-[260px] sm:h-[320px] lg:h-[340px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: 'var(--color-muted)' }} minTickGap={28} />
                  <YAxis tick={{ fontSize: 11, fill: 'var(--color-muted)' }} unit=" µg" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--color-surface)',
                      borderColor: 'var(--color-border)',
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Area type="monotone" dataKey="max" stroke="#D97706" fill="#FEF3C7" fillOpacity={0.35} name="Peak µg/m³" />
                  <Area type="monotone" dataKey="mean" stroke="#176B50" fill="#176B50" fillOpacity={0.18} strokeWidth={2} name="Mean µg/m³" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              title="No historical observations"
              description="Import CPCB CSV observations or run sample data seeding to populate time-series trends."
            />
          )}
        </Card>
      </div>

      {/* Bottom Status Grid: Alerts, Data Sources, Model Readiness */}
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
              <Bell className="h-4 w-4 text-accent" /> Recent Alerts
            </h3>
            <Link to="/app/reports" className="text-xs text-accent hover:underline">
              Configure
            </Link>
          </div>
          {alertHistory.length > 0 ? (
            <ul className="divide-y divide-border text-xs">
              {alertHistory.slice(0, 4).map((ev) => (
                <li key={ev.id} className="py-2 flex items-center justify-between">
                  <div>
                    <p className="font-medium text-ink">
                      {ev.city_name} · {ev.pollutant} exceeded {ev.threshold} µg/m³
                    </p>
                    <p className="text-muted">{new Date(ev.triggered_at).toLocaleString()}</p>
                  </div>
                  <span className="font-mono font-semibold text-red-700 tabular-nums">
                    {ev.observed_value.toFixed(1)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-muted">No alert events triggered yet for your account.</p>
          )}
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
              <Database className="h-4 w-4 text-accent" /> Data Source Status
            </h3>
            <Link to="/app/admin" className="text-xs text-accent hover:underline">
              Details
            </Link>
          </div>
          <ul className="space-y-2 text-xs">
            {(dataSources?.items || []).slice(0, 5).map((ds) => (
              <li key={ds.id} className="flex items-center justify-between gap-2">
                <span className="truncate text-ink">{ds.dataset_name}</span>
                <StatusPill status={ds.status} />
              </li>
            ))}
          </ul>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
              <Cpu className="h-4 w-4 text-accent" /> Model & Forecast Readiness
            </h3>
            <Link to="/app/research" className="text-xs text-accent hover:underline">
              Model card
            </Link>
          </div>
          <div className="space-y-2 text-xs text-muted">
            <div className="flex items-center justify-between">
              <span>Downscaling Model</span>
              <StatusPill status={summary?.model_availability || 'model_not_trained'} />
            </div>
            <div className="flex items-center justify-between">
              <span>24h–72h Forecaster</span>
              <StatusPill status={summary?.forecast_available ? 'available' : 'model_not_trained'} />
            </div>
            {(summary?.notes || []).map((note, idx) => (
              <p key={idx} className="mt-2 rounded bg-surface-subtle p-2 text-[11px] leading-relaxed">
                {note}
              </p>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
};
