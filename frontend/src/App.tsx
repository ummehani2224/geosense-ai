import React, { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import { DashboardLayout } from '@/layouts/DashboardLayout';
import { AIReportStudioPage } from '@/pages/AIReportStudioPage';
import { AdminSettingsPage } from '@/pages/AdminSettingsPage';
import { AuthPage } from '@/pages/AuthPage';
import { CopilotPage } from '@/pages/CopilotPage';
import { DownscalingLabPage } from '@/pages/DownscalingLabPage';
import { ForecastingPage } from '@/pages/ForecastingPage';
import { GeospatialExplorerPage } from '@/pages/GeospatialExplorerPage';
import { GovernmentIntelligencePage } from '@/pages/GovernmentIntelligencePage';
import { HotspotIntelligencePage } from '@/pages/HotspotIntelligencePage';
import { KnowledgeBaseAdminPage } from '@/pages/KnowledgeBaseAdminPage';
import { LandingPage } from '@/pages/LandingPage';
import { OverviewDashboardPage } from '@/pages/OverviewDashboardPage';
import { PersonalHealthAdvisorPage } from '@/pages/PersonalHealthAdvisorPage';
import { ReportsAlertsPage } from '@/pages/ReportsAlertsPage';
import { ResearchPerformancePage } from '@/pages/ResearchPerformancePage';
import { SatelliteMonitoringPage } from '@/pages/SatelliteMonitoringPage';
import { useAppStore } from '@/stores/appStore';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const accessToken = useAppStore((s) => s.accessToken);
  if (!accessToken) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
};

export const App: React.FC = () => {
  const theme = useAppStore((s) => s.theme);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<AuthPage initialMode="login" />} />
          <Route path="/register" element={<AuthPage initialMode="register" />} />

          <Route
            path="/app"
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/app/overview" replace />} />
            <Route path="overview" element={<OverviewDashboardPage />} />
            <Route path="explorer" element={<GeospatialExplorerPage />} />
            <Route path="satellite" element={<SatelliteMonitoringPage />} />
            <Route path="downscaling" element={<DownscalingLabPage />} />
            <Route path="forecasting" element={<ForecastingPage />} />
            <Route path="hotspots" element={<HotspotIntelligencePage />} />
            <Route path="health" element={<PersonalHealthAdvisorPage />} />
            <Route path="government" element={<GovernmentIntelligencePage />} />
            <Route path="ai-reports" element={<AIReportStudioPage />} />
            <Route path="copilot" element={<CopilotPage />} />
            <Route path="research" element={<ResearchPerformancePage />} />
            <Route path="knowledge" element={<KnowledgeBaseAdminPage />} />
            <Route path="reports" element={<ReportsAlertsPage />} />
            <Route path="admin" element={<AdminSettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
};

export default App;
