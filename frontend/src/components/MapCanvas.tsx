import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

import type { City, Hotspot, Station } from '@/types/api';

const DEFAULT_STYLE =
  import.meta.env.VITE_MAP_STYLE_URL ||
  'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json';

export interface MapCanvasProps {
  city?: City | null;
  stations?: Station[];
  hotspots?: Hotspot[];
  rasterTileUrl?: string | null;
  rasterOpacity?: number;
  showStations?: boolean;
  showHotspots?: boolean;
  showBoundary?: boolean;
  heightClass?: string;
  onMapClick?: (lon: number, lat: number) => void;
  onStationClick?: (station: Station) => void;
  syncView?: { center: [number, number]; zoom: number } | null;
  onViewMove?: (center: [number, number], zoom: number) => void;
  className?: string;
}

export const MapCanvas: React.FC<MapCanvasProps> = ({
  city,
  stations = [],
  hotspots = [],
  rasterTileUrl,
  rasterOpacity = 0.72,
  showStations = true,
  showHotspots = true,
  showBoundary = true,
  heightClass = 'h-[420px]',
  onMapClick,
  onStationClick,
  syncView,
  onViewMove,
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [mapReady, setMapReady] = useState(false);
  const [webglError, setWebglError] = useState<string | null>(null);

  const centerCoords: [number, number] =
    city?.center && Array.isArray((city.center as { coordinates?: unknown }).coordinates)
      ? ((city.center as { coordinates: [number, number] }).coordinates as [number, number])
      : [77.209, 28.6139];

  useEffect(() => {
    if (!containerRef.current) return;
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: containerRef.current,
        style: DEFAULT_STYLE,
        center: centerCoords,
        zoom: 10.2,
        attributionControl: { compact: true },
      });
    } catch (err) {
      setWebglError(err instanceof Error ? err.message : 'Interactive WebGL map unavailable in this environment.');
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right');
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 100, unit: 'metric' }), 'bottom-left');

    map.on('load', () => setMapReady(true));
    map.on('click', (e) => {
      onMapClick?.(Number(e.lngLat.lng.toFixed(5)), Number(e.lngLat.lat.toFixed(5)));
    });
    map.on('moveend', () => {
      if (!onViewMove) return;
      const c = map.getCenter();
      onViewMove([c.lng, c.lat], map.getZoom());
    });

    mapRef.current = map;

    const ro =
      typeof ResizeObserver !== 'undefined' && containerRef.current
        ? new ResizeObserver(() => {
            map.resize();
          })
        : null;
    if (ro && containerRef.current) ro.observe(containerRef.current);

    return () => {
      ro?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Recenter when city changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !city) return;
    if (city.bounds && city.bounds.length === 4) {
      map.fitBounds(
        [
          [city.bounds[0], city.bounds[1]],
          [city.bounds[2], city.bounds[3]],
        ],
        { padding: 36, duration: 500 }
      );
    } else {
      map.flyTo({ center: centerCoords, zoom: 10.5, duration: 500 });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [city?.id]);

  // Synchronized view support for Downscaling Laboratory
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !syncView) return;
    const c = map.getCenter();
    if (
      Math.abs(c.lng - syncView.center[0]) > 0.0005 ||
      Math.abs(c.lat - syncView.center[1]) > 0.0005 ||
      Math.abs(map.getZoom() - syncView.zoom) > 0.02
    ) {
      map.jumpTo({ center: syncView.center, zoom: syncView.zoom });
    }
  }, [syncView]);

  // City boundary & hotspot polygons
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const removeIfExists = (layerId: string, sourceId?: string) => {
      if (map.getLayer(layerId)) map.removeLayer(layerId);
      if (sourceId && map.getSource(sourceId)) map.removeSource(sourceId);
    };

    removeIfExists('city-boundary-line', 'city-boundary');
    if (showBoundary && city?.boundary) {
      map.addSource('city-boundary', {
        type: 'geojson',
        data: {
          type: 'Feature',
          properties: { name: city.name },
          geometry: city.boundary as unknown as GeoJSON.Geometry,
        },
      });
      map.addLayer({
        id: 'city-boundary-line',
        type: 'line',
        source: 'city-boundary',
        paint: {
          'line-color': '#176B50',
          'line-width': 2,
          'line-dasharray': [3, 2],
        },
      });
    }

    removeIfExists('hotspots-fill');
    removeIfExists('hotspots-outline', 'hotspots-src');
    if (showHotspots && hotspots.length > 0) {
      map.addSource('hotspots-src', {
        type: 'geojson',
        data: {
          type: 'FeatureCollection',
          features: hotspots.map((h) => ({
            type: 'Feature',
            properties: { id: h.id, intensity: h.intensity, severity: h.severity },
            geometry: h.geometry as unknown as GeoJSON.Geometry,
          })),
        },
      });
      map.addLayer({
        id: 'hotspots-fill',
        type: 'fill',
        source: 'hotspots-src',
        paint: {
          'fill-color': '#DC2626',
          'fill-opacity': 0.2,
        },
      });
      map.addLayer({
        id: 'hotspots-outline',
        type: 'line',
        source: 'hotspots-src',
        paint: {
          'line-color': '#B91C1C',
          'line-width': 2,
        },
      });
    }
  }, [mapReady, city, hotspots, showBoundary, showHotspots]);

  // Raster XYZ tile overlay
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    if (map.getLayer('geosense-raster-layer')) map.removeLayer('geosense-raster-layer');
    if (map.getSource('geosense-raster-src')) map.removeSource('geosense-raster-src');

    if (rasterTileUrl) {
      map.addSource('geosense-raster-src', {
        type: 'raster',
        tiles: [rasterTileUrl],
        tileSize: 256,
      });
      map.addLayer({
        id: 'geosense-raster-layer',
        type: 'raster',
        source: 'geosense-raster-src',
        paint: { 'raster-opacity': rasterOpacity },
      });
    }
  }, [mapReady, rasterTileUrl, rasterOpacity]);

  // Monitoring station markers
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];
    if (!showStations) return;

    stations.forEach((st) => {
      if (st.longitude == null || st.latitude == null) return;
      const el = document.createElement('button');
      el.type = 'button';
      el.title = `${st.name}${st.latest_no2_ug_m3 != null ? ` · ${st.latest_no2_ug_m3} µg/m³` : ''}`;
      el.className =
        'h-3.5 w-3.5 rounded-full border-2 border-white bg-[#176B50] shadow-md transition-transform hover:scale-125 focus:outline-none focus:ring-2 focus:ring-[#0D9488]';
      if (st.latest_no2_ug_m3 != null) {
        if (st.latest_no2_ug_m3 >= 70) el.style.backgroundColor = '#B91C1C';
        else if (st.latest_no2_ug_m3 >= 50) el.style.backgroundColor = '#D97706';
        else el.style.backgroundColor = '#176B50';
      }
      el.addEventListener('click', (ev) => {
        ev.stopPropagation();
        onStationClick?.(st);
      });
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([st.longitude, st.latitude])
        .addTo(map);
      markersRef.current.push(marker);
    });
  }, [stations, showStations, onStationClick]);

  if (webglError) {
    return (
      <div
        className={`flex flex-col items-center justify-center rounded-lg border border-border bg-surface-subtle p-6 text-center ${heightClass} ${className}`}
      >
        <p className="text-sm font-medium text-ink">MapLibre GL Canvas Fallback</p>
        <p className="mt-1 text-xs text-muted">
          Region: {city?.name || 'Delhi NCR'} · {stations.length} stations · {hotspots.length} hotspots
        </p>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      aria-label={`Interactive environmental map for ${city?.name || 'selected region'}`}
      className={`relative w-full overflow-hidden rounded-lg border border-border ${heightClass} ${className}`}
    />
  );
};
