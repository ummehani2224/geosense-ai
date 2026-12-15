import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { MapCanvas } from '@/components/MapCanvas';
import { DemoBanner, EmptyState, StatusPill } from '@/components/ui/Primitives';
import { DashboardLayout } from '@/layouts/DashboardLayout';
import { AIReportStudioPage } from '@/pages/AIReportStudioPage';
import { AuthPage } from '@/pages/AuthPage';
import { CopilotPage } from '@/pages/CopilotPage';
import { ForecastingPage } from '@/pages/ForecastingPage';
import { LandingPage } from '@/pages/LandingPage';
import { PersonalHealthAdvisorPage } from '@/pages/PersonalHealthAdvisorPage';
import { api } from '@/services/apiClient';

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('GeoSense AI Frontend Core & Upgrade Suite', () => {
  it('renders editorial landing page with required headline and CTAs', () => {
    wrap(<LandingPage />);
    expect(screen.getByText(/See pollution beyond the visible\./i)).toBeInTheDocument();
    expect(screen.getAllByText(/Explore Platform/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/View Technology/i)).toBeInTheDocument();
  });

  it('validates login form inputs and rejects short passwords', async () => {
    wrap(<AuthPage initialMode="login" />);
    const emailInput = screen.getByLabelText(/Email address/i);
    const pwdInput = screen.getByLabelText(/Password/i);
    fireEvent.change(emailInput, { target: { value: 'invalid-email' } });
    fireEvent.change(pwdInput, { target: { value: '123' } });
    const submitBtn = screen
      .getAllByRole('button', { name: /^Sign in$/i })
      .find((b) => b.getAttribute('type') === 'submit');
    expect(submitBtn).toBeTruthy();
    fireEvent.click(submitBtn!);

    await waitFor(() => {
      expect(screen.getByText(/Enter a valid email address/i)).toBeInTheDocument();
      expect(screen.getByText(/Password must be at least 8 characters/i)).toBeInTheDocument();
    });
  });

  it('renders explicit Demonstration Mode banner and honest empty states', () => {
    render(
      <>
        <DemoBanner visible={true} />
        <EmptyState title="No observations ingested" description="Connect data sources." />
        <StatusPill status="model_not_trained" />
      </>
    );
    expect(screen.getByText(/Demonstration Mode Active/i)).toBeInTheDocument();
    expect(screen.getByText(/No observations ingested/i)).toBeInTheDocument();
    expect(screen.getByText(/model not trained/i)).toBeInTheDocument();
  });

  it('renders MapCanvas gracefully when WebGL is unavailable in jsdom', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    render(<MapCanvas city={null} stations={[]} hotspots={[]} />);
    expect(
      screen.queryByText(/MapLibre GL Canvas Fallback/i) ||
        screen.queryByLabelText(/Interactive environmental map/i)
    ).toBeTruthy();
  });

  it('renders 10-Day Forecast Intelligence dashboard with daily cards and CPCB AQI details', async () => {
    vi.spyOn(api, 'listCities').mockResolvedValue([
      {
        id: 1,
        name: 'Delhi NCR',
        state: 'Delhi',
        country: 'India',
        timezone: 'Asia/Kolkata',
        center: null,
        boundary: null,
        bounds: null,
        station_count: 8,
        is_primary_region: true,
      },
    ]);
    vi.spyOn(api, 'get10DayForecast').mockResolvedValue({
      status: 'available',
      run_id: 1,
      city_id: 1,
      city_name: 'Delhi NCR',
      state: 'Delhi',
      pollutant: 'NO2',
      horizon: '10d',
      max_days: 10,
      issued_at: '2026-12-14T00:00:00Z',
      model_version: 'fcst10d_test',
      model_type: 'lightgbm',
      data_source: 'GeoSense Demonstration Synthetic Dataset',
      input_data_freshness: '2026-12-14T00:00:00Z',
      validation_status: 'validated',
      is_demonstration_data: true,
      aqi_supported: true,
      aqi_unavailable_reason: null,
      current_aqi: {
        aqi_available: true,
        overall_aqi: 215,
        category: 'Poor',
        health_impact: 'Breathing discomfort on prolonged exposure.',
        dominant_pollutant: 'PM2.5',
        sub_indices: {},
        available_pollutants: ['NO2', 'PM2.5', 'PM10'],
        insufficiency_reason: null,
      },
      summary: {
        highest_pollution_day: {
          id: 1,
          valid_date: '2026-12-16',
          valid_at: '2026-12-16T00:00:00Z',
          horizon_days: 2,
          horizon_hours: 48,
          pollutant: 'NO2',
          predicted_concentration: 74.2,
          lower_bound: 62.0,
          upper_bound: 86.4,
          uncertainty_halfwidth: 12.2,
          uncertainty_level: 'low',
          unit: 'ug/m3',
          aqi: 235,
          aqi_category: 'Poor',
          pollutant_sub_index: 93,
          dominant_pollutant: 'PM2.5',
          pollutant_breakdown: {},
          weather: { temperature: 21.2, wind_speed: 2.1 },
          has_hourly_weather: true,
          hourly_weather: [],
          precaution: 'Reduce strenuous outdoor exertion.',
        },
        lowest_pollution_day: null,
        trend_direction: 'increasing',
        trend_delta_pct: 6.4,
        high_risk_day_count: 1,
        confidence_label: 'Moderate',
      },
      high_risk_periods: [],
      daily_forecasts: [
        {
          id: 1,
          valid_date: '2026-12-15',
          valid_at: '2026-12-15T00:00:00Z',
          horizon_days: 1,
          horizon_hours: 24,
          pollutant: 'NO2',
          predicted_concentration: 68.5,
          lower_bound: 58.1,
          upper_bound: 78.9,
          uncertainty_halfwidth: 10.4,
          uncertainty_level: 'low',
          unit: 'ug/m3',
          aqi: 210,
          aqi_category: 'Poor',
          pollutant_sub_index: 86,
          dominant_pollutant: 'PM2.5',
          pollutant_breakdown: {},
          weather: { temperature: 20.5, wind_speed: 2.3 },
          has_hourly_weather: true,
          hourly_weather: [],
          precaution: 'Reduce prolonged outdoor exertion.',
        },
      ],
      pollutant_contributions: [
        { pollutant: 'NO2', mean_predicted_concentration: 68.5, unit: 'ug/m3', mean_sub_index: 86, category: 'Satisfactory' },
      ],
      validation_metrics: {
        mean_mae: 5.4,
        mean_rmse: 7.2,
        mean_r2: 0.62,
        mean_interval_coverage_80pct: 0.81,
        methodology: 'Direct Multi-Horizon Forecasting',
        uncertainty_notice: 'Uncertainty widens over longer horizons.',
      },
    });
    vi.spyOn(api, 'getForecastMetrics').mockResolvedValue({
      status: 'available',
      city_id: 1,
      pollutant: 'NO2',
      model_version: 'fcst10d_test',
      by_model: [
        {
          model_type: 'lightgbm',
          model_name: 'LightGBM',
          horizons_evaluated: 10,
          mean_mae: 5.4,
          mean_rmse: 7.2,
          mean_r2: 0.62,
          mean_mbe: -0.2,
          mean_interval_coverage: 0.81,
          selected_horizons_count: 6,
        },
      ],
      by_horizon: [],
    });
    vi.spyOn(api, 'getAirQualityHistory').mockResolvedValue({
      city_id: 1,
      pollutant: 'NO2',
      unit: 'ug/m3',
      data_status: 'available',
      is_demonstration_data: true,
      points: [],
    });

    wrap(<ForecastingPage />);
    await waitFor(() => {
      expect(screen.getByText(/10-Day AQI Forecast Intelligence/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Day \+1/i).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByText(/Rolling-Origin Backtesting Model Comparison/i)).toBeInTheDocument();
    });
  });

  it('renders Personal Health Advisor preferences and mandatory medical disclaimer', async () => {
    vi.spyOn(api, 'getHealthPreferences').mockResolvedValue({
      configured: false,
      age_group: null,
      preferred_city_id: null,
      preferred_locality: null,
      outdoor_activities: ['Walking'],
      commute_pattern: null,
      exercise_preference: null,
      typical_outdoor_hours: 1,
      respiratory_sensitivity: false,
      asthma_or_respiratory_condition: false,
      cardiovascular_sensitivity: false,
      pregnancy_disclosed: false,
      llm_personalization_consent: false,
    });
    vi.spyOn(api, 'getHealthAdvisory').mockResolvedValue({
      city_id: 1,
      city_name: 'Delhi NCR',
      generated_at: '2026-12-14T00:00:00Z',
      data_freshness: '2026-12-14T00:00:00Z',
      is_demonstration_data: true,
      llm_status: 'not_configured',
      medical_disclaimer: 'Informational preventive guidance only; not medical advice.',
      urgent_care_notice: 'Seek urgent emergency medical attention for chest pain or severe breathing difficulty.',
      current_conditions: {},
      daily_precautions: [],
      indoor_air_guidance: ['Use true HEPA filtration where available.'],
      mask_guidance: ['Use a properly sealed N95/FFP2 respirator outdoors.'],
      personal_exposure_tips: ['Avoid congested traffic corridors.'],
      emission_reduction_actions: ['Use public transit when practical.'],
      ai_synthesis: null,
      citations: [],
    });

    wrap(<PersonalHealthAdvisorPage />);
    await waitFor(() => {
      expect(screen.getByText(/Personal Health Advisor/i)).toBeInTheDocument();
      expect(screen.getByText(/Informational preventive guidance only/i)).toBeInTheDocument();
      expect(screen.getByText(/Individual Emission Reduction Actions/i)).toBeInTheDocument();
    });
  });

  it('renders AI Report Studio builder and executes report generation workflow', async () => {
    vi.spyOn(api, 'listCities').mockResolvedValue([
      {
        id: 1,
        name: 'Delhi NCR',
        state: 'Delhi',
        country: 'India',
        timezone: 'Asia/Kolkata',
        center: null,
        boundary: null,
        bounds: null,
        station_count: 8,
        is_primary_region: true,
      },
    ]);
    vi.spyOn(api, 'listAIReports').mockResolvedValue({ items: [] });
    vi.spyOn(api, 'generateAIReport').mockResolvedValue({
      id: 42,
      city_id: 1,
      city_name: 'Delhi NCR',
      report_type: 'comprehensive',
      pollutant: 'NO2',
      observation_date: '2026-12-14',
      forecast_horizon_days: 10,
      status: 'completed',
      title: 'GeoSense AI Comprehensive Environmental Research Report — Delhi NCR',
      model_version: 'fcst10d_test',
      forecast_issue_timestamp: '2026-12-14T00:00:00Z',
      llm_status: 'not_configured',
      generation_latency_ms: 145,
      created_at: '2026-12-14T00:00:00Z',
      completed_at: '2026-12-14T00:00:01Z',
      pdf_url: '/api/v1/ai-reports/42/pdf',
      sections: [
        {
          id: 1,
          section_code: 'A',
          title: 'Executive Summary',
          content_markdown: 'Verified executive summary for Delhi NCR.',
          structured_data: null,
          status: 'completed',
          agent_name: 'master_report_agent',
          updated_at: '2026-12-14T00:00:01Z',
        },
      ],
      citations: [
        {
          id: 1,
          citation_number: 1,
          document_id: 1,
          document_title: 'WHO Global Air Quality Guidelines (2021)',
          organization: 'WHO',
          publication_date: '2021-09-22',
          source_url: 'https://www.who.int',
          page_number: null,
          section_heading: 'AQG Levels',
          snippet: 'PM2.5 24h limit is 15 ug/m3',
        },
      ],
      agent_logs: [
        { agent_name: 'master_report_agent', status: 'completed', duration_ms: 12, error_message: null, executed_at: '2026-12-14T00:00:01Z' },
      ],
      report_metadata: null,
    });

    wrap(<AIReportStudioPage />);
    fireEvent.click(screen.getByRole('button', { name: /Generate Multi-Agent Report/i }));

    await waitFor(() => {
      expect(screen.getByText(/GeoSense AI Comprehensive Environmental Research Report/i)).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Download PDF/i })).toBeInTheDocument();
      expect(screen.getByText(/WHO Global Air Quality Guidelines/i)).toBeInTheDocument();
    });
  });

  it('renders RAG Copilot, sends a prompt, and opens clickable Source Citation Drawer', async () => {
    vi.spyOn(api, 'getConfigurationStatus').mockResolvedValue({
      app_name: 'GeoSense AI',
      environment: 'development',
      demo_mode: true,
      database_backend: 'sqlite_local_fallback',
      storage_backend: 'local',
      warnings: [],
      services: { geosense_copilot_groq: { status: 'not_configured', enabled: false, missing_fields: ['GROQ_API_KEY'] } },
    });
    vi.spyOn(api, 'listCopilotConversations').mockResolvedValue({ items: [] });
    vi.spyOn(api, 'chatRagCopilot').mockResolvedValue({
      conversation_id: 7,
      message_id: 14,
      status: 'not_configured',
      route_type: 'standards_rag',
      reply: 'Verified WHO 2021 NO2 24-hour guideline is 25 ug/m3.',
      citations: [
        {
          citation_number: 1,
          document_title: 'WHO Global Air Quality Guidelines (2021)',
          organization: 'World Health Organization',
          jurisdiction: 'Global',
          source_url: 'https://www.who.int/publications/i/item/9789240034228',
          snippet: 'NO2 24-hour mean guideline level is 25 ug/m3.',
        },
      ],
      tools_used: ['query_router:standards_rag', 'rag_hybrid_search'],
      model: null,
      disclaimer: 'Informational only.',
    });

    wrap(<CopilotPage />);
    const input = screen.getByLabelText(/Ask GeoSense Copilot/i);
    fireEvent.change(input, { target: { value: 'What do WHO guidelines recommend?' } });
    fireEvent.click(screen.getByRole('button', { name: /Send/i }));

    await waitFor(() => {
      expect(screen.getByText(/Verified WHO 2021 NO2 24-hour guideline/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /\[1\] WHO Global Air Quality Guidelines/i }));
    await waitFor(() => {
      expect(screen.getByRole('dialog', { name: /Source Citation Drawer/i })).toBeInTheDocument();
      expect(screen.getByText(/World Health Organization/i)).toBeInTheDocument();
    });
  });

  it('opens and closes the responsive mobile navigation drawer in DashboardLayout', async () => {
    vi.spyOn(api, 'listCities').mockResolvedValue([
      {
        id: 1,
        name: 'Delhi NCR',
        state: 'Delhi',
        country: 'India',
        timezone: 'Asia/Kolkata',
        center: null,
        boundary: null,
        bounds: null,
        station_count: 8,
        is_primary_region: true,
      },
    ]);
    vi.spyOn(api, 'getConfigurationStatus').mockResolvedValue({
      app_name: 'GeoSense AI',
      environment: 'development',
      demo_mode: false,
      database_backend: 'sqlite_local_fallback',
      storage_backend: 'local',
      warnings: [],
      services: {},
    });

    wrap(<DashboardLayout />);
    const openBtn = screen.getByRole('button', { name: /Open navigation menu/i });
    fireEvent.click(openBtn);

    const dialog = await screen.findByRole('dialog', { name: /Navigation menu/i });
    expect(dialog).toBeInTheDocument();

    const closeBtn = screen.getByRole('button', { name: /Close navigation menu/i });
    fireEvent.click(closeBtn);

    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: /Navigation menu/i })).not.toBeInTheDocument();
    });
  });
});
