import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Bell, Download, FileText, Plus, Trash2 } from 'lucide-react';

import { Button, Card, EmptyState, StatusPill } from '@/components/ui/Primitives';
import { API_BASE_URL, ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const ReportsAlertsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant } = useAppStore();
  const [threshold, setThreshold] = useState(60);
  const [reportType, setReportType] = useState<
    'daily_pdf' | 'weekly_pdf' | 'csv_export' | 'geojson_export' | 'geotiff_export'
  >('daily_pdf');
  const [feedback, setFeedback] = useState<string | null>(null);

  const { data: alerts = [] } = useQuery({ queryKey: ['alerts'], queryFn: api.listAlerts });
  const { data: alertHistory = [] } = useQuery({ queryKey: ['alert-history'], queryFn: api.listAlertHistory });
  const { data: reports = [] } = useQuery({ queryKey: ['reports'], queryFn: api.listReports });
  const { data: notifPrefs } = useQuery({ queryKey: ['notif-prefs'], queryFn: api.getNotificationPreferences });
  const { data: envAlerts } = useQuery({
    queryKey: ['env-alerts', selectedCityId],
    queryFn: () => api.listEnvironmentalAlerts(selectedCityId),
  });

  const updateNotifPrefs = useMutation({
    mutationFn: (patch: Record<string, unknown>) =>
      api.updateNotificationPreferences({ ...(notifPrefs || {}), ...patch }),
    onSuccess: () => {
      setFeedback('Forecast & notification preferences saved.');
      queryClient.invalidateQueries({ queryKey: ['notif-prefs'] });
    },
  });

  const evalForecastAlerts = useMutation({
    mutationFn: () => api.evaluateForecastAlerts(selectedCityId),
    onSuccess: (res) => {
      setFeedback(
        `Evaluated 10-day forecast & freshness rules: ${res.created} new alert(s), ${res.skipped_cooldown} deduplicated by cooldown.`
      );
      queryClient.invalidateQueries({ queryKey: ['env-alerts'] });
    },
  });

  const createAlert = useMutation({
    mutationFn: () => api.createAlert({ city_id: selectedCityId, pollutant, threshold, enabled: true }),
    onSuccess: () => {
      setFeedback('Alert rule saved.');
      queryClient.invalidateQueries({ queryKey: ['alerts'] });
    },
    onError: (err) => setFeedback(err instanceof ApiError ? err.message : 'Failed to create alert.'),
  });

  const toggleAlert = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => api.updateAlert(id, { enabled }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['alerts'] }),
  });

  const removeAlert = useMutation({
    mutationFn: (id: number) => api.deleteAlert(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['alerts'] }),
  });

  const evaluateNow = useMutation({
    mutationFn: api.evaluateAlerts,
    onSuccess: (res) => {
      setFeedback(`Evaluated ${res.evaluated} rules; triggered ${res.triggered} notification(s).`);
      queryClient.invalidateQueries({ queryKey: ['alert-history'] });
    },
  });

  const createReport = useMutation({
    mutationFn: () => api.createReport({ city_id: selectedCityId, report_type: reportType, pollutant }),
    onSuccess: () => {
      setFeedback('Environmental report generated with provenance and scientific limitations.');
      queryClient.invalidateQueries({ queryKey: ['reports'] });
    },
    onError: (err) => setFeedback(err instanceof ApiError ? err.message : 'Report generation failed.'),
  });

  const baseOrigin = API_BASE_URL.replace(/\/api\/v1\/?$/, '');

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">Reports & Environmental Alerts</h1>
        <p className="mt-1 text-xs text-muted">
          Generate audit-ready PDF, CSV, GeoJSON, and GeoTIFF exports with model provenance, and manage concentration threshold alerts.
        </p>
      </div>

      {feedback && (
        <div className="rounded-md border border-border bg-surface px-4 py-2.5 text-xs text-ink">
          {feedback}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Report Generator & Archive */}
        <Card className="p-4 sm:p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
              <FileText className="h-4 w-4 text-accent" /> Environmental Report Generator
            </h2>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <div className="w-full sm:flex-1 sm:min-w-[180px]">
              <label htmlFor="report-format" className="block text-xs font-medium text-ink mb-1">
                Export Format
              </label>
              <select
                id="report-format"
                value={reportType}
                onChange={(e) => setReportType(e.target.value as typeof reportType)}
                className="h-9 w-full rounded-md border border-border bg-surface px-3 text-xs text-ink"
              >
                <option value="daily_pdf">Daily Environmental Report (PDF)</option>
                <option value="weekly_pdf">Weekly Environmental Summary (PDF)</option>
                <option value="csv_export">Ground Observations Export (CSV)</option>
                <option value="geojson_export">Stations & Hotspots (GeoJSON)</option>
                <option value="geotiff_export">Downscaled Surface Grid (GeoTIFF)</option>
              </select>
            </div>
            <Button onClick={() => createReport.mutate()} disabled={createReport.isPending}>
              Generate Report
            </Button>
          </div>

          <div className="border-t border-border pt-3">
            <h3 className="text-xs font-semibold text-muted mb-2">Generated Reports ({reports.length})</h3>
            {reports.length > 0 ? (
              <ul className="divide-y divide-border text-xs">
                {reports.map((rep) => (
                  <li key={rep.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-ink">
                        {rep.city_name || `City #${rep.city_id}`} · {rep.report_type.replace(/_/g, ' ').toUpperCase()}
                      </p>
                      <p className="text-muted">{new Date(rep.generated_at).toLocaleString()}</p>
                    </div>
                    <a
                      href={`${baseOrigin}${rep.download_url}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs font-medium text-accent hover:bg-surface-subtle"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </a>
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="No reports generated yet"
                description="Every generated report documents data provenance, active model version, uncertainty, and scientific limitations."
              />
            )}
          </div>
        </Card>

        {/* Alerts Configuration & History */}
        <Card className="p-4 sm:p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
              <Bell className="h-4 w-4 text-accent" /> Threshold Alerts
            </h2>
            <Button variant="secondary" size="sm" onClick={() => evaluateNow.mutate()} disabled={evaluateNow.isPending}>
              Evaluate Now
            </Button>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <div className="w-full sm:flex-1 sm:min-w-[160px]">
              <label htmlFor="alert-threshold" className="block text-xs font-medium text-ink mb-1">
                {pollutant} Threshold (µg/m³)
              </label>
              <input
                id="alert-threshold"
                type="number"
                min={5}
                max={1000}
                value={threshold}
                onChange={(e) => setThreshold(Number(e.target.value))}
                className="h-9 w-full rounded-md border border-border bg-surface px-3 text-xs text-ink tabular-nums"
              />
            </div>
            <Button onClick={() => createAlert.mutate()} disabled={createAlert.isPending}>
              <Plus className="h-3.5 w-3.5" /> Add Rule
            </Button>
          </div>

          <div className="border-t border-border pt-3 space-y-3">
            <h3 className="text-xs font-semibold text-muted">Active Rules ({alerts.length})</h3>
            {alerts.length > 0 ? (
              <ul className="divide-y divide-border text-xs">
                {alerts.map((al) => (
                  <li key={al.id} className="py-2 flex items-center justify-between gap-2">
                    <div>
                      <span className="font-medium text-ink">
                        {al.city_name || `City #${al.city_id}`} · {al.pollutant} ≥ {al.threshold} µg/m³
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => toggleAlert.mutate({ id: al.id, enabled: !al.enabled })}
                        className="text-xs text-accent hover:underline"
                      >
                        {al.enabled ? 'Disable' : 'Enable'}
                      </button>
                      <button
                        type="button"
                        aria-label="Delete alert"
                        onClick={() => removeAlert.mutate(al.id)}
                        className="text-muted hover:text-red-700"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted">No alert thresholds configured yet.</p>
            )}

            <div className="border-t border-border pt-3">
              <h3 className="text-xs font-semibold text-muted mb-2">Triggered Alert History</h3>
              {alertHistory.length > 0 ? (
                <ul className="divide-y divide-border text-xs max-h-48 overflow-y-auto">
                  {alertHistory.map((ev) => (
                    <li key={ev.id} className="py-2 flex items-center justify-between">
                      <div>
                        <p className="font-medium text-ink">
                          {ev.city_name} · {ev.pollutant} reached {ev.observed_value.toFixed(1)} µg/m³
                        </p>
                        <p className="text-muted">{new Date(ev.triggered_at).toLocaleString()}</p>
                      </div>
                      <StatusPill status="available" label={ev.delivery_status} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-muted">No triggered alert events recorded yet.</p>
              )}
            </div>
          </div>
        </Card>
      </div>

      {/* Extended 10-Day Forecast Alerts & Cooldown Preferences */}
      <Card className="p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-sm font-semibold text-ink">
              10-Day Forecast, AQI Threshold & Freshness Alerts (Cooldown-Deduplicated)
            </h2>
            <p className="text-xs text-muted">
              Every forecast alert identifies forecast issue timestamp and horizon uncertainty. In-app delivery active.
            </p>
          </div>
          <Button size="sm" variant="secondary" disabled={evalForecastAlerts.isPending} onClick={() => evalForecastAlerts.mutate()}>
            Evaluate 10-Day Forecast Alerts
          </Button>
        </div>

        {notifPrefs && (
          <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-4 text-xs">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={notifPrefs.forecast_alerts_enabled}
                onChange={(e) => updateNotifPrefs.mutate({ forecast_alerts_enabled: e.target.checked })}
              />
              Forecast AQI alerts
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={notifPrefs.high_pollution_day_enabled}
                onChange={(e) => updateNotifPrefs.mutate({ high_pollution_day_enabled: e.target.checked })}
              />
              High-pollution day notices
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={notifPrefs.freshness_alert_enabled}
                onChange={(e) => updateNotifPrefs.mutate({ freshness_alert_enabled: e.target.checked })}
              />
              Data freshness alerts
            </label>
            <div className="flex items-center gap-2">
              <span className="text-muted">AQI Threshold:</span>
              <input
                type="number"
                min={50}
                max={500}
                value={notifPrefs.aqi_threshold}
                onChange={(e) => updateNotifPrefs.mutate({ aqi_threshold: Number(e.target.value) })}
                className="h-7 w-20 rounded border border-border bg-surface px-2 text-ink tabular-nums"
              />
            </div>
          </div>
        )}

        <div className="border-t border-border pt-3 space-y-2">
          <h3 className="text-xs font-semibold text-muted">
            In-App Environmental & Forecast Notifications ({envAlerts?.items?.length || 0})
          </h3>
          {(envAlerts?.items || []).length === 0 ? (
            <p className="text-xs text-muted">No forecast or freshness notifications triggered yet.</p>
          ) : (
            <div className="space-y-2 max-h-60 overflow-y-auto">
              {envAlerts!.items.map((item) => (
                <div key={item.id} className="rounded-md border border-border bg-surface-subtle/50 p-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-semibold text-ink">{item.title}</p>
                    <StatusPill status={item.severity === 'high' ? 'critical' : 'demo'} label={item.alert_type.replace(/_/g, ' ')} />
                  </div>
                  <p className="text-muted mt-0.5">{item.message}</p>
                  {item.uncertainty_note && <p className="text-[11px] text-muted italic mt-0.5">{item.uncertainty_note}</p>}
                </div>
              ))}
            </div>
          )}
        </div>
      </Card>
    </div>
  );
};
