import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Download, Play } from 'lucide-react';

import { Button, Card, EmptyState, StatCard, StatusPill } from '@/components/ui/Primitives';
import { api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const ResearchPerformancePage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant } = useAppStore();
  const [selectedModelId, setSelectedModelId] = useState<number | null>(null);

  const { data: models = [] } = useQuery({ queryKey: ['models'], queryFn: api.listModels });
  const activeModel = models.find((m) => m.id === selectedModelId) || models[0] || null;

  const trainMutation = useMutation({
    mutationFn: () => api.startTrainingJob({ city_id: selectedCityId, pollutant, include_forecasting: true }),
    onSuccess: () => {
      window.setTimeout(() => queryClient.invalidateQueries({ queryKey: ['models'] }), 2500);
    },
  });

  const downloadModelCard = () => {
    if (!activeModel) return;
    const blob = new Blob([JSON.stringify(activeModel, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `geosense_model_card_${activeModel.model_type}_${activeModel.version}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const m = activeModel?.evaluation_metrics;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">Research & Model Performance</h1>
          <p className="mt-1 text-xs text-muted">
            Actual persisted evaluation artifacts: baselines, ensemble regressors, spatial GroupKFold CV, temporal holdout, residuals, and SHAP.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={() => trainMutation.mutate()} disabled={trainMutation.isPending}>
            <Play className="h-3.5 w-3.5" /> Train Validation Suite
          </Button>
          {activeModel && (
            <Button variant="secondary" size="sm" onClick={downloadModelCard}>
              <Download className="h-3.5 w-3.5" /> Model Card JSON
            </Button>
          )}
        </div>
      </div>

      {models.length === 0 ? (
        <EmptyState
          title="No trained model artifacts in registry"
          description="All metrics displayed on this page come strictly from actual evaluation artifacts. Trigger 'Train Validation Suite' to train baselines, Random Forest, XGBoost, LightGBM, and the multi-horizon forecaster."
          action={
            <Button onClick={() => trainMutation.mutate()} disabled={trainMutation.isPending}>
              Train Models Now
            </Button>
          }
        />
      ) : (
        <>
          {/* Model Comparison Table */}
          <Card className="p-4">
            <h2 className="font-display text-sm font-semibold text-ink mb-3">
              Trained Model Registry & Baseline Comparison
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-border text-muted">
                  <tr>
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 px-3">Version</th>
                    <th className="py-2 px-3">MAE (µg/m³)</th>
                    <th className="py-2 px-3">RMSE (µg/m³)</th>
                    <th className="py-2 px-3">R²</th>
                    <th className="py-2 px-3">MBE</th>
                    <th className="py-2 px-3">Spatial CV R²</th>
                    <th className="py-2 pl-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {models.map((item) => {
                    const selected = activeModel?.id === item.id;
                    return (
                      <tr
                        key={item.id}
                        onClick={() => setSelectedModelId(item.id)}
                        className={`cursor-pointer hover:bg-surface-subtle/60 ${selected ? 'bg-accent/5' : ''}`}
                      >
                        <td className="py-2.5 pr-3 font-medium text-ink">{item.model_name}</td>
                        <td className="py-2.5 px-3 font-mono text-muted">{item.version}</td>
                        <td className="py-2.5 px-3">{item.evaluation_metrics?.mae ?? '—'}</td>
                        <td className="py-2.5 px-3">{item.evaluation_metrics?.rmse ?? '—'}</td>
                        <td className="py-2.5 px-3 font-semibold text-accent">{item.evaluation_metrics?.r2 ?? '—'}</td>
                        <td className="py-2.5 px-3">{item.evaluation_metrics?.mbe ?? '—'}</td>
                        <td className="py-2.5 px-3">{item.evaluation_metrics?.spatial_validation?.r2 ?? '—'}</td>
                        <td className="py-2.5 pl-3">
                          <StatusPill status={item.status} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Active Model KPIs */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Holdout MAE" value={String(m?.mae ?? '—')} unit="µg/m³" sublabel={m?.temporal_validation?.method} />
            <StatCard label="Holdout RMSE" value={String(m?.rmse ?? '—')} unit="µg/m³" sublabel={`MBE: ${m?.mbe ?? '—'} µg/m³`} />
            <StatCard
              label="Spatial GroupKFold R²"
              value={String(m?.spatial_validation?.r2 ?? m?.r2 ?? '—')}
              sublabel={m?.spatial_validation?.method || 'Held-out monitoring stations'}
            />
            <StatCard
              label="80% Uncertainty Coverage"
              value={
                m?.uncertainty?.empirical_coverage_80pct != null
                  ? `${Math.round(m.uncertainty.empirical_coverage_80pct * 100)}%`
                  : '—'
              }
              sublabel={
                m?.uncertainty?.mean_interval_width_ug_m3 != null
                  ? `Mean width: ${m.uncertainty.mean_interval_width_ug_m3} µg/m³`
                  : 'Quantile interval calibration'
              }
            />
          </div>

          {/* Diagnostic Charts: Actual vs Predicted, Residual Distribution, SHAP */}
          <div className="grid gap-5 lg:grid-cols-3">
            <Card className="p-4 min-w-0">
              <h3 className="font-display text-sm font-semibold text-ink mb-2">Actual vs. Predicted (µg/m³)</h3>
              {m?.scatter_samples && m.scatter_samples.length > 0 ? (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart margin={{ top: 10, right: 12, left: -10, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis dataKey="actual" name="Actual" unit=" µg" tick={{ fontSize: 11 }} />
                      <YAxis dataKey="predicted" name="Predicted" unit=" µg" tick={{ fontSize: 11 }} />
                      <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                      <Scatter data={m.scatter_samples} fill="#176B50" fillOpacity={0.75} />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-muted py-12 text-center">Scatter samples unavailable for this model type.</p>
              )}
            </Card>

            <Card className="p-4">
              <h3 className="font-display text-sm font-semibold text-ink mb-2">Residual Distribution</h3>
              {m?.residual_distribution && m.residual_distribution.length > 0 ? (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={m.residual_distribution.map((b) => ({
                        bin: `${b.bin_start}`,
                        count: b.count,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis dataKey="bin" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#0D9488" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-muted py-12 text-center">Residual bins unavailable for this model type.</p>
              )}
            </Card>

            <Card className="p-4">
              <h3 className="font-display text-sm font-semibold text-ink mb-2">SHAP Feature Importance</h3>
              {m?.shap_importance && m.shap_importance.length > 0 ? (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={m.shap_importance.slice(0, 7).map((s) => ({
                        feature: s.feature.replace(/_/g, ' '),
                        val: s.mean_abs_shap,
                      }))}
                      layout="vertical"
                      margin={{ left: 10, right: 12 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis type="number" tick={{ fontSize: 10 }} />
                      <YAxis dataKey="feature" type="category" width={110} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="val" fill="#176B50" radius={[0, 3, 3, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-muted py-12 text-center">Select a tree ensemble model to view SHAP scores.</p>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
};
