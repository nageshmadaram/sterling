import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import React from 'react';
import {
  useIcons8Experience,
  DEFAULT_ICONS8_OPTIONS,
  ICONS8_OPTIONS_KEY,
} from '../../../store/useIcons8Experience';
import { Icons8Illustration } from '../Icons8Illustration';
import { Icons8Icon } from '../Icons8Icon';
import { Icons8ProfileSection, rasterizeCuratedAvatar } from '../Icons8ProfileSection';
import { MOOSE_STUDIO_AVATARS } from '../icons8Assets';
import { icons8Audio } from '../../../services/icons8Audio';

describe('Icons8 Experience Suite', () => {
  beforeEach(() => {
    localStorage.clear();
    useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS } });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  describe('useIcons8Experience store', () => {
    it('initializes with default options enabled', () => {
      const { options } = useIcons8Experience.getState();
      expect(options.enabled).toBe(true);
      expect(options.icons).toBe(true);
      expect(options.illustrations).toBe(true);
      expect(options.photos).toBe(true);
      expect(options.music).toBe(true);
      expect(options.audioFeedback).toBe(true);
    });

    it('toggles master switch and persists to localStorage', () => {
      useIcons8Experience.getState().toggleMaster();
      expect(useIcons8Experience.getState().options.enabled).toBe(false);
      const saved = JSON.parse(localStorage.getItem(ICONS8_OPTIONS_KEY) || '{}');
      expect(saved.enabled).toBe(false);

      useIcons8Experience.getState().toggleMaster();
      expect(useIcons8Experience.getState().options.enabled).toBe(true);
    });

    it('updates individual sub-options cleanly', () => {
      useIcons8Experience.getState().update({ music: false, volume: 50 });
      const { options } = useIcons8Experience.getState();
      expect(options.music).toBe(false);
      expect(options.volume).toBe(50);
      expect(options.enabled).toBe(true);
    });
  });

  describe('Icons8Illustration component', () => {
    it('renders vector SVG illustration when enabled', () => {
      const { container } = render(
        <Icons8Illustration
          motif="empty-orders"
          title="Zero orders today"
          subtitle="Stage orders in the basket"
        />,
      );
      expect(container.querySelector('svg')).toBeTruthy();
      expect(screen.getByText('Zero orders today')).toBeTruthy();
      expect(screen.getByText('Stage orders in the basket')).toBeTruthy();
    });

    it('renders minimal text fallback when illustrations are disabled', () => {
      useIcons8Experience.getState().update({ illustrations: false });
      const { container } = render(
        <Icons8Illustration
          motif="empty-orders"
          title="Zero orders today"
          subtitle="Stage orders in the basket"
        />,
      );
      expect(container.querySelector('svg')).toBeNull();
      expect(screen.getByText('Zero orders today')).toBeTruthy();
    });

    it('renders minimal text fallback when master toggle is off', () => {
      useIcons8Experience.getState().update({ enabled: false });
      const { container } = render(
        <Icons8Illustration
          motif="empty-orders"
          title="Zero orders today"
          subtitle="Stage orders in the basket"
        />,
      );
      expect(container.querySelector('svg')).toBeNull();
      expect(screen.getByText('Zero orders today')).toBeTruthy();
    });
  });

  describe('Icons8Icon component', () => {
    it('renders SVG icon when enabled', () => {
      const { container } = render(<Icons8Icon name="orders" size={16} />);
      expect(container.querySelector('svg')).toBeTruthy();
    });

    it('returns null when master toggle is disabled', () => {
      useIcons8Experience.getState().update({ enabled: false });
      const { container } = render(<Icons8Icon name="orders" size={16} />);
      expect(container.querySelector('svg')).toBeNull();
    });

    it('returns null when icons sub-option is disabled', () => {
      useIcons8Experience.getState().update({ icons: false });
      const { container } = render(<Icons8Icon name="orders" size={16} />);
      expect(container.querySelector('svg')).toBeNull();
    });
  });

  describe('local synthesized audio safety', () => {
    it('fails closed when a browser blocks AudioContext construction', () => {
      vi.stubGlobal('AudioContext', class {
        constructor() { throw new Error('Audio device unavailable'); }
      });
      expect(icons8Audio.toggleAmbient()).toBe(false);
      expect(icons8Audio.isPlayingAmbient()).toBe(false);
      expect(() => icons8Audio.playChime('order')).not.toThrow();
    });

    it('does not start audio when its feature or volume is disabled', () => {
      useIcons8Experience.getState().update({ enabled: false, music: false, volume: 0 });
      expect(icons8Audio.toggleAmbient()).toBe(false);
      expect(icons8Audio.isPlayingAmbient()).toBe(false);
    });
  });

  describe('Icons8ProfileSection component', () => {
    it('renders the master toggle switch without claiming a paid subscription', () => {
      render(<Icons8ProfileSection />);
      expect(screen.getByText('Icons & presentation')).toBeTruthy();
      expect(screen.getByText('Enabled')).toBeTruthy();
      const toggle = screen.getByRole('switch', { name: /Enable or disable enhanced icons and presentation/i });
      expect(toggle.getAttribute('aria-checked')).toBe('true');
    });

    it('clicking master switch toggles the entire suite', () => {
      render(<Icons8ProfileSection />);
      const toggle = screen.getByRole('switch', { name: /Enable or disable enhanced icons and presentation/i });
      fireEvent.click(toggle);
      expect(useIcons8Experience.getState().options.enabled).toBe(false);
      expect(screen.getByText('Disabled')).toBeTruthy();
    });

    it('converts a locally authored SVG avatar to the PNG format required by the profile API', async () => {
      class MockImage {
        onload: (() => void) | null = null;
        set src(_value: string) { this.onload?.(); }
      }
      vi.stubGlobal('Image', MockImage);
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        drawImage: vi.fn(),
      } as unknown as CanvasRenderingContext2D);
      vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL')
        .mockReturnValue('data:image/png;base64,QUJD');
      const onSelect = vi.fn();
      render(<Icons8ProfileSection onSelectPhoto={onSelect} />);

      expect(screen.getByText('Illustrated profile avatars')).toBeTruthy();
      const avatar = MOOSE_STUDIO_AVATARS[1];
      const button = screen.getByTitle(new RegExp(avatar.name, 'i'));
      fireEvent.click(button);

      await waitFor(() => expect(onSelect).toHaveBeenCalledTimes(1));
      expect(onSelect).toHaveBeenCalledWith('data:image/png;base64,QUJD', avatar.id);
      expect(button).toHaveAttribute('aria-pressed', 'true');
      // The choice is pending until the parent saves the profile successfully.
      expect(useIcons8Experience.getState().options.curatedAvatar).toBe(DEFAULT_ICONS8_OPTIONS.curatedAvatar);
    });

    it('rejects base64 PNGs exceeding the API 200KB decoded-byte cap', async () => {
      class MockImage {
        onload: (() => void) | null = null;
        set src(_value: string) { this.onload?.(); }
      }
      vi.stubGlobal('Image', MockImage);
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        drawImage: vi.fn(),
      } as unknown as CanvasRenderingContext2D);
      vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL')
        .mockReturnValue('data:image/png;base64,' + 'QUJD'.repeat(66668));
      await expect(rasterizeCuratedAvatar('data:image/svg+xml;utf8,%3Csvg%2F%3E'))
        .rejects.toThrow(/image limit/);
    });

    it('ignores an avatar decode that completes after the picker unmounts', async () => {
      const pending: Array<{ onload: (() => void) | null }> = [];
      class DeferredImage {
        onload: (() => void) | null = null;
        onerror: (() => void) | null = null;
        set src(_value: string) { pending.push(this); }
      }
      vi.stubGlobal('Image', DeferredImage);
      vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
        drawImage: vi.fn(),
      } as unknown as CanvasRenderingContext2D);
      vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL')
        .mockReturnValue('data:image/png;base64,QUJD');
      const onSelect = vi.fn();
      const view = render(<Icons8ProfileSection onSelectPhoto={onSelect} />);
      fireEvent.click(screen.getByRole('button', {
        name: 'Select avatar: ' + MOOSE_STUDIO_AVATARS[0].name,
      }));
      expect(pending).toHaveLength(1);
      view.unmount();
      await act(async () => { pending[0].onload?.(); });
      expect(onSelect).not.toHaveBeenCalled();
    });

    it('highlights the saved avatar when appearance settings are reopened', () => {
      const saved = MOOSE_STUDIO_AVATARS[1];
      useIcons8Experience.getState().setCuratedAvatar(saved.id);
      render(<Icons8ProfileSection />);
      expect(screen.getByRole('button', { name: 'Select avatar: ' + saved.name }))
        .toHaveAttribute('aria-pressed', 'true');
    });

    it('unlocks every avatar after a local SVG rendering failure', async () => {
      class BrokenImage {
        onload: (() => void) | null = null;
        onerror: (() => void) | null = null;
        set src(_value: string) { this.onerror?.(); }
      }
      vi.stubGlobal('Image', BrokenImage);
      const onSelect = vi.fn();
      render(<Icons8ProfileSection onSelectPhoto={onSelect} />);
      const avatar = screen.getByRole('button', { name: `Select avatar: ${MOOSE_STUDIO_AVATARS[0].name}` });
      fireEvent.click(avatar);
      await waitFor(() => expect(screen.getByText(/Could not prepare this avatar/)).toBeVisible());
      expect(onSelect).not.toHaveBeenCalled();
      expect(avatar).not.toBeDisabled();
    });

    it('announces the selected style/category and respects disabled sound settings', () => {
      useIcons8Experience.getState().update({ audioFeedback: false, volume: 0 });
      render(<Icons8ProfileSection />);
      const rounded = screen.getByRole('button', { name: /Rounded vectors/i });
      expect(rounded).toHaveAttribute('aria-pressed', 'false');
      fireEvent.click(rounded);
      expect(rounded).toHaveAttribute('aria-pressed', 'true');
      expect(screen.getByRole('button', { name: 'Test notification chime' })).toBeDisabled();
      expect(screen.getByRole('button', { name: /Play focus ambient music/i })).toBeDisabled();
    });

    it('provides local synthesized ambient audio and chime testing controls', () => {
      const chimeSpy = vi.spyOn(icons8Audio, 'playChime').mockImplementation(() => {});
      const ambientSpy = vi.spyOn(icons8Audio, 'toggleAmbient').mockReturnValue(true);

      render(<Icons8ProfileSection />);
      const testChimeBtn = screen.getByRole('button', { name: /Test notification chime/i });
      fireEvent.click(testChimeBtn);
      expect(chimeSpy).toHaveBeenCalledWith('order');

      const ambientBtn = screen.getByRole('button', { name: /Play Focus Ambient/i });
      fireEvent.click(ambientBtn);
      expect(ambientSpy).toHaveBeenCalled();
    });
  });
});
