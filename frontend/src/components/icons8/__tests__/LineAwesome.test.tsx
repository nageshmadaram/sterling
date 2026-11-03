import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { LineAwesomeIcon } from '../LineAwesomeIcon';
import { LINE_AWESOME_CATEGORIES, getLineAwesomeSvgUrl } from '../lineAwesomeCatalog';
import { LINE_AWESOME_ALL_NAMES, LINE_AWESOME_ICON_FILES } from '../lineAwesomeManifest';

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
  it('has no missing files in every published category', () => {
    for (const category of LINE_AWESOME_CATEGORIES) {
      for (const name of category.icons) {
        expect(Object.prototype.hasOwnProperty.call(LINE_AWESOME_ICON_FILES, name), `${category.id}: ${name}`).toBe(true);
      }
    }
  });

  it('resolves the exact regular/solid variant with a bounded offline URL', () => {
    expect(LINE_AWESOME_ALL_NAMES).toHaveLength(1393);
    expect(getLineAwesomeSvgUrl('chart-line')).toBe('/vendor/line-awesome/svg/chart-line-solid.svg');
    expect(getLineAwesomeSvgUrl('la-chart-line')).toBe('/vendor/line-awesome/svg/chart-line-solid.svg');
    expect(getLineAwesomeSvgUrl('accessible-icon')).toBe('/vendor/line-awesome/svg/accessible-icon.svg');
    expect(getLineAwesomeSvgUrl('does-not-exist')).toBe('/vendor/line-awesome/svg/question-circle.svg');
    expect(getLineAwesomeSvgUrl('constructor')).toBe('/vendor/line-awesome/svg/question-circle.svg');
    expect(getLineAwesomeSvgUrl('__proto__')).toBe('/vendor/line-awesome/svg/question-circle.svg');
  });

  it('keeps all declared local filenames safely relative to the bundled SVG directory', () => {
    for (const filename of Object.values(LINE_AWESOME_ICON_FILES)) {
      expect(filename).toMatch(/^[a-z0-9-]+[.]svg$/);
      expect(filename).not.toContain('..');
    }
  });

  it('does not treat inherited object members as inline SVG path data', () => {
    const { container } = render(<LineAwesomeIcon name="constructor" />);
    expect(container.querySelector('svg')).toBeNull();
    expect(container.querySelector('img')).toHaveAttribute(
      'src', '/vendor/line-awesome/svg/question-circle.svg'
    );
  });

  it('keeps decorative icon images hidden from screen readers', () => {
    const { container } = render(<LineAwesomeIcon name="accessible-icon" size={20} />);
    const img = container.querySelector('img');
    expect(img).toHaveAttribute('alt', '');
    expect(img).toHaveAttribute('aria-hidden', 'true');
  });

});
