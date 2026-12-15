import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Database, RefreshCw, Shield, Trash, Upload } from 'lucide-react';

import { Button, Card, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const AdminSettingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user, selectedCityId } = useAppStore();
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);

  const { data: configStatus } = useQuery({
    queryKey: ['config-status'],
    queryFn: api.getConfigurationStatus,
  });

  const { data: readiness } = useQuery({
    queryKey: ['readiness'],
    queryFn: api.getReadiness,
  });

  const { data: dataSources } = useQuery({
    queryKey: ['data-sources'],
    queryFn: api.getDataSources,
  });

  const { data: jobsData } = useQuery({
    queryKey: ['system-jobs'],
    queryFn: api.listJobs,
  });

  const { data: users = [] } = useQuery({
    queryKey: ['admin-users'],
    queryFn: api.listUsers,
    enabled: user?.role === 'administrator',
    retry: false,
  });

  const flushMutation = useMutation({
    mutationFn: api.flushCache,
    onSuccess: (res) => setUploadStatus(`Cache flushed (${res.deleted_keys} keys cleared).`),
    onError: (err) => setUploadStatus(err instanceof ApiError ? err.message : 'Flush failed.'),
  });

  const ingestMutation = useMutation({
    mutationFn: (provider: string) => api.startIngestionJob({ provider, city_id: selectedCityId }),
    onSuccess: (job) => {
      setUploadStatus(`Started ingestion job #${job.id} (${job.job_type}).`);
      queryClient.invalidateQueries({ queryKey: ['system-jobs'] });
    },
    onError: (err) => setUploadStatus(err instanceof ApiError ? err.message : 'Ingestion failed.'),
  });

  const uploadCpcbMutation = useMutation({
    mutationFn: () => api.uploadCpcbCsv(selectedCityId, selectedFile!),
    onSuccess: (res) => {
      setUploadStatus(
        `CPCB CSV imported: ${res.inserted_observations} observations added, ${res.skipped_duplicates} duplicates skipped, ${res.rejected_count} rejected.`
      );
      setSelectedFile(null);
      queryClient.invalidateQueries({ queryKey: ['summary'] });
      queryClient.invalidateQueries({ queryKey: ['stations'] });
    },
    onError: (err) => setUploadStatus(err instanceof ApiError ? err.message : 'CSV import failed.'),
  });

  const updateUserRole = useMutation({
    mutationFn: ({ id, role }: { id: number; role: string }) => api.updateUser(id, { role }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin-users'] }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">Administration & System Health</h1>
          <p className="mt-1 text-xs text-muted">
            Provider configuration validation (secrets never exposed), CPCB CSV ingestion, job queue history, cache, and RBAC user management.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => flushMutation.mutate()} disabled={flushMutation.isPending}>
          <Trash className="h-3.5 w-3.5" /> Flush Cache
        </Button>
      </div>

      {uploadStatus && (
        <div className="rounded-md border border-border bg-surface px-4 py-2.5 text-xs text-ink">
          {uploadStatus}
        </div>
      )}

      {/* Provider Configuration Matrix */}
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-4 sm:p-5 space-y-3">
          <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
            <Shield className="h-4 w-4 text-accent" /> External Provider & Service Status
          </h2>
          <div className="divide-y divide-border text-xs">
            {Object.entries(configStatus?.services || {}).map(([name, info]) => (
              <div key={name} className="py-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-medium text-ink capitalize">{name.replace(/_/g, ' ')}</p>
                  {info.missing_fields.length > 0 && (
                    <p className="text-[11px] text-muted">
                      Missing env: <code className="font-mono">{info.missing_fields.join(', ')}</code>
                    </p>
                  )}
                </div>
                <StatusPill status={info.status} />
              </div>
            ))}
          </div>
        </Card>

        {/* CPCB CSV Import & Provider Sync */}
        <Card className="p-4 sm:p-5 space-y-4">
          <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
            <Upload className="h-4 w-4 text-accent" /> Authorized CPCB CSV Importer
          </h2>
          <p className="text-xs text-muted leading-relaxed break-words">
            Upload manually exported CPCB ground station CSV files with columns:{' '}
            <code className="font-mono break-all">
              station_id, station_name, latitude, longitude, pollutant, measurement_timestamp, concentration, unit
            </code>
            .
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="file"
              accept=".csv"
              aria-label="Select CPCB CSV file"
              onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              className="w-full sm:w-auto max-w-full text-xs text-muted file:mr-3 file:rounded-md file:border file:border-border file:bg-surface-subtle file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink"
            />
            <Button
              size="sm"
              disabled={!selectedFile || uploadCpcbMutation.isPending}
              onClick={() => uploadCpcbMutation.mutate()}
            >
              Import CSV
            </Button>
          </div>

          <div className="border-t border-border pt-4 space-y-2">
            <p className="text-xs font-semibold text-ink">Manual Provider Sync Jobs</p>
            <div className="flex flex-wrap gap-2">
              {['sample', 'open_meteo', 'gee', 'openaq', 'cds', 'osm'].map((prov) => (
                <Button
                  key={prov}
                  variant="secondary"
                  size="sm"
                  onClick={() => ingestMutation.mutate(prov)}
                  disabled={ingestMutation.isPending}
                >
                  <RefreshCw className="h-3 w-3" /> {prov.toUpperCase()}
                </Button>
              ))}
            </div>
          </div>

          <div className="border-t border-border pt-3 text-xs text-muted">
            Database backend: <strong className="text-ink">{configStatus?.database_backend || '—'}</strong> ·
            Ready: <strong className="text-ink">{String(readiness?.ready ?? '—')}</strong>
          </div>
        </Card>
      </div>

      {/* Processing Job History */}
      <Card className="p-5">
        <h2 className="font-display text-sm font-semibold text-ink mb-3 flex items-center gap-1.5">
          <Database className="h-4 w-4 text-accent" /> Background Processing & Ingestion Job History
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-border text-muted">
              <tr>
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 px-3">Job Type</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3">Progress</th>
                <th className="py-2 px-3">Created</th>
                <th className="py-2 pl-3">Error / Note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border tabular-nums">
              {(jobsData?.items || []).slice(0, 15).map((j) => (
                <tr key={j.id}>
                  <td className="py-2 pr-3 font-mono">#{j.id}</td>
                  <td className="py-2 px-3 font-medium text-ink">{j.job_type}</td>
                  <td className="py-2 px-3">
                    <StatusPill status={j.status} />
                  </td>
                  <td className="py-2 px-3">{j.progress}%</td>
                  <td className="py-2 px-3 text-muted">{new Date(j.created_at).toLocaleString()}</td>
                  <td className="py-2 pl-3 text-red-700 max-w-xs truncate">{j.error_message || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Admin User Management */}
      {user?.role === 'administrator' && (
        <Card className="p-5">
          <h2 className="font-display text-sm font-semibold text-ink mb-3">User Role Management (Administrator)</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="border-b border-border text-muted">
                <tr>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 px-3">Email</th>
                  <th className="py-2 px-3">Role</th>
                  <th className="py-2 pl-3">Active</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 pr-3 font-medium text-ink">{u.name}</td>
                    <td className="py-2 px-3 text-muted">{u.email}</td>
                    <td className="py-2 px-3">
                      <select
                        value={u.role}
                        onChange={(e) => updateUserRole.mutate({ id: u.id, role: e.target.value })}
                        className="h-7 rounded border border-border bg-surface px-2 text-xs text-ink"
                      >
                        <option value="viewer">viewer</option>
                        <option value="researcher">researcher</option>
                        <option value="environmental_analyst">environmental_analyst</option>
                        <option value="administrator">administrator</option>
                      </select>
                    </td>
                    <td className="py-2 pl-3">
                      <StatusPill status={u.is_active ? 'available' : 'failed'} label={u.is_active ? 'Active' : 'Disabled'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Data Source Attribution Table */}
      <Card className="p-5">
        <h2 className="font-display text-sm font-semibold text-ink mb-3">Registered Data Sources & Licenses</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="border-b border-border text-muted">
              <tr>
                <th className="py-2 pr-3">Dataset</th>
                <th className="py-2 px-3">License</th>
                <th className="py-2 px-3">Last Sync</th>
                <th className="py-2 pl-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(dataSources?.items || []).map((ds) => (
                <tr key={ds.id}>
                  <td className="py-2 pr-3 font-medium text-ink">{ds.dataset_name}</td>
                  <td className="py-2 px-3 text-muted">{ds.license}</td>
                  <td className="py-2 px-3 text-muted">
                    {ds.last_successful_sync ? new Date(ds.last_successful_sync).toLocaleString() : 'Never'}
                  </td>
                  <td className="py-2 pl-3">
                    <StatusPill status={ds.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};
