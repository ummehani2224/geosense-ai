import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { FlaskConical, Lock, Mail, User as UserIcon } from 'lucide-react';

import { BrandLogo } from '@/components/BrandLogo';
import { Button, Card } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
});

const registerSchema = loginSchema.extend({
  name: z.string().min(2, 'Full name is required'),
  role: z.enum(['viewer', 'researcher', 'environmental_analyst']),
});

type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;

export const AuthPage: React.FC<{ initialMode?: 'login' | 'register' }> = ({ initialMode = 'login' }) => {
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const setAuth = useAppStore((s) => s.setAuth);

  const loginForm = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const registerForm = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { name: '', email: '', password: '', role: 'researcher' },
  });

  const handleLogin = async (values: LoginValues) => {
    setServerError(null);
    setSubmitting(true);
    try {
      const res = await api.login(values);
      setAuth(res.user, res.access_token, res.refresh_token, res.csrf_token);
      navigate('/app/overview');
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : 'Unable to sign in. Verify backend connectivity.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegister = async (values: RegisterValues) => {
    setServerError(null);
    setSubmitting(true);
    try {
      const res = await api.register(values);
      setAuth(res.user, res.access_token, res.refresh_token, res.csrf_token);
      navigate('/app/overview');
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : 'Registration failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemoAccount = (email: string, password: string) => {
    setMode('login');
    loginForm.setValue('email', email);
    loginForm.setValue('password', password);
  };

  return (
    <div className="min-h-screen bg-bg flex flex-col justify-center px-4 py-12">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-6 text-center">
          <Link to="/" className="inline-block">
            <BrandLogo />
          </Link>
          <h1 className="mt-4 font-display text-2xl font-semibold text-ink">
            {mode === 'login' ? 'Sign in to GeoSense AI' : 'Create a workspace account'}
          </h1>
          <p className="mt-1 text-xs text-muted">
            Role-based access for viewers, researchers, environmental analysts, and administrators.
          </p>
        </div>

        <Card className="p-6">
          <div className="mb-5 grid grid-cols-2 rounded-md border border-border bg-surface-subtle p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setServerError(null);
              }}
              className={`rounded py-1.5 transition-colors ${
                mode === 'login' ? 'bg-surface text-ink shadow-sm' : 'text-muted'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setServerError(null);
              }}
              className={`rounded py-1.5 transition-colors ${
                mode === 'register' ? 'bg-surface text-ink shadow-sm' : 'text-muted'
              }`}
            >
              Sign up
            </button>
          </div>

          {serverError && (
            <div
              role="alert"
              className="mb-4 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300"
            >
              {serverError}
            </div>
          )}

          {mode === 'login' ? (
            <form onSubmit={loginForm.handleSubmit(handleLogin)} className="space-y-4" noValidate>
              <div>
                <label htmlFor="login-email" className="block text-xs font-medium text-ink mb-1">
                  Email address
                </label>
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                  <input
                    id="login-email"
                    type="email"
                    autoComplete="email"
                    {...loginForm.register('email')}
                    className="h-9 w-full rounded-md border border-border bg-surface pl-9 pr-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                    placeholder="researcher@institution.edu"
                  />
                </div>
                {loginForm.formState.errors.email && (
                  <p className="mt-1 text-xs text-red-700">{loginForm.formState.errors.email.message}</p>
                )}
              </div>

              <div>
                <label htmlFor="login-password" className="block text-xs font-medium text-ink mb-1">
                  Password
                </label>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                  <input
                    id="login-password"
                    type="password"
                    autoComplete="current-password"
                    {...loginForm.register('password')}
                    className="h-9 w-full rounded-md border border-border bg-surface pl-9 pr-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                    placeholder="••••••••"
                  />
                </div>
                {loginForm.formState.errors.password && (
                  <p className="mt-1 text-xs text-red-700">{loginForm.formState.errors.password.message}</p>
                )}
              </div>

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? 'Authenticating...' : 'Sign in'}
              </Button>
            </form>
          ) : (
            <form onSubmit={registerForm.handleSubmit(handleRegister)} className="space-y-4" noValidate>
              <div>
                <label htmlFor="reg-name" className="block text-xs font-medium text-ink mb-1">
                  Full name
                </label>
                <div className="relative">
                  <UserIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted" />
                  <input
                    id="reg-name"
                    type="text"
                    {...registerForm.register('name')}
                    className="h-9 w-full rounded-md border border-border bg-surface pl-9 pr-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                    placeholder="Dr. A. Sharma"
                  />
                </div>
                {registerForm.formState.errors.name && (
                  <p className="mt-1 text-xs text-red-700">{registerForm.formState.errors.name.message}</p>
                )}
              </div>

              <div>
                <label htmlFor="reg-email" className="block text-xs font-medium text-ink mb-1">
                  Email address
                </label>
                <input
                  id="reg-email"
                  type="email"
                  {...registerForm.register('email')}
                  className="h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                  placeholder="name@institution.edu"
                />
                {registerForm.formState.errors.email && (
                  <p className="mt-1 text-xs text-red-700">{registerForm.formState.errors.email.message}</p>
                )}
              </div>

              <div>
                <label htmlFor="reg-password" className="block text-xs font-medium text-ink mb-1">
                  Password (min. 8 characters)
                </label>
                <input
                  id="reg-password"
                  type="password"
                  {...registerForm.register('password')}
                  className="h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                />
                {registerForm.formState.errors.password && (
                  <p className="mt-1 text-xs text-red-700">{registerForm.formState.errors.password.message}</p>
                )}
              </div>

              <div>
                <label htmlFor="reg-role" className="block text-xs font-medium text-ink mb-1">
                  Role
                </label>
                <select
                  id="reg-role"
                  {...registerForm.register('role')}
                  className="h-9 w-full rounded-md border border-border bg-surface px-3 text-sm text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
                >
                  <option value="viewer">Viewer (read-only dashboards & maps)</option>
                  <option value="researcher">Researcher (training, downscaling & XAI)</option>
                  <option value="environmental_analyst">Environmental Analyst (ingestion, alerts & reports)</option>
                </select>
              </div>

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? 'Creating account...' : 'Create account'}
              </Button>
            </form>
          )}
        </Card>

        {/* Local Development Demonstration Account Box */}
        <Card className="mt-4 border-amber-200 bg-amber-50/60 p-4 dark:border-amber-900/60 dark:bg-amber-950/30">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-900 dark:text-amber-200">
            <FlaskConical className="h-3.5 w-3.5" />
            <span>Local Development Demo Accounts (Non-Production)</span>
          </div>
          <p className="mt-1 text-[11px] text-amber-800/90 dark:text-amber-300/90">
            Seeded via <code className="font-mono">scripts/import_sample_data.py</code> for offline evaluation:
          </p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => fillDemoAccount('demo@geosense.ai', 'DemoGeoSense#2026')}
            >
              Fill Researcher Demo
            </Button>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => fillDemoAccount('admin@geosense.ai', 'AdminGeoSense#2026')}
            >
              Fill Admin Demo
            </Button>
          </div>
        </Card>
      </div>
    </div>
  );
};
