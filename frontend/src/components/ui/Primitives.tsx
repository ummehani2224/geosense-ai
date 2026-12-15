import React from 'react';
import { AlertTriangle, FlaskConical, Info } from 'lucide-react';

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(' ');
}

export const Card: React.FC<React.HTMLAttributes<HTMLDivElement>> = ({ className, children, ...props }) => (
  <div
    className={cn(
      'rounded-lg border border-border bg-surface shadow-[0_1px_2px_rgba(20,40,32,0.03)]',
      className
    )}
    {...props}
  >
    {children}
  </div>
);

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  className,
  children,
  ...props
}) => {
  const variants: Record<string, string> = {
    primary: 'bg-accent text-white hover:bg-accent-hover border border-transparent',
    secondary: 'bg-surface text-ink border border-border hover:bg-surface-subtle',
    ghost: 'bg-transparent text-muted hover:text-ink hover:bg-surface-subtle border border-transparent',
    danger: 'bg-red-700 text-white hover:bg-red-800 border border-transparent',
  };
  const sizes: Record<string, string> = {
    sm: 'h-8 px-3 text-xs',
    md: 'h-9 px-4 text-sm',
    lg: 'h-11 px-5 text-sm',
  };
  return (
    <button
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 disabled:opacity-50 disabled:pointer-events-none',
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
};

export const StatusPill: React.FC<{ status: string; label?: string }> = ({ status, label }) => {
  const s = status.toLowerCase();
  let tone = 'bg-surface-subtle text-muted border-border';
  if (s === 'available' || s === 'configured' || s === 'completed' || s === 'ready' || s === 'ok') {
    tone = 'bg-emerald-50 text-emerald-800 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800';
  } else if (s === 'running' || s === 'pending') {
    tone = 'bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-950/50 dark:text-teal-300 dark:border-teal-800';
  } else if (s.includes('demo') || s.includes('synthetic') || s === 'rate_limited' || s === 'model_not_trained') {
    tone = 'bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800';
  } else if (s === 'failed' || s === 'temporarily_unavailable' || s === 'critical') {
    tone = 'bg-red-50 text-red-800 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-800';
  }
  return (
    <span className={cn('inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium', tone)}>
      {label || status.replace(/_/g, ' ')}
    </span>
  );
};

export const StatCard: React.FC<{
  label: string;
  value: string;
  unit?: string;
  sublabel?: string;
  badge?: React.ReactNode;
}> = ({ label, value, unit, sublabel, badge }) => (
  <Card className="p-3.5 sm:p-4 flex flex-col justify-between min-w-0">
    <div className="flex flex-wrap items-start justify-between gap-1.5">
      <span className="text-xs font-medium text-muted min-w-0">{label}</span>
      {badge && <div className="shrink-0">{badge}</div>}
    </div>
    <div className="mt-2.5 flex flex-wrap items-baseline gap-1.5">
      <span className="font-display text-xl sm:text-2xl font-semibold text-ink tabular-nums">{value}</span>
      {unit && <span className="text-xs font-medium text-muted">{unit}</span>}
    </div>
    {sublabel && <p className="mt-1.5 text-xs text-muted leading-relaxed break-words">{sublabel}</p>}
  </Card>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}> = ({ title, description, action, icon }) => (
  <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-surface-subtle/40 px-6 py-10 text-center">
    <div className="mb-3 rounded-md border border-border bg-surface p-2 text-muted">
      {icon || <Info className="h-4 w-4" />}
    </div>
    <h3 className="text-sm font-semibold text-ink">{title}</h3>
    <p className="mt-1 max-w-md text-xs text-muted leading-relaxed">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const SkeletonBlock: React.FC<{ className?: string }> = ({ className = 'h-24 w-full' }) => (
  <div className={cn('animate-pulse rounded-lg bg-surface-subtle', className)} />
);

export const DemoBanner: React.FC<{ visible: boolean }> = ({ visible }) => {
  if (!visible) return null;
  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 bg-amber-50/90 px-3 sm:px-4 py-2 text-[11px] sm:text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/60 dark:text-amber-200"
    >
      <div className="flex items-center gap-2">
        <FlaskConical className="h-3.5 w-3.5 shrink-0" />
        <span>
          <strong className="font-semibold">Demonstration Mode Active:</strong> Local sample datasets are
          explicitly labelled <code className="rounded bg-amber-100 px-1 py-0.5 dark:bg-amber-900/60">synthetic_demo</code>.
          Connect GEE, OpenAQ, or import authorized CPCB CSV datasets for operational measurements.
        </span>
      </div>
      <span className="inline-flex items-center gap-1 font-medium text-amber-800 dark:text-amber-300">
        <AlertTriangle className="h-3 w-3" /> Not live sensor readings
      </span>
    </div>
  );
};
