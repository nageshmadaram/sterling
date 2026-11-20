import React, { useEffect, useRef, useState } from 'react';
import { useIcons8Experience, type Icons8Style } from '../../store/useIcons8Experience';
import { MOOSE_STUDIO_AVATARS, type MooseAvatar } from './icons8Assets';
import { Icons8Icon } from './Icons8Icon';
import { SterlingIconBrowser } from './SterlingIconBrowser';
import { GLYPH_NAMES } from '../../art/glyphs';
import { icons8Audio } from '../../services/icons8Audio';
import { LoaderPreferences } from './LoaderPreferences';

/** Convert locally bundled SVG illustrations to the Profile API's supported PNG format. */
export function rasterizeCuratedAvatar(svgUri: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    let settled = false;
    const finish = (result: { png: string } | { error: Error }) => {
      if (settled) return;
      settled = true;
      window.clearTimeout(timeoutId);
      image.onload = null;
      image.onerror = null;
      if ('png' in result) resolve(result.png);
      else reject(result.error);
    };
    // Some browsers never dispatch load/error for unsupported SVG data URLs.
    // Bound the chooser state rather than leaving every avatar disabled.
    const timeoutId = window.setTimeout(() => finish({
      error: new Error('Avatar rendering took too long. Please try another image.'),
    }), 8000);
    image.onerror = () => finish({ error: new Error('Avatar image could not be rendered.') });
    image.onload = () => {
      try {
        const canvas = document.createElement('canvas');
        canvas.width = 128;
        canvas.height = 128;
        const context = canvas.getContext('2d');
        if (!context) throw new Error('Canvas rendering is unavailable.');
        context.drawImage(image, 0, 0, 128, 128);
        const png = canvas.toDataURL('image/png');
        const prefix = 'data:image/png;base64,';
        const payload = png.startsWith(prefix) ? png.slice(prefix.length) : '';
        const padding = payload.endsWith('==') ? 2 : payload.endsWith('=') ? 1 : 0;
        const decodedBytes = payload.length * 3 / 4 - padding;
        // Match the actual API contract: ≤200,000 decoded bytes, not merely
        // the separate 280,000-character Pydantic input limit.
        if (!payload || png.length > 280000 || decodedBytes > 200000 ||
            !Number.isInteger(decodedBytes)) {
          throw new Error('Avatar exceeds the profile API image limit.');
        }
        finish({ png });
      } catch (error) {
        finish({ error: error instanceof Error ? error : new Error('Avatar rendering failed.') });
      }
    };
    image.src = svgUri;
  });
}

interface Icons8ProfileSectionProps {
  onSelectPhoto?: (dataUri: string, avatarId: string) => void;
}

