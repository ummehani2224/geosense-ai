import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { Layers, Satellite } from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatCard, StatusPill } from '@/components/ui/Primitives';
import { api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const SatelliteMonitoringPage: React.FC = () => {
  const { selectedCityId, pollutant } = useAppStore();

  const { data: assets = [], isLoading } = useQuery({
    queryKey: ['satellite-assets', selectedCityId, pollutant],
    queryFn: () => api.listSatelliteAssets(selectedCityId, 'NO2'),
    enabled: Boolean(selectedCityId),
  });

  const latest = assets[0];
  const latestCol = latest?.quality_metadata?.mean_tropospheric_no2_mol_m2;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <Satellite className="h-5 w-5 text-accent shrink-0" /> Satellite Monitoring (Sentinel-5P TROPOMI)
          </h1>
          <p className="mt-1 text-xs text-muted">
            Tropospheric NO₂ vertical column density (mol/m², ~3.5 × 5.5 km native sensor footprint) kept physically
            distinct from ground-level surface concentrations (µg/m³).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/app/explorer">
            <Button size="sm" variant="secondary">
              Inspect on GIS Map
            </Button>
          </Link>
          <Link to="/app/downscaling">
            <Button size="sm">
              <Layers className="h-3.5 w-3.5" /> Open Downscaling Lab
            </Button>
          </Link>
        </div>
      </div>

      {isLoading ? (
        <SkeletonBlock className="h-40" />
      ) : assets.length === 0 ? (
        <EmptyState
          title="No satellite assets persisted for this region"
          description="Configure Google Earth Engine credentials in Settings or import the demonstration dataset to inspect Sentinel-5P TROPOMI passes."
          icon={<Satellite className="h-4 w-4" />}
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard
              label="Latest Tropospheric NO₂ Column"
              value={typeof latestCol === 'number' ? latestCol.toExponential(2) : '—'}
              unit="mol/m²"
              sublabel={`Pass: ${latest ? new Date(latest.observation_time).toLocaleString() : '—'}`}
              badge={<StatusPill status="available" label="Column Density" />}
            />
            <StatCard
              label="Persisted Satellite Passes"
              value={String(assets.length)}
              sublabel="QA filtered (cloud_fraction < 0.3)"
            />
            <StatCard
              label="Native Sensor Footprint"
              value="3.5 × 5.5"
              unit="km"
              sublabel="Resampled L3 grid does not increase optical sensor resolution"
            />
          </div>

          <Card className="p-4">
            <h2 className="font-display text-sm font-semibold text-ink mb-3">Persisted Sentinel-5P TROPOMI Assets</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-border text-muted">
                  <tr>
                    <th className="py-2 pr-3">Dataset</th>
                    <th className="py-2 px-3">Observation Time (UTC)</th>
                    <th className="py-2 px-3">Mean Column (mol/m²)</th>
                    <th className="py-2 px-3">QA Filter</th>
                    <th className="py-2 pl-3">Provenance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {assets.map((a) => {
                    const col = a.quality_metadata?.mean_tropospheric_no2_mol_m2;
                    const isDemo = Boolean(a.native_resolution_metadata?.is_demonstration_data);
                    return (
                      <tr key={a.id}>
                        <td className="py-2.5 pr-3 font-medium text-ink">{a.dataset_name}</td>
                        <td className="py-2.5 px-3 text-muted">{new Date(a.observation_time).toLocaleString()}</td>
                        <td className="py-2.5 px-3 font-mono text-ink">
                          {typeof col === 'number' ? col.toExponential(3) : '—'}
                        </td>
                        <td className="py-2.5 px-3 text-muted">{String(a.quality_metadata?.qa_filter || 'qa >= 0.75')}</td>
                        <td className="py-2.5 pl-3">
                          <StatusPill status={isDemo ? 'demo' : 'available'} label={isDemo ? 'Synthetic Demo' : 'Verified GEE'} />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
};
