import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { AlertCircle, Download, Layers, Play, RefreshCw } from 'lucide-react';

import { MapCanvas } from '@/components/MapCanvas';
import { Button, Card, EmptyState, StatusPill } from '@/components/ui/Primitives';
import { API_BASE_URL, ApiError, api, resolveTileUrl } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { ProcessingJob } from '@/types/api';

export const DownscalingLabPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant } = useAppStore();

  const [selectedModelId, setSelectedModelId] = useState<number | ''>('');
  const [gridResolution, setGridResolution] = useState<500 | 100>(500);
  const [showUncertainty, setShowUncertainty] = useState(false);
  const [swipePct, setSwipePct] = useState(50);
  const [viewMode, setViewMode] = useState<'synchronized' | 'swipe'>('synchronized');
  const [syncView, setSyncView] = useState<{ center: [number, number]; zoom: number } | null>(null);
  const [activeJob, setActiveJob] = useState<ProcessingJob | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: cities = [] } = useQuery({ queryKey: ['cities'], queryFn: api.listCities });
  const activeCity = cities.find((c) => c.id === selectedCityId) || null;

  const { data: models = [] } = useQuery({ queryKey: ['models'], queryFn: api.listModels });
  const downscalingModels = models.filter((m) => m.model_type !== 'forecast_lightgbm');

  const { data: predictions = [] } = useQuery({
    queryKey: ['predictions', selectedCityId, 'downscaling'],
    queryFn: () => api.listPredictions(selectedCityId, 'downscaling'),
  });

  const { data: satAssets = [] } = useQuery({
    queryKey: ['sat-assets', selectedCityId, pollutant],
    queryFn: () => api.listSatelliteAssets(selectedCityId, pollutant),
  });

  const { data: stations = [] } = useQuery({
    queryKey: ['stations', selectedCityId, pollutant],
    queryFn: () => api.listStations(selectedCityId, pollutant),
  });

  const latestPred = predictions[0] || null;
  const latestSat = satAssets[0] || null;
  const activeModel =
    downscalingModels.find((m) => m.id === (selectedModelId || latestPred?.model_id)) ||
    downscalingModels[0] ||
    null;

  const { data: explanations } = useQuery({
    queryKey: ['explanations', activeModel?.id],
    queryFn: () => api.getModelExplanations(activeModel!.id),
    enabled: Boolean(activeModel?.id),
  });

  // Poll job progress cleanly and always stop on terminal state (completed/failed/cancelled)
  useEffect(() => {
    if (!activeJob || ['completed', 'failed', 'cancelled'].includes(activeJob.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const updated = await api.getJob(activeJob.id);
        setActiveJob(updated);
        if (['completed', 'failed', 'cancelled'].includes(updated.status)) {
          window.clearInterval(timer);
          queryClient.invalidateQueries({ queryKey: ['predictions'] });
          queryClient.invalidateQueries({ queryKey: ['hotspots'] });
          queryClient.invalidateQueries({ queryKey: ['summary'] });
          queryClient.invalidateQueries({ queryKey: ['models'] });
        }
      } catch {
        window.clearInterval(timer);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [activeJob, queryClient]);

  const startDownscaling = useMutation({
    mutationFn: () =>
      api.startDownscalingJob({
        city_id: selectedCityId,
        pollutant,
        model_id: selectedModelId ? Number(selectedModelId) : undefined,
        grid_resolution: gridResolution,
      }),
    onSuccess: (job) => {
      setErrorMsg(null);
      setActiveJob(job);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : 'Failed to start downscaling job.'),
  });

  const trainSuite = useMutation({
    mutationFn: () => api.startTrainingJob({ city_id: selectedCityId, pollutant, include_forecasting: true }),
    onSuccess: (job) => {
      setErrorMsg(null);
      setActiveJob(job);
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : 'Failed to trigger training job.'),
  });

  const coarseTileUrl = latestSat
    ? resolveTileUrl(`/api/v1/satellite/assets/${latestSat.id}/tiles/{z}/{x}/{y}`)
    : null;
  const fineTileUrl = latestPred?.tile_url_template
    ? resolveTileUrl(
        showUncertainty ? `${latestPred.tile_url_template}?layer=uncertainty` : latestPred.tile_url_template
      )
    : null;

  const shapChart = (explanations?.global_feature_importance || []).slice(0, 8).map((item) => ({
    feature: item.feature.replace(/_/g, ' '),
    importance: item.mean_abs_shap,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">Downscaling Laboratory</h1>
          <p className="mt-1 text-xs text-muted max-w-2xl">
            Compare coarse Sentinel-5P tropospheric NO₂ column density (mol/m²) against AI-estimated
            surface NO₂ concentration (µg/m³) on a metric downscaling grid.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => trainSuite.mutate()}
            disabled={trainSuite.isPending}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${trainSuite.isPending ? 'animate-spin' : ''}`} />
            Train Models
          </Button>
          {latestPred && (
            <a
              href={`${API_BASE_URL}/predictions/${latestPred.id}/download?layer=${showUncertainty ? 'uncertainty' : 'prediction'}`}
              target="_blank"
              rel="noreferrer"
            >
              <Button variant="secondary" size="sm">
                <Download className="h-3.5 w-3.5" /> Download Raster (.tif)
              </Button>
            </a>
          )}
        </div>
      </div>

      {/* Controls Bar */}
      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-12 items-end">
          <div className="sm:col-span-2 lg:col-span-4">
            <label htmlFor="lab-model" className="block text-xs font-medium text-ink mb-1">
              Downscaling Model
            </label>
            <select
              id="lab-model"
              value={selectedModelId}
              onChange={(e) => setSelectedModelId(e.target.value ? Number(e.target.value) : '')}
              className="h-9 w-full rounded-md border border-border bg-surface px-3 text-xs text-ink"
            >
              <option value="">Latest Best Trained Model</option>
              {downscalingModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.model_name} · {m.version} (R²: {m.evaluation_metrics?.r2 ?? '—'})
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label htmlFor="lab-grid" className="block text-xs font-medium text-ink mb-1">
              Prediction Grid
            </label>
            <select
              id="lab-grid"
              value={gridResolution}
              onChange={(e) => setGridResolution(Number(e.target.value) as 500 | 100)}
              className="h-9 w-full rounded-md border border-border bg-surface px-3 text-xs text-ink"
            >
              <option value={500}>500 m (Primary)</option>
              <option value={100}>100 m (Experimental)</option>
            </select>
          </div>

          <div className="lg:col-span-3 flex flex-wrap items-center gap-2">
            <Button
              variant={viewMode === 'synchronized' ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setViewMode('synchronized')}
            >
              Synced Split
            </Button>
            <Button
              variant={viewMode === 'swipe' ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setViewMode('swipe')}
            >
              Swipe Slider
            </Button>
          </div>

          <div className="sm:col-span-2 lg:col-span-3 flex flex-wrap items-center justify-between sm:justify-end gap-2">
            <label className="flex items-center gap-1.5 text-xs text-muted cursor-pointer mr-2">
              <input
                type="checkbox"
                checked={showUncertainty}
                onChange={(e) => setShowUncertainty(e.target.checked)}
                className="accent-[#176B50]"
              />
              Uncertainty
            </label>
            <Button onClick={() => startDownscaling.mutate()} disabled={startDownscaling.isPending}>
              <Play className="h-3.5 w-3.5" /> Run Downscaling
            </Button>
          </div>
        </div>

        {/* Job Progress & Error Feedback */}
        {activeJob && (
          <div className="mt-4 rounded-md border border-border bg-surface-subtle/60 p-3 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-medium text-ink">
                Job #{activeJob.id} ({activeJob.job_type})
              </span>
              <StatusPill status={activeJob.status} />
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-border">
              <div
                className={`h-full transition-all ${
                  activeJob.status === 'failed' ? 'bg-red-600' : 'bg-accent'
                }`}
                style={{ width: `${activeJob.progress}%` }}
              />
            </div>
            {activeJob.error_message && (
              <p className="mt-2 flex items-center gap-1.5 text-red-700">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                {activeJob.error_message}
              </p>
            )}
          </div>
        )}

        {errorMsg && (
          <p className="mt-3 text-xs text-red-700 flex items-center gap-1.5">
            <AlertCircle className="h-3.5 w-3.5" /> {errorMsg}
          </p>
        )}
      </Card>

      {/* Physical Unit Separation Notice */}
      <div className="rounded-lg border border-border bg-surface px-4 py-2.5 text-xs text-muted flex flex-wrap items-center justify-between gap-2">
        <span>
          <strong className="text-ink">Physical Unit Distinction:</strong> Left map displays{' '}
          <span className="font-mono text-ink">Sentinel-5P Tropospheric Column Density (mol/m²)</span>. Right map
          displays{' '}
          <span className="font-mono text-accent">
            AI-Estimated Surface NO₂ Concentration (µg/m³, {latestPred?.grid_resolution || gridResolution} m grid)
          </span>
          .
        </span>
        <span>Not equivalent to native fine-resolution satellite imagery.</span>
      </div>

      {/* Synchronized Split OR Swipe Comparison Maps */}
      {viewMode === 'synchronized' ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-3.5 min-w-0">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-1 text-xs">
              <span className="font-semibold text-ink">Original Coarse Satellite Observation</span>
              <span className="font-mono text-muted">mol/m² · ~3.5×5.5 km native</span>
            </div>
            <MapCanvas
              city={activeCity}
              stations={stations}
              rasterTileUrl={coarseTileUrl}
              showHotspots={false}
              syncView={syncView}
              onViewMove={(center, zoom) => setSyncView({ center, zoom })}
              heightClass="h-[280px] sm:h-[360px] lg:h-[400px]"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[11px] text-muted">
              <span>Legend: 40 → 240 µmol/m² (Tropospheric Column)</span>
              <span>{latestSat ? new Date(latestSat.observation_time).toLocaleDateString() : 'No satellite asset'}</span>
            </div>
          </Card>

          <Card className="p-3.5 min-w-0">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-1 text-xs">
              <span className="font-semibold text-ink">
                {showUncertainty ? 'Prediction Uncertainty (80% Half-Width)' : 'AI-Estimated Fine-Grid Surface NO₂'}
              </span>
              <span className="font-mono text-accent">
                µg/m³ · {latestPred ? `${latestPred.grid_resolution} m` : 'Pending inference'}
              </span>
            </div>
            <MapCanvas
              city={activeCity}
              stations={stations}
              rasterTileUrl={fineTileUrl}
              showHotspots={false}
              syncView={syncView}
              onViewMove={(center, zoom) => setSyncView({ center, zoom })}
              heightClass="h-[280px] sm:h-[360px] lg:h-[400px]"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[11px] text-muted">
              <span>
                {showUncertainty
                  ? 'Legend: ±0 → ±30 µg/m³ (Quantile Interval)'
                  : 'Legend: 0 → 110+ µg/m³ (Estimated Ground NO₂)'}
              </span>
              <span>
                {latestPred?.metadata?.mean_ug_m3
                  ? `Mean ${latestPred.metadata.mean_ug_m3} µg/m³ (±${latestPred.metadata.mean_uncertainty_ug_m3})`
                  : 'Run downscaling to generate'}
              </span>
            </div>
          </Card>
        </div>
      ) : (
        <Card className="p-3.5 sm:p-4 space-y-3">
          <div className="relative h-[300px] sm:h-[380px] lg:h-[430px] w-full overflow-hidden rounded-lg border border-border">
            <div className="absolute inset-0">
              <MapCanvas
                city={activeCity}
                stations={stations}
                rasterTileUrl={fineTileUrl}
                showHotspots={false}
                heightClass="h-[300px] sm:h-[380px] lg:h-[430px]"
              />
            </div>
            <div
              className="absolute inset-0 overflow-hidden pointer-events-none"
              style={{ clipPath: `inset(0 ${100 - swipePct}% 0 0)` }}
            >
              <MapCanvas
                city={activeCity}
                stations={[]}
                rasterTileUrl={coarseTileUrl}
                showHotspots={false}
                heightClass="h-[300px] sm:h-[380px] lg:h-[430px]"
              />
            </div>
            <div
              className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-ink"
              style={{ left: `${swipePct}%` }}
            />
          </div>
          <div className="flex flex-wrap sm:flex-nowrap items-center gap-2 sm:gap-3 text-xs">
            <span className="text-muted">Coarse Satellite (mol/m²)</span>
            <input
              type="range"
              min={5}
              max={95}
              value={swipePct}
              onChange={(e) => setSwipePct(Number(e.target.value))}
              className="min-w-[140px] flex-1 accent-[#176B50]"
            />
            <span className="text-accent font-medium">Fine AI Grid (µg/m³)</span>
          </div>
        </Card>
      )}

      {/* Model Validation Metrics & Feature Importance */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="p-4 lg:col-span-5 space-y-3">
          <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
            <Layers className="h-4 w-4 text-accent" /> Active Model Validation Summary
          </h2>
          {activeModel?.evaluation_metrics ? (
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-md bg-surface-subtle p-3">
                <p className="text-muted">Temporal MAE</p>
                <p className="mt-1 font-display text-lg font-semibold text-ink tabular-nums">
                  {activeModel.evaluation_metrics.mae} µg/m³
                </p>
              </div>
              <div className="rounded-md bg-surface-subtle p-3">
                <p className="text-muted">Temporal RMSE</p>
                <p className="mt-1 font-display text-lg font-semibold text-ink tabular-nums">
                  {activeModel.evaluation_metrics.rmse} µg/m³
                </p>
              </div>
              <div className="rounded-md bg-surface-subtle p-3">
                <p className="text-muted">Spatial CV R²</p>
                <p className="mt-1 font-display text-lg font-semibold text-ink tabular-nums">
                  {activeModel.evaluation_metrics.spatial_validation?.r2 ?? '—'}
                </p>
              </div>
              <div className="rounded-md bg-surface-subtle p-3">
                <p className="text-muted">80% Interval Coverage</p>
                <p className="mt-1 font-display text-lg font-semibold text-ink tabular-nums">
                  {activeModel.evaluation_metrics.uncertainty?.empirical_coverage_80pct != null
                    ? `${Math.round(activeModel.evaluation_metrics.uncertainty.empirical_coverage_80pct * 100)}%`
                    : '—'}
                </p>
              </div>
            </div>
          ) : (
            <EmptyState
              title="No trained model registered"
              description="Click 'Train Models' above to run spatial GroupKFold and temporal holdout validation on persisted data."
            />
          )}
        </Card>

        <Card className="p-4 lg:col-span-7">
          <h2 className="font-display text-sm font-semibold text-ink">
            SHAP Global Feature Attribution (Non-Causal)
          </h2>
          <p className="text-xs text-muted mb-3">
            Mean |SHAP| contribution to surface NO₂ predictions (µg/m³)
          </p>
          {shapChart.length > 0 ? (
            <div className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={shapChart} layout="vertical" margin={{ left: 4, right: 12 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                  <XAxis type="number" tick={{ fontSize: 10, fill: 'var(--color-muted)' }} />
                  <YAxis dataKey="feature" type="category" width={110} tick={{ fontSize: 10, fill: 'var(--color-ink)' }} />
                  <Tooltip />
                  <Bar dataKey="importance" fill="#176B50" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyState
              title="Explanations pending"
              description="Select a trained Random Forest, XGBoost, or LightGBM model to inspect SHAP attributions."
            />
          )}
        </Card>
      </div>
    </div>
  );
};
