import React from 'react';
import { localArt } from '../personal.js';

// FeraVolt's F and lightning bolt share the same silhouette in the launcher and the app.
export const BRAND_HEAD = localArt?.mark ?? 'M6 1.5H22L18.5 5.8H10L8.6 8.4H18L6 17.6L9.4 11.9H2Z';
export const BRAND_VIEWBOX = localArt ? '0 -2.989 24 24' : '0 -2.4 24 24';

export function BrandMark({ size = 24, className, title }: { size?: number; className?: string; title?: string }) {
  return (
    <svg
      viewBox={BRAND_VIEWBOX}
      width={size}
      height={size}
      className={className}
      fill="currentColor"
      fillRule="evenodd"
      stroke={localArt ? 'currentColor' : undefined}
      strokeWidth={localArt ? (size < 32 ? 1 : 0.5) : undefined}
      strokeMiterlimit={localArt ? 8 : undefined}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      {title && <title>{title}</title>}
      <path d={BRAND_HEAD} />
    </svg>
  );
}
