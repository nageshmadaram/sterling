import React, { useState } from 'react';
import { useIcons8Experience, type Icons8Style } from '../../store/useIcons8Experience';
import { MOOSE_STUDIO_AVATARS, type MooseAvatar } from './icons8Assets';
import { Icons8Icon } from './Icons8Icon';
import { LineAwesomeIcon } from './LineAwesomeIcon';
import { LINE_AWESOME_CATEGORIES } from './lineAwesomeCatalog';
import { icons8Audio } from '../../services/icons8Audio';

interface Icons8ProfileSectionProps {
  onSelectPhoto?: (dataUri: string) => void;
}

export function Icons8ProfileSection({ onSelectPhoto }: Icons8ProfileSectionProps) {
  const { options, toggleMaster, update, setCuratedAvatar } = useIcons8Experience();
  const [isPlayingAmbient, setIsPlayingAmbient] = useState(icons8Audio.isPlayingAmbient());
  const [avatarAppliedMessage, setAvatarAppliedMessage] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('popular');
  const [iconSearch, setIconSearch] = useState('');
  const [copiedIcon, setCopiedIcon] = useState('');

  const handleToggleAmbient = () => {
    const nextState = icons8Audio.toggleAmbient();
    setIsPlayingAmbient(nextState);
  };

  const handleTestChime = () => {
    icons8Audio.playChime('order');
  };

  const handleSelectAvatar = (avatar: MooseAvatar) => {
    setCuratedAvatar(avatar.id);
    if (onSelectPhoto) {
      onSelectPhoto(avatar.svgDataUri);
      setAvatarAppliedMessage(`Selected ${avatar.name}. Click "Save profile" above to apply.`);
      setTimeout(() => setAvatarAppliedMessage(''), 4500);
    }
  };

  return (
    <details className="profile-icons8-section" open style={{ margin: '14px 0', borderTop: '1px solid var(--k-border)', paddingTop: 12 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 650, fontSize: 13, display: 'flex', alignItems: 'center', gap: 8, userSelect: 'none' }}>
        <Icons8Icon name="sparkles" size={15} color="var(--k-brand)" />
        <span>Icons8 Creative Suite &amp; Experience</span>
        <span
          style={{
            fontSize: 10,
            padding: '2px 6px',
            borderRadius: 4,
            background: options.enabled ? 'rgba(16, 185, 129, 0.15)' : 'var(--k-surface-2)',
            color: options.enabled ? '#10b981' : 'var(--k-dim)',
            fontWeight: 600,
            textTransform: 'uppercase',
            letterSpacing: '0.04em',
          }}
        >
          {options.enabled ? 'Unlimited Plan Active' : 'Disabled'}
        </span>
      </summary>

      <div style={{ marginTop: 10, display: 'grid', gap: 12 }}>
        {/* Master Toggle */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '10px 12px',
            borderRadius: 8,
            background: 'var(--k-surface-2)',
            border: '1px solid var(--k-border)',
          }}
        >
          <div style={{ paddingRight: 12 }}>
            <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--k-text)' }}>
              Icons8 Enhanced Experience
            </div>
            <small style={{ color: 'var(--k-dim)', fontSize: 11, display: 'block', marginTop: 2 }}>
              Enable icons, Ouch! illustrations, Moose studio portraits, and Fugue audio.
            </small>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={options.enabled}
            aria-label="Toggle Icons8 Enhanced Experience"
            onClick={toggleMaster}
            style={{
              position: 'relative',
              width: 44,
              height: 24,
              borderRadius: 12,
              background: options.enabled ? 'var(--k-brand)' : 'var(--k-border)',
              border: 0,
              cursor: 'pointer',
              flexShrink: 0,
              padding: 0,
              transition: 'background .2s ease',
            }}
          >
            <span
              style={{
                position: 'absolute',
                top: 2,
                left: options.enabled ? 22 : 2,
                width: 20,
                height: 20,
                borderRadius: '50%',
                background: '#ffffff',
                boxShadow: '0 1px 3px rgba(0,0,0,0.3)',
                transition: 'left .2s ease',
              }}
            />
          </button>
        </div>

        {/* Feature Sub-controls when enabled */}
        {options.enabled && (
          <div style={{ display: 'grid', gap: 10, padding: '4px 0' }}>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 6 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', margin: 0 }}>
                <input
                  type="checkbox"
                  checked={options.icons}
                  onChange={e => update({ icons: e.target.checked })}
                />
                <span>Vector Icons</span>
              </label>

              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', margin: 0 }}>
                <input
                  type="checkbox"
                  checked={options.illustrations}
                  onChange={e => update({ illustrations: e.target.checked })}
                />
                <span>Illustrations</span>
              </label>

              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', margin: 0 }}>
                <input
                  type="checkbox"
                  checked={options.photos}
                  onChange={e => update({ photos: e.target.checked })}
                />
                <span>Moose Avatars</span>
              </label>

              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', margin: 0 }}>
                <input
                  type="checkbox"
                  checked={options.music}
                  onChange={e => update({ music: e.target.checked })}
                />
                <span>Fugue Audio</span>
              </label>

              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', margin: 0 }}>
                <input
                  type="checkbox"
                  checked={options.audioFeedback}
                  onChange={e => update({ audioFeedback: e.target.checked })}
                />
                <span>Trading Chimes</span>
              </label>
            </div>

            {/* Icon Style Family Selector */}
            {options.icons && (
              <div style={{ marginTop: 6, padding: '10px 12px', background: 'var(--k-surface-2)', borderRadius: 8, border: '1px solid var(--k-border)' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--k-text)' }}>
                    Icon Style Family
                  </span>
                  <span style={{ fontSize: 10, color: 'var(--k-brand)', fontWeight: 600 }}>
                    1,544 Local Vector SVGs
                  </span>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 6 }}>
                  {([
                    { id: 'line-awesome', label: 'Line Awesome (Icons8)', count: '1,544 SVGs', icon: 'paper-plane' },
                    { id: 'material-rounded', label: 'Material Rounded', count: 'Standard', icon: 'charts' },
                    { id: 'fluent', label: 'Windows 11 / Fluent', count: 'Modern', icon: 'dashboard' },
                    { id: 'ios-glyphs', label: 'iOS 17 / SF Glyphs', count: 'Minimal', icon: 'settings' },
                  ] as const).map(style => (
                    <button
                      key={style.id}
                      type="button"
                      onClick={() => update({ iconStyle: style.id })}
                      style={{
                        padding: '6px 8px',
                        borderRadius: 6,
                        border: options.iconStyle === style.id ? '2px solid var(--k-brand)' : '1px solid var(--k-border)',
                        background: options.iconStyle === style.id ? 'rgba(56, 189, 248, 0.1)' : 'transparent',
                        color: options.iconStyle === style.id ? 'var(--k-brand)' : 'var(--k-text)',
                        cursor: 'pointer',
                        textAlign: 'left',
                        display: 'flex',
                        alignItems: 'center',
                        gap: 8,
                        fontSize: 11.5,
                        fontWeight: options.iconStyle === style.id ? 650 : 500,
                      }}
                    >
                      <LineAwesomeIcon name={style.icon} size={16} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{style.label}</div>
                        <small style={{ fontSize: 9.5, opacity: 0.7 }}>{style.count}</small>
                      </div>
                    </button>
                  ))}
                </div>

                {/* Line Awesome 1,500+ Local Catalog Explorer */}
                <div style={{ marginTop: 10, paddingTop: 8, borderTop: '1px solid var(--k-border)' }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 8 }}>
                    <div style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--k-text)' }}>
                      Line Awesome Explorer
                    </div>
                    <input
                      type="search"
                      placeholder="Search 1,500+ icons…"
                      value={iconSearch}
                      onChange={e => setIconSearch(e.target.value)}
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

                  {/* Category Chips */}
                  {!iconSearch && (
                    <div style={{ display: 'flex', gap: 4, overflowX: 'auto', paddingBottom: 6, scrollbarWidth: 'none' }}>
                      {LINE_AWESOME_CATEGORIES.map(cat => (
                        <button
                          key={cat.id}
                          type="button"
                          onClick={() => setSelectedCategory(cat.id)}
                          style={{
                            padding: '2px 7px',
                            borderRadius: 4,
                            border: '1px solid var(--k-border)',
                            background: selectedCategory === cat.id ? 'var(--k-brand)' : 'transparent',
                            color: selectedCategory === cat.id ? '#ffffff' : 'var(--k-dim)',
                            fontSize: 10.5,
                            fontWeight: 550,
                            cursor: 'pointer',
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {cat.name}
                        </button>
                      ))}
                    </div>
                  )}

                  {/* Icon Grid */}
                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fill, minmax(36px, 1fr))',
                      gap: 4,
                      maxHeight: 140,
                      overflowY: 'auto',
                      padding: 4,
                      background: 'var(--k-bg)',
                      borderRadius: 6,
                      border: '1px solid var(--k-border)',
                    }}
                  >
                    {(iconSearch
                      ? LINE_AWESOME_CATEGORIES.flatMap(c => c.icons).filter(ic => ic.toLowerCase().includes(iconSearch.toLowerCase()))
                      : LINE_AWESOME_CATEGORIES.find(c => c.id === selectedCategory)?.icons || []
                    ).map(iconName => (
                      <button
                        key={iconName}
                        type="button"
                        title={`Click to copy: la-${iconName}`}
                        onClick={() => {
                          navigator.clipboard?.writeText?.(`la-${iconName}`);
                          setCopiedIcon(`la-${iconName}`);
                          setTimeout(() => setCopiedIcon(''), 2500);
                        }}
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
                        <LineAwesomeIcon name={iconName} size={18} />
                      </button>
                    ))}
                  </div>
                  {copiedIcon && (
                    <div style={{ fontSize: 10.5, color: 'var(--k-brand)', marginTop: 4 }}>
                      Copied {copiedIcon} to clipboard!
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Moose Studio Avatar Gallery */}
            {options.photos && (
              <div style={{ marginTop: 6 }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, color: 'var(--k-text)' }}>
                  Moose Studio Portraits (One-click avatar)
                </div>
                <div
                  style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(6, 1fr)',
                    gap: 8,
                    padding: 4,
                  }}
                >
                  {MOOSE_STUDIO_AVATARS.map(avatar => {
                    const isSelected = options.curatedAvatar === avatar.id;
                    return (
                      <button
                        key={avatar.id}
                        type="button"
                        title={`${avatar.name} (${avatar.role})`}
                        onClick={() => handleSelectAvatar(avatar)}
                        style={{
                          background: 'transparent',
                          border: isSelected ? '2px solid var(--k-brand)' : '1px solid var(--k-border)',
                          borderRadius: '50%',
                          padding: 2,
                          cursor: 'pointer',
                          display: 'grid',
                          placeItems: 'center',
                          aspectRatio: '1 / 1',
                          outline: 'none',
                          transform: isSelected ? 'scale(1.08)' : 'scale(1)',
                          transition: 'transform .15s ease, border-color .15s ease',
                        }}
                      >
                        <img
                          src={avatar.svgDataUri}
                          alt={avatar.name}
                          width={42}
                          height={42}
                          style={{ borderRadius: '50%', width: '100%', height: '100%', objectFit: 'cover' }}
                        />
                      </button>
                    );
                  })}
                </div>
                {avatarAppliedMessage && (
                  <p role="status" style={{ fontSize: 11, color: 'var(--k-brand)', margin: '4px 0 0' }}>
                    {avatarAppliedMessage}
                  </p>
                )}
              </div>
            )}

            {/* Fugue Ambient Soundscape & Chime Controls */}
            {options.music && (
              <div
                style={{
                  marginTop: 6,
                  padding: '8px 10px',
                  borderRadius: 6,
                  background: 'var(--k-surface-2)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 8,
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <button
                    type="button"
                    onClick={handleToggleAmbient}
                    style={{
                      fontSize: 11.5,
                      fontWeight: 600,
                      padding: '4px 10px',
                      borderRadius: 4,
                      border: '1px solid var(--k-border)',
                      background: isPlayingAmbient ? 'var(--k-brand)' : 'transparent',
                      color: isPlayingAmbient ? '#ffffff' : 'var(--k-text)',
                      cursor: 'pointer',
                    }}
                  >
                    {isPlayingAmbient ? '⏸ Pause Ambient' : '▶ Play Focus Ambient'}
                  </button>

                  <button
                    type="button"
                    onClick={handleTestChime}
                    title="Play trading fill confirmation chime"
                    style={{
                      fontSize: 11,
                      padding: '4px 8px',
                      borderRadius: 4,
                      border: '1px solid var(--k-border)',
                      background: 'transparent',
                      color: 'var(--k-text)',
                      cursor: 'pointer',
                    }}
                  >
                    Test Chime
                  </button>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11 }}>
                  <span style={{ color: 'var(--k-dim)' }}>Vol</span>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={options.volume}
                    onChange={e => {
                      const vol = Number(e.target.value);
                      update({ volume: vol });
                      icons8Audio.setVolume(vol);
                    }}
                    style={{ width: 60, height: 4, cursor: 'pointer' }}
                  />
                  <span>{options.volume}%</span>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </details>
  );
}
