import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  CheckCircle2,
  Download,
  FileJson,
  FileSpreadsheet,
  FileText,
  RefreshCw,
  Sparkles,
  Workflow,
} from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatusPill } from '@/components/ui/Primitives';
import { API_BASE_URL, ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { AIReportDetail } from '@/types/api';

const ALL_SECTIONS = [
  { code: 'A', label: 'A: Executive Summary' },
  { code: 'B', label: 'B: Current Air Quality' },
  { code: 'C', label: 'C: Satellite & Geospatial' },
  { code: 'D', label: 'D: Next 10 Days Forecast' },
  { code: 'E', label: 'E: Pollution Trend Analysis' },
  { code: 'F', label: 'F: Personalized Health' },
  { code: 'G', label: 'G: Individual Reduction Actions' },
  { code: 'H', label: 'H: Government Action Plan' },
  { code: 'I', label: 'I: Hotspots & Risk' },
  { code: 'J', label: 'J: Explainable AI (SHAP)' },
  { code: 'K', label: 'K: Model Metrics & Limitations' },
  { code: 'L', label: 'L: References & Provenance' },
];

export const AIReportStudioPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, setSelectedCityId, pollutant } = useAppStore();
  const [reportType, setReportType] = useState<'personal' | 'government' | 'comprehensive'>('comprehensive');
  const [horizonDays, setHorizonDays] = useState<number>(10);
  const [obsDate, setObsDate] = useState<string>(new Date().toISOString().slice(0, 10));
  const [includePersonal, setIncludePersonal] = useState<boolean>(true);
  const [selectedSections, setSelectedSections] = useState<string[]>(ALL_SECTIONS.map((s) => s.code));
  const [activeReportId, setActiveReportId] = useState<number | null>(null);
  const [activeReport, setActiveReport] = useState<AIReportDetail | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: cities = [] } = useQuery({ queryKey: ['cities'], queryFn: api.listCities });
  const { data: reportList, isLoading: loadingList } = useQuery({
    queryKey: ['ai-reports', selectedCityId],
    queryFn: () => api.listAIReports(selectedCityId),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateAIReport({
        city_id: selectedCityId,
        report_type: reportType,
        pollutant,
        observation_date: obsDate,
        forecast_horizon_days: horizonDays,
        included_sections:
          reportType === 'government'
            ? selectedSections.filter((c) => c !== 'F')
            : selectedSections,
        include_personal_preferences: reportType !== 'government' && includePersonal,
      }),
    onMutate: () => setErrorMsg(null),
    onSuccess: (detail) => {
      setActiveReport(detail);
      setActiveReportId(detail.id);
      queryClient.invalidateQueries({ queryKey: ['ai-reports'] });
    },
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : 'Report generation failed.'),
  });

  const loadMutation = useMutation({
    mutationFn: (id: number) => api.getAIReport(id),
    onSuccess: (detail) => {
      setActiveReport(detail);
      setActiveReportId(detail.id);
    },
  });

  const regenMutation = useMutation({
    mutationFn: ({ id, code }: { id: number; code: string }) => api.regenerateAIReportSection(id, code),
    onSuccess: (detail) => setActiveReport(detail),
    onError: (err) => setErrorMsg(err instanceof ApiError ? err.message : 'Unable to regenerate section.'),
  });

  const toggleSection = (code: string) => {
    setSelectedSections((prev) => (prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]));
  };

  const downloadAuthenticatedFile = async (endpoint: string, filename: string) => {
    const token = localStorage.getItem('geosense_access_token');
    const resp = await fetch(`${API_BASE_URL}${endpoint}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: 'include',
    });
    if (!resp.ok) {
      setErrorMsg(`Download failed with status ${resp.status}.`);
      return;
    }
    const blob = await resp.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    window.URL.revokeObjectURL(url);
  };

  const exportJson = () => {
    if (!activeReport) return;
    const blob = new Blob([JSON.stringify(activeReport, null, 2)], { type: 'application/json' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `geosense_ai_report_${activeReport.id}.json`;
    a.click();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-accent shrink-0" /> AI Environmental Report Studio
          </h1>
          <p className="mt-1 text-xs text-muted">
            Orchestrated by a 12-node LangGraph 6-agent pipeline combining verified observations, 10-day ML forecasts,
            hybrid RAG citations, and ReportLab PDF publishing.
          </p>
        </div>
      </div>

      {errorMsg && (
        <Card className="border-red-200 bg-red-50/70 p-3 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200">
          {errorMsg}
        </Card>
      )}

      {/* Report Configuration Panel */}
      <Card className="p-4 space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 text-xs">
          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="rep-city">
              City / Region
            </label>
            <select
              id="rep-city"
              value={selectedCityId}
              onChange={(e) => setSelectedCityId(Number(e.target.value))}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            >
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.state})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="rep-type">
              Report Type
            </label>
            <select
              id="rep-type"
              value={reportType}
              onChange={(e) => setReportType(e.target.value as 'personal' | 'government' | 'comprehensive')}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            >
              <option value="personal">Personal Health & Air Quality</option>
              <option value="government">Government Environmental Intelligence</option>
              <option value="comprehensive">Comprehensive Research Report</option>
            </select>
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="rep-date">
              Observation Date
            </label>
            <input
              id="rep-date"
              type="date"
              value={obsDate}
              onChange={(e) => setObsDate(e.target.value)}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            />
          </div>

          <div>
            <label className="block font-medium text-muted mb-1" htmlFor="rep-horizon">
              Forecast Horizon
            </label>
            <select
              id="rep-horizon"
              value={horizonDays}
              onChange={(e) => setHorizonDays(Number(e.target.value))}
              className="h-8 w-full rounded-md border border-border bg-surface px-2 text-ink"
            >
              <option value={3}>Next 3 Days</option>
              <option value={5}>Next 5 Days</option>
              <option value={7}>Next 7 Days</option>
              <option value={10}>Next 10 Days</option>
            </select>
          </div>

          <div className="flex items-end sm:col-span-2 lg:col-span-1">
            <Button
              className="w-full"
              size="sm"
              disabled={generateMutation.isPending}
              onClick={() => generateMutation.mutate()}
            >
              <Workflow className="h-3.5 w-3.5" />
              {generateMutation.isPending ? 'Running 6-Agent Graph...' : 'Generate Multi-Agent Report'}
            </Button>
          </div>
        </div>

        {reportType !== 'government' && (
          <label className="inline-flex items-center gap-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={includePersonal}
              onChange={(e) => setIncludePersonal(e.target.checked)}
            />
            Include optional personal health exposure preferences (strictly excluded from Government reports)
          </label>
        )}

        <div>
          <p className="text-xs font-medium text-muted mb-2">Included Report Sections</p>
          <div className="flex flex-wrap gap-1.5">
            {ALL_SECTIONS.map((s) => {
              const disabled = reportType === 'government' && s.code === 'F';
              const active = !disabled && selectedSections.includes(s.code);
              return (
                <button
                  key={s.code}
                  type="button"
                  disabled={disabled}
                  onClick={() => toggleSection(s.code)}
                  className={`rounded border px-2 py-1 text-[11px] font-medium transition-colors ${
                    disabled
                      ? 'border-border bg-surface-subtle/40 text-muted/50 line-through cursor-not-allowed'
                      : active
                      ? 'border-accent bg-accent/10 text-accent'
                      : 'border-border bg-surface-subtle text-muted hover:text-ink'
                  }`}
                >
                  {s.label}
                </button>
              );
            })}
          </div>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-4">
        {/* Saved Reports Sidebar */}
        <Card className="p-4 lg:col-span-1 space-y-3 h-fit">
          <h2 className="font-display text-sm font-semibold text-ink">Generated Reports</h2>
          {loadingList ? (
            <SkeletonBlock className="h-32" />
          ) : (reportList?.items || []).length === 0 ? (
            <p className="text-xs text-muted">No multi-agent reports generated for this city yet.</p>
          ) : (
            <div className="space-y-2 max-h-60 lg:max-h-[520px] overflow-y-auto pr-1">
              {reportList!.items.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => loadMutation.mutate(r.id)}
                  className={`w-full text-left rounded-md border p-2.5 text-xs transition-colors ${
                    activeReportId === r.id
                      ? 'border-accent bg-accent/5'
                      : 'border-border bg-surface-subtle/40 hover:border-accent/60'
                  }`}
                >
                  <p className="font-semibold text-ink line-clamp-2">{r.title}</p>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-muted">
                    <span className="uppercase">{r.report_type}</span>
                    <span>{new Date(r.created_at).toLocaleDateString()}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>

        {/* Active Report Viewer */}
        <div className="lg:col-span-3 space-y-4 min-w-0">
          {!activeReport ? (
            <EmptyState
              title="Select or generate an AI environmental report"
              description="Configure city, report type, and sections above to execute the 12-node LangGraph multi-agent workflow and produce an exportable PDF, CSV, and structured JSON report."
              icon={<FileText className="h-4 w-4" />}
            />
          ) : (
            <>
              <Card className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-display text-lg font-semibold text-ink">{activeReport.title}</h2>
                    <p className="text-xs text-muted mt-0.5">
                      Report #{activeReport.id} · Model {activeReport.model_version || 'N/A'} · Issued{' '}
                      {activeReport.forecast_issue_timestamp || 'N/A'} · Latency{' '}
                      {activeReport.generation_latency_ms ?? 0} ms
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      onClick={() =>
                        downloadAuthenticatedFile(
                          `/ai-reports/${activeReport.id}/pdf`,
                          `geosense_ai_report_${activeReport.id}.pdf`
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> Download PDF
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        downloadAuthenticatedFile(
                          `/ai-reports/${activeReport.id}/csv`,
                          `geosense_report_${activeReport.id}_forecast.csv`
                        )
                      }
                    >
                      <FileSpreadsheet className="h-3.5 w-3.5" /> Forecast CSV
                    </Button>
                    <Button size="sm" variant="secondary" onClick={exportJson}>
                      <FileJson className="h-3.5 w-3.5" /> Export JSON
                    </Button>
                  </div>
                </div>

                {/* Agent Execution Trace */}
                {activeReport.agent_logs && activeReport.agent_logs.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-border">
                    <p className="text-[11px] font-semibold text-muted mb-1.5">LangGraph Node Execution Trace</p>
                    <div className="flex flex-wrap gap-1.5">
                      {activeReport.agent_logs.map((lg, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center gap-1 rounded border border-border bg-surface-subtle px-2 py-0.5 text-[10px] text-ink"
                        >
                          <CheckCircle2 className="h-3 w-3 text-emerald-700" />
                          {lg.agent_name} ({lg.duration_ms}ms)
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </Card>

              {/* Sections A-L */}
              {activeReport.sections.map((sec) => (
                <Card key={sec.section_code} className="p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded bg-accent/10 text-xs font-bold text-accent">
                        {sec.section_code}
                      </span>
                      <h3 className="font-display text-sm font-semibold text-ink">{sec.title}</h3>
                      <StatusPill status={sec.status === 'unavailable' ? 'demo' : 'available'} label={sec.status} />
                    </div>
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={regenMutation.isPending}
                      onClick={() => regenMutation.mutate({ id: activeReport.id, code: sec.section_code })}
                    >
                      <RefreshCw className="h-3 w-3" /> Regenerate Narrative
                    </Button>
                  </div>
                  <div className="text-xs text-ink leading-relaxed whitespace-pre-wrap break-words font-sans">
                    {sec.content_markdown}
                  </div>
                </Card>
              ))}

              {/* Citations */}
              <Card className="p-4">
                <h3 className="font-display text-sm font-semibold text-ink mb-2.5 flex items-center gap-1.5">
                  <BookOpen className="h-4 w-4 text-accent" /> Numbered Evidence Citations ({activeReport.citations.length})
                </h3>
                <div className="space-y-2 text-xs">
                  {activeReport.citations.map((c) => (
                    <div key={c.id} className="rounded-md border border-border bg-surface-subtle/50 p-2.5">
                      <p className="font-semibold text-ink">
                        [{c.citation_number}] {c.document_title} — <span className="font-normal text-muted">{c.organization}</span>
                      </p>
                      <p className="text-[11px] text-muted">
                        {c.section_heading ? `Section: ${c.section_heading} · ` : ''}
                        {c.page_number ? `Page ${c.page_number} · ` : ''}
                        {c.publication_date || ''}
                      </p>
                      {c.source_url && (
                        <a href={c.source_url} target="_blank" rel="noreferrer" className="text-[11px] text-accent underline break-all">
                          {c.source_url}
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
