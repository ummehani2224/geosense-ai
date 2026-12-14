import React, { useEffect } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Building2,
  ChevronLeft,
  ChevronRight,
  Compass,
  Flame,
  HeartPulse,
  Layers,
  LayoutDashboard,
  LogOut,
  Moon,
  Satellite,
  Settings,
  Sparkles,
  Sun,
  TrendingUp,
} from 'lucide-react';

import { BrandLogo } from '@/components/BrandLogo';
import { DemoBanner, StatusPill } from '@/components/ui/Primitives';
import { api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

const NAV_ITEMS = [
  { to: '/app/overview', label: 'Overview', icon: LayoutDashboard, adminOnly: false },
  { to: '/app/explorer', label: 'Geospatial Explorer', icon: Compass, adminOnly: false },
  { to: '/app/satellite', label: 'Satellite Monitoring', icon: Satellite, adminOnly: false },
  { to: '/app/downscaling', label: 'Downscaling Lab', icon: Layers, adminOnly: false },
  { to: '/app/forecasting', label: 'Forecast Intelligence', icon: TrendingUp, adminOnly: false },
  { to: '/app/hotspots', label: 'Pollution Hotspots', icon: Flame, adminOnly: false },
  { to: '/app/health', label: 'Personal Health Advisor', icon: HeartPulse, adminOnly: false },
  { to: '/app/government', label: 'Government Intelligence', icon: Building2, adminOnly: false },
  { to: '/app/ai-reports', label: 'AI Report Studio', icon: Sparkles, adminOnly: false },
  { to: '/app/copilot', label: 'GeoSense Copilot', icon: Bot, adminOnly: false },
  { to: '/app/research', label: 'Model Analytics', icon: BarChart3, adminOnly: false },
  { to: '/app/knowledge', label: 'Knowledge Base', icon: BookOpen, adminOnly: true },
  { to: '/app/reports', label: 'Alerts & Exports', icon: Bell, adminOnly: false },
  { to: '/app/admin', label: 'Settings', icon: Settings, adminOnly: false },
];

export const DashboardLayout: React.FC = () => {
  const navigate = useNavigate();
  const {
    user,
    setUser,
    clearAuth,
    selectedCityId,
    setSelectedCityId,
    pollutant,
    setPollutant,
    dateRangeDays,
    setDateRangeDays,
    sidebarCollapsed,
    toggleSidebar,
    theme,
    toggleTheme,
  } = useAppStore();

  const { data: cities = [] } = useQuery({
    queryKey: ['cities'],
    queryFn: api.listCities,
  });

  const { data: configStatus } = useQuery({
    queryKey: ['config-status'],
    queryFn: api.getConfigurationStatus,
  });

  useEffect(() => {
    if (cities.length > 0 && !cities.some((c) => c.id === selectedCityId)) {
      setSelectedCityId(cities[0].id);
    }
  }, [cities, selectedCityId, setSelectedCityId]);

  useEffect(() => {
    if (!user && localStorage.getItem('geosense_access_token')) {
      api
        .getMe()
        .then(setUser)
        .catch(() => clearAuth());
    }
  }, [user, setUser, clearAuth]);

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // ignore network error during logout
    }
    clearAuth();
    navigate('/login');
  };

  return (
    <div className="min-h-screen flex bg-bg text-ink">
      {/* Collapsible Sidebar */}
      <aside
        className={`sticky top-0 h-screen shrink-0 border-r border-border bg-surface flex flex-col transition-all duration-200 ${
          sidebarCollapsed ? 'w-16' : 'w-60'
        }`}
      >
        <div className="h-14 flex items-center justify-between px-3.5 border-b border-border">
          <NavLink to="/" className="overflow-hidden">
            <BrandLogo compact={sidebarCollapsed} />
          </NavLink>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="rounded-md p-1.5 text-muted hover:bg-surface-subtle hover:text-ink"
          >
            {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5" aria-label="Platform navigation">
          {NAV_ITEMS.filter((item) => !item.adminOnly || ['administrator', 'environmental_analyst'].includes(user?.role || '')).map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors ${
                  isActive
                    ? 'bg-accent/10 text-accent'
                    : 'text-muted hover:bg-surface-subtle hover:text-ink'
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!sidebarCollapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-border p-3">
          {!sidebarCollapsed && user && (
            <div className="mb-2 rounded-md bg-surface-subtle/70 px-2.5 py-2">
              <p className="truncate text-xs font-medium text-ink">{user.name}</p>
              <p className="truncate text-[11px] text-muted">{user.role.replace(/_/g, ' ')}</p>
            </div>
          )}
          <div className="flex items-center justify-between gap-1">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-muted hover:bg-surface-subtle hover:text-ink"
            >
              {theme === 'light' ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
              {!sidebarCollapsed && <span>{theme === 'light' ? 'Dark' : 'Light'}</span>}
            </button>
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Sign out"
              className="flex items-center gap-1.5 rounded-md px-2 py-1.5 text-xs text-muted hover:bg-surface-subtle hover:text-red-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              {!sidebarCollapsed && <span>Sign out</span>}
            </button>
          </div>
        </div>
      </aside>

      {/* Main Workspace */}
      <div className="flex-1 min-w-0 flex flex-col">
        <DemoBanner visible={Boolean(configStatus?.demo_mode)} />

        <header className="sticky top-0 z-20 h-14 border-b border-border bg-surface/95 backdrop-blur px-5 flex items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="sr-only" htmlFor="global-city-select">
              Select region
            </label>
            <select
              id="global-city-select"
              value={selectedCityId}
              onChange={(e) => setSelectedCityId(Number(e.target.value))}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
            >
              {cities.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.state})
                </option>
              ))}
            </select>

            <label className="sr-only" htmlFor="global-pollutant-select">
              Select pollutant
            </label>
            <select
              id="global-pollutant-select"
              value={pollutant}
              onChange={(e) => setPollutant(e.target.value)}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs font-medium text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
            >
              <option value="NO2">NO₂ (Primary)</option>
              <option value="PM2.5">PM2.5 (Optional)</option>
              <option value="PM10">PM10 (Optional)</option>
            </select>

            <label className="sr-only" htmlFor="global-range-select">
              Date window
            </label>
            <select
              id="global-range-select"
              value={dateRangeDays}
              onChange={(e) => setDateRangeDays(Number(e.target.value))}
              className="h-8 rounded-md border border-border bg-surface px-2.5 text-xs text-muted focus:outline-none focus:ring-2 focus:ring-accent/30"
            >
              <option value={7}>Last 7 days</option>
              <option value={14}>Last 14 days</option>
              <option value={30}>Last 30 days</option>
            </select>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-muted">
              <Activity className="h-3.5 w-3.5 text-accent" />
              <span>{configStatus?.database_backend === 'postgresql+postgis' ? 'PostGIS' : 'Local Dev DB'}</span>
            </span>
            {configStatus?.demo_mode && <StatusPill status="demo" label="Demo Mode" />}
          </div>
        </header>

        <main className="flex-1 p-5 lg:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
