import { useMemo, useState } from 'react';
import { Glyph } from '../../art/glyphs/Glyph';
import { GLYPH_NAMES } from '../../art/glyphs';
import type { GlyphSet } from '../../art/glyphs';

const setFiles = import.meta.glob<GlyphSet>('../../art/glyphs/sets/*.json', { eager: true, import: 'default' });
const SET_LABELS: Record<string, string> = {
  core: 'Essentials', layout: 'Layout', nav: 'Navigation', trading: 'Trading', status: 'Status', media: 'Media',
};
const SET_ORDER = ['core', 'nav', 'trading', 'layout', 'status', 'media'];

/** Glyph sets in a stable order, labelled for people (one group per sets/*.json file). */
export const GLYPH_GROUPS: ReadonlyArray<{ id: string; label: string; names: readonly string[] }> = Object.keys(setFiles)
  .map(file => file.replace(/^.*\/([^/]+)\.json$/, '$1'))
  .sort((a, b) => {
    const rank = (id: string) => (SET_ORDER.indexOf(id) + 1) || SET_ORDER.length + 1;
    return rank(a) - rank(b) || a.localeCompare(b);
  })
  .map(id => ({
    id,
    label: SET_LABELS[id] ?? id.charAt(0).toUpperCase() + id.slice(1),
    names: Object.keys(setFiles[`../../art/glyphs/sets/${id}.json`]).sort(),
  }));

/** Browse every Sterling glyph and copy its name for use in <Glyph name="..."/>. */
export function SterlingIconBrowser() {
  const [group, setGroup] = useState('all');
  const [query, setQuery] = useState('');
  const [copied, setCopied] = useState('');
  const search = query.trim().toLocaleLowerCase();
  const names = useMemo(() => {
    const pool = group === 'all' ? GLYPH_NAMES : GLYPH_GROUPS.find(g => g.id === group)?.names ?? GLYPH_NAMES;
    return search ? GLYPH_NAMES.filter(name => name.includes(search)) : pool;
  }, [group, search]);

  const copy = async (name: string) => {
    try {
      if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(name);
      setCopied(`Copied ${name} to clipboard.`);
    } catch {
      setCopied(`Clipboard unavailable. Icon name: ${name}`);
    }
  };

  const chip = (id: string, label: string) => (
    <button
      key={id}
      type="button"
      onClick={() => { setGroup(id); setCopied(''); }}
      aria-pressed={group === id}
      style={{
        padding: '2px 7px',
        borderRadius: 4,
        border: '1px solid var(--k-border)',
        background: group === id ? 'var(--profile-selection-fill, var(--k-brand-fill))' : 'transparent',
        color: group === id ? 'var(--k-on-brand, #0f1115)' : 'var(--k-dim)',
        fontSize: 10.5,
        fontWeight: 550,
        cursor: 'pointer',
        whiteSpace: 'nowrap',
      }}
    >
      {label}
    </button>
  );

  return (
    <div className="sterling-icon-browser" style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--k-border)' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 8 }}>
        <div style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--k-text)' }}>SterlingHQ icons</div>
        <input
          type="search"
          placeholder={`Search ${GLYPH_NAMES.length} icon names…`}
          aria-label="Search SterlingHQ icon names"
          value={query}
          onChange={e => { setQuery(e.target.value); setCopied(''); }}
          style={{
            padding: '3px 8px',
            fontSize: 11,
            borderRadius: 4,
            background: 'var(--k-bg)',
            border: '1px solid var(--k-border)',
            color: 'var(--k-text)',
            maxWidth: 160,
          }}
        />
      </div>

      {!search && (
        <div role="group" aria-label="Icon groups" style={{ display: 'flex', gap: 4, overflowX: 'auto', paddingBottom: 6, scrollbarWidth: 'none' }}>
          {chip('all', 'All')}
          {GLYPH_GROUPS.map(g => chip(g.id, g.label))}
        </div>
      )}

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fill, minmax(36px, 1fr))',
          gap: 4,
          maxHeight: 156,
          overflowY: 'auto',
          padding: 4,
          background: 'var(--k-bg)',
          borderRadius: 6,
          border: '1px solid var(--k-border)',
        }}
      >
        {names.map(name => (
          <button
            key={name}
            type="button"
            title={`Copy icon name: ${name}`}
            aria-label={`Copy icon name ${name}`}
            className="profile-icons8-icon-button"
            onClick={() => void copy(name)}
            style={{
              display: 'grid',
              placeItems: 'center',
              aspectRatio: '1 / 1',
              padding: 4,
              background: 'transparent',
              border: '1px solid transparent',
              borderRadius: 4,
              cursor: 'pointer',
              color: 'var(--k-text)',
            }}
            onMouseEnter={e => {
              e.currentTarget.style.borderColor = 'var(--k-brand)';
              e.currentTarget.style.background = 'var(--k-surface-2)';
            }}
            onMouseLeave={e => {
              e.currentTarget.style.borderColor = 'transparent';
              e.currentTarget.style.background = 'transparent';
            }}
          >
            <Glyph name={name} size={18} />
          </button>
        ))}
      </div>
      <div role="status" aria-live="polite" style={{ fontSize: 11, color: 'var(--k-dim)', marginTop: 6 }}>
        {copied || (search
          ? `${names.length} ${names.length === 1 ? 'icon matches' : 'icons match'} “${query.trim()}”.`
          : `Showing ${names.length} icons. Select one to copy its name.`)}
      </div>
    </div>
  );
}