export function Icons8ProfileSection({ onSelectPhoto }: Icons8ProfileSectionProps) {
  const { options, toggleMaster, update } = useIcons8Experience();
  const [isPlayingAmbient, setIsPlayingAmbient] = useState(icons8Audio.isPlayingAmbient());
  useEffect(() => {
    setIsPlayingAmbient(icons8Audio.isPlayingAmbient());
  }, [options.enabled, options.music, options.volume]);
  const [avatarAppliedMessage, setAvatarAppliedMessage] = useState('');
  const [avatarPending, setAvatarPending] = useState(false);
  const [pendingAvatarId, setPendingAvatarId] = useState<string | null>(null);
  const mountedRef = useRef(true);
  const avatarRequestRef = useRef(false);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);
  const handleToggleAmbient = () => {
    const nextState = icons8Audio.toggleAmbient();
    setIsPlayingAmbient(nextState);
  };

  const handleTestChime = () => {
    icons8Audio.playChime('order');
  };

  const handleSelectAvatar = async (avatar: MooseAvatar) => {
    // A synchronous guard also prevents rapid repeated taps before React re-renders.
    if (avatarRequestRef.current) return;
    avatarRequestRef.current = true;
    setAvatarPending(true);
    try {
      const png = await rasterizeCuratedAvatar(avatar.svgDataUri);
      // Closing the dialog while an image decodes must not reapply old state.
      if (!mountedRef.current) return;
      // Preview only; commit metadata after the Profile PATCH succeeds.
      setPendingAvatarId(avatar.id);
      setAvatarAppliedMessage('Selected ' + avatar.name + '. Save your profile to apply.');
      onSelectPhoto?.(png, avatar.id);
    } catch {
      if (mountedRef.current) {
        setAvatarAppliedMessage('Could not prepare this avatar. Please choose a different image.');
      }
    } finally {
      avatarRequestRef.current = false;
      if (mountedRef.current) setAvatarPending(false);
    }
  };

  const handleToggleExperience = () => {
    if (options.enabled) {
      icons8Audio.stopAmbient();
      setIsPlayingAmbient(false);
    }
    toggleMaster();
  };

  const updateFeature = (key: 'icons' | 'illustrations' | 'photos' | 'music' | 'audioFeedback', enabled: boolean) => {
    if (key === 'music' && !enabled) {
      icons8Audio.stopAmbient();
      setIsPlayingAmbient(false);
    }
    update({ [key]: enabled });
  };


  return (
    <div className="profile-icons8-section">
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
          marginBottom: 10,
        }}
      >
        <div style={{ paddingRight: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 600, fontSize: 13, color: 'var(--k-text)' }}>
            <Icons8Icon name="sparkles" size={14} color="var(--k-brand)" />
            Icons & presentation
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
              {options.enabled ? 'Enabled' : 'Disabled'}
            </span>
          </div>
          <small style={{ color: 'var(--k-dim)', fontSize: 11, display: 'block', marginTop: 2 }}>
            Bundled icons, custom illustrations, avatars and synthesized sounds
          </small>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={options.enabled}
          aria-label="Enable or disable enhanced icons and presentation"
          onClick={handleToggleExperience}
          style={{
            position: 'relative',
            width: 44,
            height: 24,
            borderRadius: 12,
            background: options.enabled ? 'var(--profile-selection-fill, var(--k-brand-fill))' : 'var(--k-border)',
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
        <div style={{ display: 'grid', gap: 10, padding: '4px 0', minWidth: 0, maxWidth: '100%', width: '100%', boxSizing: 'border-box' }}>
          {/* Feature toggles as styled rows */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 6, minWidth: 0 }}>
            {(([
              { key: 'icons'         as const, label: 'Vector Icons',   icon: 'grid'     },
              { key: 'illustrations' as const, label: 'Illustrations',  icon: 'sparkles' },
              { key: 'photos'        as const, label: 'Illustrated Avatars',  icon: 'photo'    },
              { key: 'music'         as const, label: 'Ambient Audio',    icon: 'music'    },
              { key: 'audioFeedback' as const, label: 'Chime preview', icon: 'bell'     },
            ] as { key: 'icons'|'illustrations'|'photos'|'music'|'audioFeedback'; label: string; icon: string }[]).map(({ key, label, icon }) => {
              const checked = !!options[key];
              return (
              <label
                key={key}
                style={{
                  display: 'flex', alignItems: 'center', gap: 7, fontSize: 12,
                  cursor: 'pointer', margin: 0, padding: '6px 8px',
                  borderRadius: 6, border: '1px solid var(--k-border)',
                  background: checked ? 'color-mix(in srgb, var(--profile-selection-accent, var(--k-brand)) 9%, transparent)' : 'transparent',
                  transition: 'background .15s',
                }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={e => updateFeature(key, e.target.checked)}
                  style={{ accentColor: 'var(--profile-selection-fill, var(--k-brand-fill))', width: 16, height: 16 }}
                />
                <Icons8Icon name={icon} size={13} color={checked ? 'var(--profile-selection-accent, var(--k-brand))' : 'var(--k-dim)'} />
                <span>{label}</span>
              </label>
              );
            }))}
          </div>

          <LoaderPreferences />

          {/* Icon style selector */}
          {options.icons && (
            <div style={{ marginTop: 6, padding: '10px 12px', background: 'var(--k-surface-2)', borderRadius: 8, border: '1px solid var(--k-border)' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
                <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--k-text)' }}>
                  Icon style
                </span>
                <span style={{ fontSize: 10, color: 'var(--k-brand)', fontWeight: 600 }}>
                  {GLYPH_NAMES.length} SterlingHQ glyphs
                </span>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 6 }}>
                {([
                  { id: 'standard', label: 'SterlingHQ standard', count: 'Balanced strokes',   icon: 'dashboard' },
                  { id: 'bold',     label: 'Rounded vectors',   count: 'Thick strokes',      icon: 'bars'      },
                  { id: 'square',   label: 'Square strokes',    count: 'Crisp square ends',  icon: 'grid'      },
                  { id: 'fine',     label: 'Fine line',         count: 'Thin strokes',       icon: 'settings'  },
                ] as const satisfies ReadonlyArray<{ id: Icons8Style; label: string; count: string; icon: string }>).map(style => (
                  <button
                    key={style.id}
                    type="button"
                    onClick={() => update({ iconStyle: style.id })}
                    aria-pressed={options.iconStyle === style.id}
                    style={{
                      padding: '6px 8px',
                      borderRadius: 6,
                      border: options.iconStyle === style.id ? '2px solid var(--profile-selection-accent, var(--k-brand))' : '1px solid var(--k-border)',
                      background: options.iconStyle === style.id ? 'color-mix(in srgb, var(--profile-selection-accent, var(--k-brand)) 12%, transparent)' : 'transparent',
                      color: options.iconStyle === style.id ? 'var(--profile-selection-ink, var(--k-brand-fill))' : 'var(--k-text)',
                      cursor: 'pointer',
                      textAlign: 'left',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 8,
                      fontSize: 11.5,
                      fontWeight: options.iconStyle === style.id ? 650 : 500,
                    }}
                  >
                    <Icons8Icon name={style.icon} size={15} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{style.label}</div>
                      <small style={{ fontSize: 9.5, opacity: 0.7 }}>{style.count}</small>
                    </div>
                  </button>
                ))}
              </div>

              <SterlingIconBrowser />
            </div>
          )}

          {/* Bundled illustrated avatars; not third-party studio photography. */}
          {options.photos && (
            <div style={{ marginTop: 6 }}>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8, color: 'var(--k-text)', display: 'flex', alignItems: 'center', gap: 6 }}>
                <Icons8Icon name="photo" size={13} color="var(--k-brand)" />
                Illustrated profile avatars
              </div>
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(52px, 1fr))',
                  gap: 8,
                  padding: '4px 0',
                }}
              >
                {MOOSE_STUDIO_AVATARS.map(avatar => {
                  const isSelected = (pendingAvatarId ?? options.curatedAvatar) === avatar.id;
                  return (
                    <button
                      key={avatar.id}
                      type="button"
                      title={`${avatar.name} — ${avatar.role}`}
                      onClick={() => void handleSelectAvatar(avatar)}
                      disabled={avatarPending}
                      aria-label={`Select avatar: ${avatar.name}`}
                      aria-pressed={isSelected}
                      style={{
                        background: 'transparent',
                        border: isSelected ? '2px solid var(--profile-selection-accent, var(--k-brand))' : '1px solid var(--k-border)',
                        borderRadius: '50%',
                        padding: 2,
                        cursor: 'pointer',
                        display: 'grid',
                        placeItems: 'center',
                        aspectRatio: '1 / 1',
                        transform: isSelected ? 'scale(1.08)' : 'scale(1)',
                        transition: 'transform .15s ease, border-color .15s ease',
                      }}
                    >
                      <img
                        src={avatar.svgDataUri}
                        alt={avatar.name}
                        width={44}
                        height={44}
                        style={{ borderRadius: '50%', width: '100%', height: '100%', objectFit: 'cover' }}
                      />
                    </button>
                  );
                })}
              </div>
              {avatarAppliedMessage && (
                <p role="status" style={{ fontSize: 11, color: 'var(--k-brand)', margin: '6px 0 0' }}>
                  {avatarAppliedMessage}
                </p>
              )}
            </div>
          )}

          {/* Locally synthesized ambient soundscape and chime controls */}
          {options.music && (
            <div
              style={{
                marginTop: 6,
                padding: '10px 12px',
                borderRadius: 8,
                background: 'var(--k-surface-2)',
                border: '1px solid var(--k-border)',
              }}
            >
              <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--k-text)', marginBottom: 8, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Icons8Icon name="music" size={13} color="var(--k-brand)" />
                Local Ambient Audio &amp; Chimes
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  {/* Ambient play/pause — SterlingHQ glyphs when icons are on */}
                  <button
                    type="button"
                    onClick={handleToggleAmbient}
                    disabled={options.volume === 0}
                    title={options.volume === 0 ? 'Raise audio volume to enable playback' : 'Play or pause local ambient sound'}
                    aria-label={isPlayingAmbient ? 'Pause ambient music' : 'Play focus ambient music'}
                    aria-pressed={isPlayingAmbient}
                    style={{
                      minHeight: 36,
                      minWidth: 36,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 6,
                      fontSize: 11.5,
                      fontWeight: 600,
                      padding: '4px 12px',
                      borderRadius: 6,
                      border: '1px solid var(--k-border)',
                      background: isPlayingAmbient ? 'var(--profile-selection-fill, var(--k-brand-fill))' : 'transparent',
                      color: isPlayingAmbient ? 'var(--k-on-brand, #0f1115)' : 'var(--k-text)',
                      cursor: 'pointer',
                    }}
                  >
                    <Icons8Icon name={isPlayingAmbient ? 'pause' : 'play'} size={13} color="currentColor" />
                    {isPlayingAmbient ? 'Pause' : 'Play Focus'}
                  </button>

                  <button
                    type="button"
                    onClick={handleTestChime}
                    disabled={!options.audioFeedback || options.volume === 0}
                    aria-label="Test notification chime"
                    title={!options.audioFeedback ? 'Enable chime preview to test audio' : options.volume === 0 ? 'Raise audio volume to test sounds' : 'Play a locally synthesized notification sound'}
                    style={{
                      minHeight: 36,
                      minWidth: 36,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 5,
                      fontSize: 11,
                      padding: '4px 10px',
                      borderRadius: 6,
                      border: '1px solid var(--k-border)',
                      background: 'transparent',
                      color: 'var(--k-text)',
                      cursor: 'pointer',
                    }}
                  >
                    <Icons8Icon name="bell" size={13} />
                    Test Chime
                  </button>
                </div>

                {/* Volume slider — proper touch target */}
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11 }}>
                  <Icons8Icon name="volume" size={13} color="var(--k-dim)" />
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={options.volume}
                    aria-label="Audio volume"
                    onChange={e => {
                      const vol = Number(e.target.value);
                      update({ volume: vol });
                      icons8Audio.setVolume(vol);
                    }}
                    style={{ width: 100, height: 24, cursor: 'pointer', accentColor: 'var(--profile-selection-fill, var(--k-brand-fill))' }}
                  />
                  <span style={{ minWidth: 28, textAlign: 'right', color: 'var(--k-dim)' }}>{options.volume}%</span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
