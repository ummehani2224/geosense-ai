import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Flame } from 'lucide-react';

import { MapCanvas } from '@/components/MapCanvas';
import { Button, Card, EmptyState, StatCard, StatusPill } from '@/components/ui/Primitives';
import { api, resolveTileUrl } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

export const HotspotIntelligencePage: React.FC = () => {
  const { selectedCityId, pollutant } = useAppStore();

  const { data: cities = [] } = useQuery({ queryKey: ['cities'], queryFn: api.listCities });
  const activeCity = cities.find((c) => c.id === selectedCityId) || null;

  const { data: hotspots = [] } = useQuery({
    queryKey: ['hotspots', selectedCityId],
    queryFn: () => api.listHotspots(selectedCityId),
  });

  const { data: stations = [] } = useQuery({
    queryKey: ['stations', selectedCityId, pollutant],
    queryFn: () => api.listStations(selectedCityId, pollutant),
  });

  const { data: predictions = [] } = useQuery({
    queryKey: ['predictions', selectedCityId, 'downscaling'],
    queryFn: () => api.listPredictions(selectedCityId, 'downscaling'),
  });

  const latestPred = predictions[0] || null;
  const anomalies =
    ((latestPred?.metadata?.anomalies as Array<{
      longitude: number;
      latitude: number;
      concentration_ug_m3: number;
      anomaly_score: number;
    }>) || []);

  const totalArea = hotspots.reduce((acc, h) => acc + (h.area_km2 || 0), 0);
  const peakIntensity = hotspots.length > 0 ? Math.max(...hotspots.map((h) => h.intensity)) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink">Hotspot & Anomaly Intelligence</h1>
          <p className="mt-1 text-xs text-muted">
            UTM-projected DBSCAN spatial clustering and Isolation Forest anomaly detection on fine-grid NO₂ surfaces.
          </p>
        </div>
        <Link to="/app/downscaling">
          <Button variant="secondary" size="sm">
            Re-run Downscaling Detection
          </Button>
        </Link>
      </div>

      {/* Scientific Source-Attribution Guardrail */}
      <div className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
        <p>
          <strong>Scientific Attribution Notice:</strong> Hotspot polygons identify statistically elevated
          and persistent spatial NO₂ clusters. GeoSense AI never attributes a hotspot to a specific
          industrial facility without validated chemical/dispersion source-apportionment evidence.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <StatCard
          label="Active Spatial Hotspots"
          value={String(hotspots.length)}
          sublabel="UTM-projected DBSCAN elevated clusters"
        />
        <StatCard
          label="Peak Cluster Intensity"
          value={peakIntensity != null ? peakIntensity.toFixed(1) : '—'}
          unit="µg/m³"
          sublabel="Mean estimated surface NO₂ inside highest cluster"
        />
        <StatCard
          label="Affected Cluster Area"
          value={totalArea.toFixed(1)}
          unit="km²"
          sublabel={`${anomalies.length} Isolation Forest spatial anomalies flagged`}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="p-4 lg:col-span-7 min-w-0">
          <h2 className="font-display text-sm font-semibold text-ink mb-3">Hotspot Risk Map</h2>
          <MapCanvas
            city={activeCity}
            stations={stations}
            hotspots={hotspots}
            rasterTileUrl={latestPred?.tile_url_template ? resolveTileUrl(latestPred.tile_url_template) : null}
            heightClass="h-[300px] sm:h-[380px] lg:h-[420px]"
          />
        </Card>

        <Card className="p-4 lg:col-span-5 space-y-4">
          <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
            <Flame className="h-4 w-4 text-red-600" /> Intensity & Persistence Ranking
          </h2>
          {hotspots.length > 0 ? (
            <div className="space-y-2.5 max-h-[380px] overflow-y-auto pr-1">
              {hotspots.map((h, idx) => (
                <div key={h.id} className="rounded-md border border-border p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-ink">Cluster #{idx + 1}</span>
                    <StatusPill status={h.severity} />
                  </div>
                  <div className="flex flex-wrap justify-between gap-1 text-muted tabular-nums">
                    <span>Mean intensity: <strong className="text-ink">{h.intensity} µg/m³</strong></span>
                    <span>Persistence: <strong className="text-ink">{Math.round(h.persistence * 100)}%</strong></span>
                  </div>
                  <div className="flex flex-wrap justify-between gap-1 text-muted tabular-nums">
                    <span>Area: {h.area_km2 ?? '—'} km²</span>
                    <span>
                      Centroid: {h.centroid ? `${h.centroid[1].toFixed(3)}°N, ${h.centroid[0].toFixed(3)}°E` : '—'}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No hotspot clusters detected"
              description="Run a fine-grid downscaling prediction in the Downscaling Laboratory to identify elevated spatial clusters."
            />
          )}
        </Card>
      </div>
    </div>
  );
};
