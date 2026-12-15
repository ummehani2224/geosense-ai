import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download, Layers, MapPin, Search } from 'lucide-react';

import { MapCanvas } from '@/components/MapCanvas';
import { Button, Card, StatusPill } from '@/components/ui/Primitives';
import { API_BASE_URL, api, resolveTileUrl } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { PointSample, Station } from '@/types/api';

type RasterMode = 'none' | 'downscaled' | 'satellite' | 'uncertainty';

export const GeospatialExplorerPage: React.FC = () => {
  const { selectedCityId, setSelectedCityId, pollutant } = useAppStore();
  const [rasterMode, setRasterMode] = useState<RasterMode>('downscaled');
  const [opacity, setOpacity] = useState(0.74);
  const [showStations, setShowStations] = useState(true);
  const [showHotspots, setShowHotspots] = useState(true);
  const [showBoundary, setShowBoundary] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedStation, setSelectedStation] = useState<Station | null>(null);
  const [clickedSample, setClickedSample] = useState<PointSample | null>(null);
  const [clickedCoords, setClickedCoords] = useState<[number, number] | null>(null);

  const { data: cities = [] } = useQuery({ queryKey: ['cities'], queryFn: api.listCities });
  const activeCity = cities.find((c) => c.id === selectedCityId) || null;

  const { data: stations = [] } = useQuery({
    queryKey: ['stations', selectedCityId, pollutant],
    queryFn: () => api.listStations(selectedCityId, pollutant),
  });

  const { data: hotspots = [] } = useQuery({
    queryKey: ['hotspots', selectedCityId],
    queryFn: () => api.listHotspots(selectedCityId),
  });

  const { data: predictions = [] } = useQuery({
    queryKey: ['predictions', selectedCityId, 'downscaling'],
    queryFn: () => api.listPredictions(selectedCityId, 'downscaling'),
  });

  const { data: satAssets = [] } = useQuery({
    queryKey: ['sat-assets', selectedCityId, pollutant],
    queryFn: () => api.listSatelliteAssets(selectedCityId, pollutant),
  });

  const { data: weather = [] } = useQuery({
    queryKey: ['weather', selectedCityId],
    queryFn: () => api.getWeather(selectedCityId),
  });

  const { data: searchResults = [] } = useQuery({
    queryKey: ['loc-search', searchQuery],
    queryFn: () => api.searchLocations(searchQuery),
    enabled: searchQuery.trim().length >= 2,
  });

  const latestPred = predictions[0] || null;
  const latestSat = satAssets[0] || null;
  const latestWeather = weather[0] || null;

  let activeTileUrl: string | null = null;
  if (rasterMode === 'downscaled' && latestPred?.tile_url_template) {
    activeTileUrl = resolveTileUrl(latestPred.tile_url_template);
  } else if (rasterMode === 'uncertainty' && latestPred?.tile_url_template) {
    activeTileUrl = resolveTileUrl(`${latestPred.tile_url_template}?layer=uncertainty`);
  } else if (rasterMode === 'satellite' && latestSat) {
    activeTileUrl = resolveTileUrl(`/api/v1/satellite/assets/${latestSat.id}/tiles/{z}/{x}/{y}`);
  }

  const handleMapClick = async (lon: number, lat: number) => {
    setClickedCoords([lon, lat]);
    setSelectedStation(null);
    if (latestPred) {
      try {
        const res = await api.samplePrediction(latestPred.id, lon, lat);
        setClickedSample(res);
      } catch {
        setClickedSample(null);
      }
    } else {
      setClickedSample(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl font-semibold text-ink">Geospatial Explorer</h1>
          <p className="text-xs text-muted">
            Interactive multi-layer GIS workspace · Click any map coordinate to inspect AI-estimated NO₂ vs. station observations
          </p>
        </div>

        <div className="flex items-center gap-2">
          {latestPred && (
            <a
              href={`${API_BASE_URL}/predictions/${latestPred.id}/download`}
              target="_blank"
              rel="noreferrer"
            >
              <Button variant="secondary" size="sm">
                <Download className="h-3.5 w-3.5" /> GeoTIFF
              </Button>
            </a>
          )}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left Layer & Search Control Drawer */}
        <Card className="p-4 lg:col-span-3 space-y-5 h-fit order-2 lg:order-1">
          <div>
            <label htmlFor="gis-search" className="text-xs font-semibold text-ink block mb-1.5">
              Search City or Station
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted" />
              <input
                id="gis-search"
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="e.g. Anand Vihar, Bhopal..."
                className="h-8 w-full rounded-md border border-border bg-surface pl-8 pr-3 text-xs text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
              />
            </div>
            {searchResults.length > 0 && (
              <ul className="mt-1.5 max-h-40 overflow-y-auto rounded-md border border-border bg-surface divide-y divide-border text-xs">
                {searchResults.map((item) => (
                  <li key={`${item.entity_type}-${item.id}`}>
                    <button
                      type="button"
                      onClick={() => {
                        if (item.city_id) setSelectedCityId(item.city_id);
                        setSearchQuery('');
                      }}
                      className="w-full px-2.5 py-1.5 text-left hover:bg-surface-subtle"
                    >
                      <span className="font-medium text-ink block">{item.name}</span>
                      <span className="text-[11px] text-muted">{item.subtitle}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="space-y-2">
            <p className="flex items-center gap-1.5 text-xs font-semibold text-ink">
              <Layers className="h-3.5 w-3.5 text-accent" /> Raster Layer
            </p>
            {(
              [
                ['downscaled', 'AI Surface NO₂ (500 m, µg/m³)', Boolean(latestPred)],
                ['satellite', 'Satellite TROPOMI Column (mol/m²)', Boolean(latestSat)],
                ['uncertainty', 'Prediction Uncertainty (± µg/m³)', Boolean(latestPred)],
                ['none', 'Basemap Only', true],
              ] as const
            ).map(([val, label, available]) => (
              <label
                key={val}
                className={`flex items-center justify-between rounded-md border px-2.5 py-2 text-xs cursor-pointer ${
                  rasterMode === val ? 'border-accent bg-accent/5 text-ink' : 'border-border text-muted'
                } ${!available ? 'opacity-50' : ''}`}
              >
                <span className="flex items-center gap-2">
                  <input
                    type="radio"
                    name="raster-mode"
                    checked={rasterMode === val}
                    disabled={!available}
                    onChange={() => setRasterMode(val)}
                    className="accent-[#176B50]"
                  />
                  {label}
                </span>
              </label>
            ))}
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="font-medium text-ink">Raster Opacity</span>
              <span className="font-mono text-muted tabular-nums">{Math.round(opacity * 100)}%</span>
            </div>
            <input
              type="range"
              min={0.15}
              max={1}
              step={0.05}
              value={opacity}
              onChange={(e) => setOpacity(Number(e.target.value))}
              className="w-full accent-[#176B50]"
            />
          </div>

          <div className="space-y-2 border-t border-border pt-3 text-xs">
            <p className="font-semibold text-ink">Vector Overlays</p>
            <label className="flex items-center gap-2 text-muted cursor-pointer">
              <input type="checkbox" checked={showStations} onChange={(e) => setShowStations(e.target.checked)} className="accent-[#176B50]" />
              Monitoring Stations ({stations.length})
            </label>
            <label className="flex items-center gap-2 text-muted cursor-pointer">
              <input type="checkbox" checked={showHotspots} onChange={(e) => setShowHotspots(e.target.checked)} className="accent-[#176B50]" />
              Hotspot Polygons ({hotspots.length})
            </label>
            <label className="flex items-center gap-2 text-muted cursor-pointer">
              <input type="checkbox" checked={showBoundary} onChange={(e) => setShowBoundary(e.target.checked)} className="accent-[#176B50]" />
              Region Boundary
            </label>
          </div>

          {/* Separate Physical Unit Legend */}
          <div className="border-t border-border pt-3 text-xs">
            <p className="font-semibold text-ink mb-1.5">
              {rasterMode === 'satellite'
                ? 'Tropospheric NO₂ Column (mol/m²)'
                : rasterMode === 'uncertainty'
                  ? '80% Interval Half-Width (µg/m³)'
                  : 'Estimated Ground NO₂ (µg/m³)'}
            </p>
            <div
              className="h-2.5 w-full rounded"
              style={{
                background:
                  rasterMode === 'satellite'
                    ? 'linear-gradient(to right, #f1f5f9, #38bdf8, #0e7490, #1e3a8a, #581c87)'
                    : rasterMode === 'uncertainty'
                      ? 'linear-gradient(to right, #f7f8f5, #94a3b8, #334155)'
                      : 'linear-gradient(to right, #f0f9f4, #41ab8d, #f4c44e, #e87631, #b91c1c)',
              }}
            />
            <div className="mt-1 flex justify-between text-[10px] text-muted tabular-nums">
              {rasterMode === 'satellite' ? (
                <>
                  <span>40 µmol/m²</span>
                  <span>140</span>
                  <span>240+</span>
                </>
              ) : rasterMode === 'uncertainty' ? (
                <>
                  <span>±0</span>
                  <span>±15</span>
                  <span>±30 µg/m³</span>
                </>
              ) : (
                <>
                  <span>0</span>
                  <span>55</span>
                  <span>110+ µg/m³</span>
                </>
              )}
            </div>
          </div>

          {latestWeather && (
            <div className="border-t border-border pt-3 text-xs space-y-1">
              <p className="font-semibold text-ink">Latest Weather Context</p>
              <p className="text-muted tabular-nums">
                Temp: <strong className="text-ink">{latestWeather.temperature ?? '—'} °C</strong> · Wind:{' '}
                <strong className="text-ink">{latestWeather.wind_speed ?? '—'} m/s</strong>
              </p>
              <p className="text-muted tabular-nums">
                Humidity: <strong className="text-ink">{latestWeather.humidity ?? '—'}%</strong> · BLH:{' '}
                <strong className="text-ink">{latestWeather.boundary_layer_height ?? '—'} m</strong>
              </p>
            </div>
          )}
        </Card>

        {/* Main Interactive Map & Location Inspector */}
        <div className="lg:col-span-9 space-y-4 order-1 lg:order-2 min-w-0">
          <MapCanvas
            city={activeCity}
            stations={stations}
            hotspots={hotspots}
            rasterTileUrl={activeTileUrl}
            rasterOpacity={opacity}
            showStations={showStations}
            showHotspots={showHotspots}
            showBoundary={showBoundary}
            onMapClick={handleMapClick}
            onStationClick={(st) => {
              setSelectedStation(st);
              setClickedSample(null);
            }}
            heightClass="h-[340px] sm:h-[440px] lg:h-[560px]"
          />

          {/* Inspector Bar */}
          <Card className="p-4">
            {selectedStation ? (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <MapPin className="h-4 w-4 text-accent shrink-0" />
                    <h3 className="text-sm font-semibold text-ink">{selectedStation.name}</h3>
                    <StatusPill status="available" label={`Ground Station (${selectedStation.provider})`} />
                  </div>
                  <p className="mt-1 text-xs text-muted tabular-nums">
                    Coordinates: {selectedStation.latitude?.toFixed(4)}°N, {selectedStation.longitude?.toFixed(4)}°E ·
                    ID: {selectedStation.external_id}
                  </p>
                </div>
                <div className="text-left sm:text-right">
                  <p className="text-xs text-muted">Latest Recorded {pollutant}</p>
                  <p className="font-display text-xl font-semibold text-ink tabular-nums">
                    {selectedStation.latest_no2_ug_m3 != null ? `${selectedStation.latest_no2_ug_m3} µg/m³` : 'Unavailable'}
                  </p>
                </div>
              </div>
            ) : clickedCoords ? (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <MapPin className="h-4 w-4 text-teal shrink-0" />
                    <h3 className="text-sm font-semibold text-ink">
                      Sampled Grid Coordinate ({clickedCoords[1].toFixed(4)}°N, {clickedCoords[0].toFixed(4)}°E)
                    </h3>
                    <StatusPill status={clickedSample?.status === 'estimated' ? 'available' : 'no_data'} label="AI Estimate (Not Sensor)" />
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {clickedSample?.provenance_notice ||
                      'Run a downscaling job in the Downscaling Laboratory to sample 500 m estimates.'}
                  </p>
                </div>
                <div className="text-left sm:text-right">
                  <p className="text-xs text-muted">Estimated Surface NO₂</p>
                  <p className="font-display text-xl font-semibold text-ink tabular-nums">
                    {clickedSample?.estimated_no2_ug_m3 != null
                      ? `${clickedSample.estimated_no2_ug_m3} ± ${clickedSample.uncertainty_halfwidth_ug_m3 ?? '—'} µg/m³`
                      : 'Outside raster / unavailable'}
                  </p>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted">
                Click any monitoring station marker to inspect recorded station values, or click any location on
                the map to sample the AI-estimated 500 m pollution raster and its uncertainty interval.
              </p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
