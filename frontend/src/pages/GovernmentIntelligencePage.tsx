import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  BookOpen,
  Building2,
  ClipboardCheck,
  FileText,
  MapPin,
  Radar,
  ShieldCheck,
} from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatCard, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

const HORIZON_TABS = [
  { id: 'all', label: 'All Horizons' },
  { id: 'immediate', label: 'Immediate (24–48h)' },
  { id: 'short_term', label: 'Short-Term (3–10d)' },
  { id: 'medium_term', label: 'Medium-Term (1–3m)' },
  { id: 'long_term', label: 'Long-Term (6–12m)' },
] as const;

export const GovernmentIntelligencePage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant, user } = useAppStore();
  const [horizonFilter, setHorizonFilter] = useState<string>('all');
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const canManage = user && ['environmental_analyst', 'researcher', 'administrator'].includes(user.role);

  const {
    data: analysis,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['government-analysis', selectedCityId, pollutant],
    queryFn: () => api.getGovernmentAnalysis(selectedCityId, pollutant),
    enabled: Boolean(selectedCityId),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: number; status: 'proposed' | 'planned' | 'in_progress' | 'completed' }) =>
      api.updateGovernmentActionStatus(id, status),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['government-analysis'] });
      setActionMsg('Action implementation status updated and recorded.');
    },
    onError: (err) => setActionMsg(err instanceof ApiError ? err.message : 'Unable to update action status.'),
  });

  const planMutation = useMutation({
    mutationFn: () => api.createGovernmentActionPlan({ city_id: selectedCityId, pollutant }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['government-analysis'] });
      setActionMsg(`Saved new Mitigation Action Plan #${String(res.action_plan_id ?? '')}.`);
    },
    onError: (err) => setActionMsg(err instanceof ApiError ? err.message : 'Unable to create action plan.'),
  });

  const filteredRecs = (analysis?.recommendations || []).filter(
    (r) => horizonFilter === 'all' || r.horizon_tier === horizonFilter
  );

  const aqiInfo = (analysis?.current_statistics?.aqi as Record<string, unknown> | undefined) || {};
  const highRiskCount = Array.isArray(analysis?.forecast_overview?.high_risk_periods)
    ? analysis.forecast_overview.high_risk_periods.length
    : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <Building2 className="h-5 w-5 text-accent shrink-0" /> Government Environmental Intelligence
          </h1>
          <p className="mt-1 text-xs text-muted">
            Jurisdiction-aware pollution hotspot prioritization, monitoring coverage gaps, and tiered municipal
            mitigation action matrix.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {analysis && (
            <StatusPill
              status={analysis.jurisdiction_grap_applicable ? 'demo' : 'available'}
              label={analysis.jurisdiction_grap_applicable ? 'Delhi NCR (CAQM GRAP Applicable)' : `${analysis.state} (NCAP / SPCB Framework)`}
            />
          )}
          {canManage && (
            <Button size="sm" variant="secondary" disabled={planMutation.isPending} onClick={() => planMutation.mutate()}>
              <ClipboardCheck className="h-3.5 w-3.5" /> Save Action Plan
            </Button>
          )}
          <Link to="/app/ai-reports">
            <Button size="sm">
              <FileText className="h-3.5 w-3.5" /> Generate Gov Report
            </Button>
          </Link>
        </div>
      </div>

      {analysis && (
        <Card className="border-border bg-surface-subtle/60 p-3 text-xs text-muted">
          <strong className="text-ink">Governance & Attribution Notice:</strong> {analysis.legal_disclaimer}
        </Card>
      )}

      {actionMsg && (
        <Card className="border-emerald-200 bg-emerald-50/70 p-2.5 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          {actionMsg}
        </Card>
      )}

      {isLoading ? (
        <SkeletonBlock className="h-48" />
      ) : isError ? (
        <EmptyState
          title="Unable to load government intelligence analysis"
          description={error instanceof ApiError ? error.message : 'Service error.'}
          icon={<AlertTriangle className="h-4 w-4 text-red-600" />}
        />
      ) : analysis ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Current Measured AQI"
              value={aqiInfo.aqi_available && aqiInfo.overall_aqi !== null ? String(Math.round(Number(aqiInfo.overall_aqi))) : 'N/A'}
              unit={String(aqiInfo.category || '')}
              sublabel={aqiInfo.dominant_pollutant ? `Dominant: ${String(aqiInfo.dominant_pollutant)}` : 'Sub-index only'}
            />
            <StatCard
              label="Active Monitoring Stations"
              value={String(analysis.current_statistics.station_count ?? 0)}
              sublabel={`Region: ${analysis.city_name}, ${analysis.state}`}
            />
            <StatCard
              label="Priority Spatial Hotspots"
              value={String(analysis.priority_hotspots.length)}
              sublabel="Spatial clusters (not facility attribution)"
            />
            <StatCard
              label="Predicted High-Risk Days (10d)"
              value={String(highRiskCount)}
              sublabel={`Forecast trend: ${String(analysis.forecast_overview.trend_direction || 'unavailable')}`}
            />
          </div>

          {/* Hotspots & Monitoring Coverage Gaps */}
          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <h2 className="font-display text-sm font-semibold text-ink mb-2.5 flex items-center gap-1.5">
                <MapPin className="h-4 w-4 text-accent" /> Priority Regions & Spatial Hotspots
              </h2>
              {analysis.priority_hotspots.length === 0 ? (
                <p className="text-xs text-muted">
                  No spatial hotspots detected yet. Run 500 m spatial downscaling in the Downscaling Lab to map clusters.
                </p>
              ) : (
                <div className="space-y-2 text-xs">
                  {analysis.priority_hotspots.slice(0, 5).map((hs, idx) => (
                    <div key={idx} className="rounded-md border border-border bg-surface-subtle/50 p-2.5 break-words">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-ink">Hotspot Cluster #{idx + 1}</span>
                        <span className="font-mono text-ink">{String(hs.intensity_ug_m3)} µg/m³</span>
                      </div>
                      <p className="text-[11px] text-muted mt-0.5">
                        Persistence: {String(hs.persistence)} · Centroid: {JSON.stringify(hs.centroid)}
                      </p>
                      <p className="text-[10px] text-muted italic mt-0.5">{String(hs.disclaimer || '')}</p>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-4">
              <h2 className="font-display text-sm font-semibold text-ink mb-2.5 flex items-center gap-1.5">
                <Radar className="h-4 w-4 text-accent" /> Monitoring Coverage Gaps
              </h2>
              <div className="space-y-2 text-xs">
                {analysis.monitoring_coverage_gaps.map((g, idx) => (
                  <div key={idx} className="rounded-md border border-border bg-surface-subtle/50 p-2.5">
                    <p className="font-semibold text-ink">{g.area}</p>
                    <p className="text-muted mt-0.5">{g.finding}</p>
                    <p className="text-accent mt-1 font-medium">Recommendation: {g.recommendation}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          {/* Action Priority Matrix */}
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
              <div>
                <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-accent" /> Evidence-Based Mitigation Action Priority Matrix
                </h2>
                <p className="text-xs text-muted">
                  Authorized analysts/administrators may track implementation status; no action is marked implemented
                  unless explicitly verified and recorded.
                </p>
              </div>
              <div className="flex flex-wrap gap-1 rounded-md border border-border bg-surface-subtle p-0.5 text-xs">
                {HORIZON_TABS.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setHorizonFilter(t.id)}
                    className={`rounded px-2.5 py-1 font-medium transition-colors ${
                      horizonFilter === t.id ? 'bg-accent text-white' : 'text-muted hover:text-ink'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-border text-muted">
                  <tr>
                    <th className="py-2 pr-3">Category & Timeframe</th>
                    <th className="py-2 px-3">Recommended Action & Problem</th>
                    <th className="py-2 px-3">Authority</th>
                    <th className="py-2 px-3">Priority</th>
                    <th className="py-2 px-3">KPI & Limitations</th>
                    <th className="py-2 pl-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border align-top">
                  {filteredRecs.map((rec) => (
                    <tr key={rec.id}>
                      <td className="py-3 pr-3 min-w-[140px]">
                        <p className="font-semibold text-ink">{rec.category}</p>
                        <p className="text-[11px] text-muted mt-0.5">{rec.timeframe}</p>
                      </td>
                      <td className="py-3 px-3 max-w-sm">
                        <p className="text-ink font-medium">{rec.recommended_action}</p>
                        <p className="text-[11px] text-muted mt-1">
                          <strong>Addresses:</strong> {rec.problem_addressed}
                        </p>
                        <p className="text-[11px] text-muted mt-0.5">
                          <strong>Evidence:</strong> {rec.supporting_evidence}
                        </p>
                      </td>
                      <td className="py-3 px-3 text-muted min-w-[140px]">{rec.responsible_authority}</td>
                      <td className="py-3 px-3">
                        <StatusPill
                          status={
                            rec.priority_level === 'critical'
                              ? 'critical'
                              : rec.priority_level === 'high'
                              ? 'demo'
                              : 'available'
                          }
                          label={rec.priority_level.toUpperCase()}
                        />
                      </td>
                      <td className="py-3 px-3 max-w-xs text-[11px] text-muted">
                        <p className="text-ink">{rec.performance_indicator}</p>
                        {rec.limitations && <p className="mt-1 italic">{rec.limitations}</p>}
                      </td>
                      <td className="py-3 pl-3 min-w-[130px]">
                        {canManage ? (
                          <select
                            aria-label={`Status for ${rec.category}`}
                            value={rec.status}
                            onChange={(e) =>
                              statusMutation.mutate({
                                id: rec.id,
                                status: e.target.value as 'proposed' | 'planned' | 'in_progress' | 'completed',
                              })
                            }
                            className="h-7 rounded border border-border bg-surface px-2 text-xs text-ink"
                          >
                            <option value="proposed">Proposed</option>
                            <option value="planned">Planned</option>
                            <option value="in_progress">In Progress</option>
                            <option value="completed">Completed</option>
                          </select>
                        ) : (
                          <StatusPill status={rec.status === 'completed' ? 'completed' : 'pending'} label={rec.status} />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Policy References */}
          <Card className="p-4">
            <h3 className="font-display text-sm font-semibold text-ink mb-2 flex items-center gap-1.5">
              <BookOpen className="h-4 w-4 text-accent" /> Applicable Policy & Regulatory References
            </h3>
            <div className="grid gap-2 md:grid-cols-2 text-xs">
              {analysis.citations.map((c, idx) => (
                <div key={idx} className="rounded-md border border-border bg-surface-subtle/50 p-2.5">
                  <p className="font-semibold text-ink">
                    [{idx + 1}] {String(c.document_title || 'Policy Reference')}
                  </p>
                  <p className="text-[11px] text-muted">
                    {String(c.organization || '')} · Jurisdiction: {String(c.jurisdiction || 'India')}
                  </p>
                  {Boolean(c.source_url) && (
                    <a
                      href={String(c.source_url)}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[11px] text-accent underline break-all"
                    >
                      {String(c.source_url)}
                    </a>
                  )}
                </div>
              ))}
            </div>
          </Card>
        </>
      ) : null}
    </div>
  );
};
