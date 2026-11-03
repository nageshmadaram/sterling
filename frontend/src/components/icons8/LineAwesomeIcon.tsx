import React from 'react';
import { POPULAR_LINE_AWESOME_PATHS, getLineAwesomeSvgUrl } from './lineAwesomeCatalog';

export interface LineAwesomeIconProps extends React.SVGProps<SVGSVGElement> {
  name: string;
  size?: number;
  color?: string;
  className?: string;
  title?: string;
}

export function LineAwesomeIcon({
  name,
  size = 20,
  color = 'currentColor',
  className = '',
  title,
  ...props
}: LineAwesomeIconProps) {
  const cleanName = name.replace(/^la-/, '').replace(/^(lar|las|lab)\s+la-/, '').trim();
  const inlinePath = Object.prototype.hasOwnProperty.call(POPULAR_LINE_AWESOME_PATHS, cleanName)
    ? POPULAR_LINE_AWESOME_PATHS[cleanName]
    : undefined;

  if (inlinePath) {
    return (
      <svg
        viewBox="0 0 32 32"
        width={size}
        height={size}
        fill={color}
        className={`line-awesome-icon la-${cleanName} ${className}`}
        aria-hidden={!title}
        role={title ? 'img' : 'presentation'}
        {...props}
      >
        {title && <title>{title}</title>}
        <path d={inlinePath} />
      </svg>
    );
  }

  // Fallback to static offline SVG from /vendor/line-awesome/svg/
  return (
    <img
      src={getLineAwesomeSvgUrl(cleanName)}
      alt={title || ''}
      aria-hidden={!title}
      width={size}
      height={size}
      className={`line-awesome-icon-img la-${cleanName} ${className}`}
      style={{ display: 'inline-block', verticalAlign: 'middle' }}
    />
  );
}
