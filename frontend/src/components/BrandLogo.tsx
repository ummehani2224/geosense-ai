import React from 'react';

interface BrandLogoProps {
  compact?: boolean;
  className?: string;
}

export const BrandLogo: React.FC<BrandLogoProps> = ({ compact = false, className = '' }) => (
  <div className={`inline-flex items-center gap-2.5 ${className}`}>
    <svg
      width="28"
      height="28"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="32" height="32" rx="7" fill="#176B50" />
      <circle cx="16" cy="16" r="9.5" stroke="#E1F2EC" strokeWidth="1.4" strokeDasharray="3 2" />
      <circle cx="16" cy="16" r="5" stroke="#FFFFFF" strokeWidth="1.6" />
      <rect x="14" y="14" width="4" height="4" rx="0.8" fill="#5EEAD4" />
      <circle cx="24" cy="9.5" r="2" fill="#FFFFFF" />
    </svg>
    {!compact && (
      <div className="leading-none">
        <span className="font-display text-[15px] font-semibold tracking-tight text-ink">
          GeoSense <span className="text-accent">AI</span>
        </span>
        <span className="block text-[10px] font-medium tracking-wide text-muted mt-0.5">
          Environmental Intelligence
        </span>
      </div>
    )}
  </div>
);
