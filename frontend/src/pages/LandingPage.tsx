import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowRight,
  Compass,
  Database,
  Flame,
  Layers,
  Radar,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';

import { BrandLogo } from '@/components/BrandLogo';
import { Button, Card } from '@/components/ui/Primitives';

const CAPABILITIES = [
  {
    icon: Layers,
    title: 'Multivariate Spatial Downscaling',
    description:
      'Combines Sentinel-5P tropospheric NO₂ column density with boundary-layer meteorology, elevation, NDVI, and road density to estimate surface NO₂ on a 500 m metric grid.',
  },
  {
    icon: TrendingUp,
    title: 'Multi-Horizon Forecasting (24h–72h)',
    description:
      'Strictly causal lag and rolling statistics paired with operational weather forecasts to project upcoming ground-level NO₂ with calibrated 80% prediction intervals.',
  },
  {
    icon: Flame,
    title: 'Hotspot & Anomaly Intelligence',
    description:
      'Metric-projected DBSCAN clustering and Isolation Forest anomaly detection highlight persistent elevated concentration zones without unsupported causal claims.',
  },
  {
    icon: ShieldCheck,
    title: 'Explainable AI & Rigorous Validation',
    description:
      'Station-grouped spatial cross-validation, chronological temporal holdout, SHAP feature attributions, and quantile uncertainty calibration exposed transparently.',
  },
];

const DATA_ATTRIBUTION = [
  {
    name: 'Copernicus Sentinel-5P TROPOMI',
    detail: 'Tropospheric NO₂ vertical column density (mol/m²), ~3.5 × 5.5 km native footprint via Google Earth Engine.',
  },
  {
    name: 'Copernicus Sentinel-2 & USGS SRTM',
    detail: 'Cloud-masked NDVI vegetation index (10 m native) and digital elevation covariates.',
  },
  {
    name: 'CPCB & OpenAQ v3 Ground Networks',
    detail: 'Validated ground-level NO₂ monitoring station measurements (µg/m³) for supervised training and validation.',
  },
  {
    name: 'Open-Meteo & Copernicus ERA5-Land',
    detail: 'Separate historical reanalysis meteorology for training and operational NWP forecasts for future horizons.',
  },
  {
    name: 'OpenStreetMap Contributors',
    detail: 'Cached road network density and built-up urban land-use proxies under ODbL 1.0.',
  },
];

