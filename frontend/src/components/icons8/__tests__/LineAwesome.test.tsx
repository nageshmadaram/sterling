import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { LineAwesomeIcon } from '../LineAwesomeIcon';
import { LINE_AWESOME_CATEGORIES, getLineAwesomeSvgUrl } from '../lineAwesomeCatalog';

describe('LineAwesome 1,500+ local icon suite', () => {
  it('loads popular line-awesome category and verified icons', () => {
    const popular = LINE_AWESOME_CATEGORIES.find(c => c.id === 'popular');
    expect(popular).toBeDefined();
    expect(popular?.icons).toContain('paper-plane');
    expect(popular?.icons).toContain('chart-bar');
    expect(popular?.icons).toContain('search');
    expect(popular?.icons).toContain('tv');
    expect(popular?.icons).toContain('broadcast-tower');
  });

  it('renders inline SVG path for popular icons', () => {
    const { container } = render(<LineAwesomeIcon name="paper-plane" size={24} title="Paper plane" />);
    const svg = container.querySelector('svg');
    expect(svg).toBeInTheDocument();
    expect(svg?.getAttribute('width')).toBe('24');
    expect(svg?.getAttribute('height')).toBe('24');
    expect(container.querySelector('path')).toBeInTheDocument();
    expect(screen.getByTitle('Paper plane')).toBeInTheDocument();
  });

  it('provides correct local static SVG URL for uncurated icons', () => {
    const url = getLineAwesomeSvgUrl('la-accessible-icon');
    expect(url).toBe('/vendor/line-awesome/svg/accessible-icon.svg');
  });

  it('renders img fallback pointing to offline vendor directory for extended icons', () => {
    const { container } = render(<LineAwesomeIcon name="accessible-icon" size={18} />);
    const img = container.querySelector('img');
    expect(img).toBeInTheDocument();
    expect(img?.getAttribute('src')).toBe('/vendor/line-awesome/svg/accessible-icon.svg');
  });
});
