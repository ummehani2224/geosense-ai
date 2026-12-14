import { create } from 'zustand';

import type { User } from '@/types/api';

interface AppState {
  user: User | null;
  accessToken: string | null;
  selectedCityId: number;
  pollutant: string;
  dateRangeDays: number;
  sidebarCollapsed: boolean;
  theme: 'light' | 'dark';
  setAuth: (user: User, accessToken: string, refreshToken: string, csrfToken: string) => void;
  setUser: (user: User | null) => void;
  clearAuth: () => void;
  setSelectedCityId: (cityId: number) => void;
  setPollutant: (pollutant: string) => void;
  setDateRangeDays: (days: number) => void;
  toggleSidebar: () => void;
  toggleTheme: () => void;
}

function readLocal(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export const useAppStore = create<AppState>((set) => ({
  user: null,
  accessToken: readLocal('geosense_access_token'),
  selectedCityId: 1,
  pollutant: 'NO2',
  dateRangeDays: 14,
  sidebarCollapsed: false,
  theme: (readLocal('geosense_theme') as 'light' | 'dark') || 'light',

  setAuth: (user, accessToken, refreshToken, csrfToken) => {
    try {
      localStorage.setItem('geosense_access_token', accessToken);
      localStorage.setItem('geosense_refresh_token', refreshToken);
      localStorage.setItem('geosense_csrf_token', csrfToken);
    } catch {
      // ignore storage errors in restricted environments
    }
    set({ user, accessToken });
  },

  setUser: (user) => set({ user }),

  clearAuth: () => {
    try {
      localStorage.removeItem('geosense_access_token');
      localStorage.removeItem('geosense_refresh_token');
      localStorage.removeItem('geosense_csrf_token');
    } catch {
      // ignore
    }
    set({ user: null, accessToken: null });
  },

  setSelectedCityId: (selectedCityId) => set({ selectedCityId }),
  setPollutant: (pollutant) => set({ pollutant }),
  setDateRangeDays: (dateRangeDays) => set({ dateRangeDays }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  toggleTheme: () =>
    set((s) => {
      const next = s.theme === 'light' ? 'dark' : 'light';
      try {
        localStorage.setItem('geosense_theme', next);
      } catch {
        // ignore
      }
      if (typeof document !== 'undefined') {
        document.documentElement.classList.toggle('dark', next === 'dark');
      }
      return { theme: next };
    }),
}));