export const LandingPage: React.FC = () => {
  const [sliderPct, setSliderPct] = useState(54);

  return (
    <div className="min-h-screen bg-bg text-ink">
      {/* Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-border bg-bg/90 backdrop-blur">
        <div className="mx-auto flex min-h-16 max-w-6xl items-center justify-between gap-2 px-4 sm:px-6 py-2">
          <BrandLogo />
          <nav className="hidden md:flex items-center gap-6 lg:gap-7 text-sm text-muted" aria-label="Primary navigation">
            <a href="#platform" className="hover:text-ink transition-colors">
              Platform
            </a>
            <a href="#technology" className="hover:text-ink transition-colors">
              Technology
            </a>
            <a href="#research" className="hover:text-ink transition-colors">
              Research
            </a>
            <a href="#data-sources" className="hover:text-ink transition-colors">
              Data Sources
            </a>
            <a href="#about" className="hover:text-ink transition-colors">
              About
            </a>
          </nav>
          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            <Link to="/login">
              <Button variant="ghost" size="sm" className="px-2.5 sm:px-3">
                Sign in
              </Button>
            </Link>
            <Link to="/app/overview">
              <Button size="sm" className="px-2.5 sm:px-3">
                <span className="hidden sm:inline">Explore Platform</span>
                <span className="sm:hidden">Explore</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="mx-auto max-w-6xl px-4 sm:px-6 pt-10 pb-14 sm:pt-16 sm:pb-20 lg:pt-24 lg:pb-24">
        <div className="grid gap-8 sm:gap-12 lg:grid-cols-12 lg:items-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-6"
          >
            <div className="inline-flex items-center gap-2 rounded-md border border-border bg-surface px-2.5 py-1 text-[11px] sm:text-xs font-medium text-accent">
              <Radar className="h-3.5 w-3.5 shrink-0" />
              <span>Inspired by ISRO SIH1734 · Satellite Air Quality Downscaling</span>
            </div>
            <h1 className="mt-4 sm:mt-5 font-display text-3xl sm:text-5xl lg:text-[52px] font-bold tracking-tight text-ink leading-[1.12] lg:leading-[1.08]">
              See pollution beyond the visible.
            </h1>
            <p className="mt-4 sm:mt-5 max-w-xl text-sm sm:text-base leading-relaxed text-muted">
              GeoSense AI transforms coarse satellite atmospheric column observations into calibrated
              500-metre ground-level NO₂ concentration estimates, 10-day AQI forecasts, and
              multi-agent environmental risk intelligence.
            </p>
            <div className="mt-6 sm:mt-8 flex flex-wrap items-center gap-3">
              <Link to="/app/overview" className="w-full sm:w-auto">
                <Button size="lg" className="w-full sm:w-auto">
                  Explore Platform <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <a href="#technology" className="w-full sm:w-auto">
                <Button variant="secondary" size="lg" className="w-full sm:w-auto">
                  View Technology
                </Button>
              </a>
            </div>
            <p className="mt-5 text-xs text-muted">
              Initial scope: <strong className="text-ink font-medium">Delhi NCR</strong> (primary
              validation region) and <strong className="text-ink font-medium">Bhopal</strong>{' '}
              (secondary demonstration region) — extensible to any urban basin.
            </p>
          </motion.div>

          {/* Interactive Conceptual Downscaling Preview */}
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, delay: 0.1 }}
            className="lg:col-span-6"
          >
            <Card className="overflow-hidden p-3 sm:p-4">
              <div className="flex flex-wrap items-center justify-between gap-1 pb-3 border-b border-border text-xs">
                <span className="font-medium text-ink">
                  Interactive Spatial Downscaling Preview
                </span>
                <span className="text-muted tabular-nums text-[11px]">500 m AI Grid vs. TROPOMI</span>
              </div>

              <div className="relative mt-3 h-56 sm:h-72 w-full overflow-hidden rounded-md border border-border bg-[#EBF2EE]">
                {/* Right layer: Fine 500m grid visual */}
                <svg viewBox="0 0 600 320" preserveAspectRatio="xMidYMid slice" className="h-full w-full" aria-label="Fine 500 metre estimated grid illustration">
                  <defs>
                    <pattern id="fineGrid" width="12" height="12" patternUnits="userSpaceOnUse">
                      <path d="M 12 0 L 0 0 0 12" fill="none" stroke="#142820" strokeOpacity="0.08" strokeWidth="0.7" />
                    </pattern>
                    <radialGradient id="plume1" cx="56%" cy="46%" r="36%">
                      <stop offset="0%" stopColor="#B91C1C" stopOpacity="0.78" />
                      <stop offset="45%" stopColor="#EA580C" stopOpacity="0.58" />
                      <stop offset="78%" stopColor="#F59E0B" stopOpacity="0.34" />
                      <stop offset="100%" stopColor="#176B50" stopOpacity="0.08" />
                    </radialGradient>
                    <radialGradient id="plume2" cx="28%" cy="62%" r="28%">
                      <stop offset="0%" stopColor="#D97706" stopOpacity="0.65" />
                      <stop offset="65%" stopColor="#0D9488" stopOpacity="0.28" />
                      <stop offset="100%" stopColor="#176B50" stopOpacity="0.05" />
                    </radialGradient>
                  </defs>
                  <rect width="600" height="320" fill="#EFF5F1" />
                  <rect width="600" height="320" fill="url(#plume1)" />
                  <rect width="600" height="320" fill="url(#plume2)" />
                  <rect width="600" height="320" fill="url(#fineGrid)" />
                  {/* Road corridor lines */}
                  <path d="M 40 250 Q 210 190 340 150 T 560 95" fill="none" stroke="#142820" strokeOpacity="0.22" strokeWidth="2" />
                  <path d="M 110 40 Q 240 140 360 195 T 530 280" fill="none" stroke="#142820" strokeOpacity="0.18" strokeWidth="1.5" />
                  {/* Station points */}
                  {[
                    [340, 148],
                    [285, 165],
                    [210, 196],
                    [420, 128],
                    [165, 130],
                  ].map(([cx, cy], i) => (
                    <g key={i}>
                      <circle cx={cx} cy={cy} r="5.5" fill="#176B50" stroke="#FFFFFF" strokeWidth="2" />
                    </g>
                  ))}
                </svg>

                {/* Left clipped layer: Coarse satellite grid visual (responsive clip-path for all screen widths) */}
                <div
                  className="absolute inset-0 overflow-hidden"
                  style={{ clipPath: `inset(0 ${100 - sliderPct}% 0 0)` }}
                >
                  <svg viewBox="0 0 600 320" preserveAspectRatio="xMidYMid slice" className="h-full w-full" aria-label="Coarse satellite column grid illustration">
                    <rect width="600" height="320" fill="#E6EEF2" />
                    {[0, 1, 2, 3, 4, 5, 6, 7].map((col) =>
                      [0, 1, 2, 3].map((row) => {
                        const dx = col - 4.2;
                        const dy = row - 1.6;
                        const dist = Math.sqrt(dx * dx + dy * dy);
                        const opacity = Math.max(0.12, 0.72 - dist * 0.14);
                        return (
                          <rect
                            key={`${col}-${row}`}
                            x={col * 75}
                            y={row * 80}
                            width="74"
                            height="79"
                            fill="#0E7490"
                            fillOpacity={opacity}
                            stroke="#FFFFFF"
                            strokeOpacity="0.65"
                            strokeWidth="1"
                          />
                        );
                      })
                    )}
                  </svg>
                </div>
                <div
                  className="pointer-events-none absolute inset-y-0 w-0.5 bg-[#142820]"
                  style={{ left: `${sliderPct}%` }}
                />

                <span className="absolute left-2 sm:left-3 top-2 sm:top-3 rounded bg-surface/95 px-1.5 sm:px-2 py-0.5 sm:py-1 text-[10px] sm:text-[11px] font-medium text-ink shadow-sm border border-border">
                  Sentinel-5P (mol/m²) · ~3.5×5.5 km
                </span>
                <span className="absolute right-2 sm:right-3 bottom-2 sm:bottom-3 rounded bg-surface/95 px-1.5 sm:px-2 py-0.5 sm:py-1 text-[10px] sm:text-[11px] font-medium text-accent shadow-sm border border-border">
                  AI Surface (µg/m³) · 500 m
                </span>
              </div>

              <div className="mt-3 flex items-center gap-3">
                <label htmlFor="hero-compare-slider" className="text-xs text-muted whitespace-nowrap">
                  Compare layers
                </label>
                <input
                  id="hero-compare-slider"
                  type="range"
                  min={15}
                  max={85}
                  value={sliderPct}
                  onChange={(e) => setSliderPct(Number(e.target.value))}
                  className="w-full accent-[#176B50]"
                />
                <span className="text-xs font-mono text-muted tabular-nums w-9 text-right">{sliderPct}%</span>
              </div>
              <p className="mt-2 text-[11px] text-muted">
                Note: Satellite column density (mol/m²) and ground-level concentration (µg/m³) measure
                distinct physical quantities and use separate scales in the Downscaling Laboratory.
              </p>
            </Card>
          </motion.div>
        </div>
      </section>

      {/* Platform Capabilities */}
      <section id="platform" className="border-t border-border bg-surface py-12 sm:py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-accent">Platform Capabilities</p>
            <h2 className="mt-2 font-display text-2xl sm:text-3xl font-semibold text-ink">
              End-to-end geospatial and atmospheric machine learning
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-muted">
              Designed for environmental researchers, municipal air-quality analysts, and public-health
              planners who require reproducible, scientifically defensible outputs.
            </p>
          </div>

          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {CAPABILITIES.map(({ icon: Icon, title, description }) => (
              <Card key={title} className="p-5 bg-bg/40">
                <div className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surface text-accent">
                  <Icon className="h-4 w-4" />
                </div>
                <h3 className="mt-4 font-display text-base font-semibold text-ink">{title}</h3>
                <p className="mt-2 text-xs leading-relaxed text-muted">{description}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Technology & Downscaling Methodology */}
      <section id="technology" className="border-t border-border py-12 sm:py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 grid gap-8 sm:gap-10 lg:grid-cols-12">
          <div className="lg:col-span-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-accent">Spatial Downscaling</p>
            <h2 className="mt-2 font-display text-2xl sm:text-3xl font-semibold text-ink">
              Why physical covariates matter more than naive interpolation
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-muted">
              Sentinel-5P TROPOMI observes the total tropospheric NO₂ column at ~3.5 × 5.5 km native
              footprint, whereas ground monitoring stations measure surface concentration (µg/m³) at
              isolated points. Direct scalar conversion is physically invalid.
            </p>
            <p className="mt-3 text-sm leading-relaxed text-muted">
              GeoSense AI learns the nonlinear relationship across matched station observations using
              boundary-layer height, wind transport, vegetation cover (NDVI), topography, and urban
              road density—benchmarked against climatology, satellite-only regression, and IDW surface
              interpolation baselines.
            </p>
          </div>
          <div id="research" className="lg:col-span-7 grid gap-4 sm:grid-cols-2">
            {[
              {
                step: '01 · Multi-Source Alignment',
                text: 'Reprojects regions to local UTM for metric 500 m grids, applies cloud/QA filters, and aligns UTC timestamps without future leakage.',
              },
              {
                step: '02 · Grouped Spatial CV',
                text: 'Evaluates Random Forest, XGBoost, and LightGBM on held-out monitoring stations (GroupKFold) and chronological temporal splits.',
              },
              {
                step: '03 · Quantile Uncertainty',
                text: 'Produces 10th–90th percentile prediction intervals alongside every fine-grid GeoTIFF so uncertainty is visible on the map.',
              },
              {
                step: '04 · Explainable Outputs',
                text: 'Computes SHAP global feature attributions and exports audit-ready PDF, CSV, GeoJSON, and GeoTIFF environmental reports.',
              },
            ].map((card) => (
              <Card key={card.step} className="p-5">
                <span className="font-mono text-xs font-semibold text-teal">{card.step}</span>
                <p className="mt-2 text-xs leading-relaxed text-muted">{card.text}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* Data Sources */}
      <section id="data-sources" className="border-t border-border bg-surface py-12 sm:py-20">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-accent">Provenance & Attribution</p>
              <h2 className="mt-2 font-display text-2xl sm:text-3xl font-semibold text-ink">
                Open scientific Earth observation & ground data
              </h2>
            </div>
            <Link to="/app/explorer">
              <Button variant="secondary" size="sm">
                <Compass className="h-3.5 w-3.5" /> Open GIS Explorer
              </Button>
            </Link>
          </div>

          <div className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {DATA_ATTRIBUTION.map((src) => (
              <Card key={src.name} className="p-4">
                <div className="flex items-center gap-2 text-accent">
                  <Database className="h-3.5 w-3.5 shrink-0" />
                  <h3 className="text-sm font-semibold text-ink">{src.name}</h3>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-muted">{src.detail}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      {/* About & Footer */}
      <footer id="about" className="border-t border-border bg-bg py-10 sm:py-12">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div>
            <BrandLogo />
            <p className="mt-2 max-w-md text-xs text-muted leading-relaxed">
              GeoSense AI — Intelligence beyond the visible. Final-year B.Tech CSE (AI/ML) Major
              Project inspired by ISRO Smart India Hackathon 2024 Problem Statement SIH1734.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-5 text-xs text-muted">
            <Link to="/login" className="hover:text-ink">
              Sign in
            </Link>
            <Link to="/app/overview" className="hover:text-ink">
              Dashboard
            </Link>
            <Link to="/app/downscaling" className="hover:text-ink">
              Downscaling Lab
            </Link>
            <Link to="/app/research" className="hover:text-ink">
              Model Evaluation
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
};
