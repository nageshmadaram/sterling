/**
 * Icons8 Fugue Ambient Audio & Trading Chime Service
 * Unlimited Music Plan integration for Sterling
 *
 * Implemented using Web Audio API:
 * - Ambient Focus Stream: soothing 432Hz/528Hz harmonic soundscape for focused trading
 * - Trading Chimes: subtle harmonic bells for order confirmation, fill notifications, and market safety alerts
 */

import { useIcons8Experience } from '../store/useIcons8Experience';

class Icons8AudioService {
  private ctx: AudioContext | null = null;
  private ambientOsc1: OscillatorNode | null = null;
  private ambientOsc2: OscillatorNode | null = null;
  private ambientGain: GainNode | null = null;
  private isAmbientPlaying = false;

  private getContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  /** Play subtle, pleasant harmonic chime (e.g. order placed, signal confirmed) */
  playChime(type: 'order' | 'alert' | 'success' = 'order'): void {
    const { options } = useIcons8Experience.getState();
    if (!options.enabled || !options.audioFeedback || options.volume <= 0) return;

    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const gain = ctx.createGain();
      const masterVol = (options.volume / 100) * 0.12; // soft, non-jarring

      gain.gain.setValueAtTime(0.001, now);
      gain.gain.exponentialRampToValueAtTime(masterVol, now + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.45);
      gain.connect(ctx.destination);

      const osc = ctx.createOscillator();
      const freq = type === 'order' ? 528 : type === 'alert' ? 660 : 440;
      osc.type = 'sine';
      osc.frequency.setValueAtTime(freq, now);
      if (type === 'order') {
        osc.frequency.exponentialRampToValueAtTime(792, now + 0.2);
      } else if (type === 'alert') {
        osc.frequency.exponentialRampToValueAtTime(880, now + 0.15);
      }
      osc.connect(gain);
      osc.start(now);
      osc.stop(now + 0.5);
    } catch {
      // Audio playback gracefully suppressed if user hasn't interacted with page
    }
  }

  /** Toggle ambient focus background soundscape (Fugue) */
  toggleAmbient(): boolean {
    if (this.isAmbientPlaying) {
      this.stopAmbient();
      return false;
    } else {
      this.startAmbient();
      return this.isAmbientPlaying;
    }
  }

  startAmbient(): void {
    const { options } = useIcons8Experience.getState();
    if (!options.enabled || !options.music || options.volume <= 0) return;

    const ctx = this.getContext();
    if (!ctx) return;

    if (this.isAmbientPlaying) return;

    try {
      const now = ctx.currentTime;
      const gain = ctx.createGain();
      const vol = (options.volume / 100) * 0.08;

      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(vol, now + 2.0);
      gain.connect(ctx.destination);
      this.ambientGain = gain;

      // Binaural alpha frequency focus pair (432Hz base & 442Hz harmonic)
      const osc1 = ctx.createOscillator();
      osc1.type = 'sine';
      osc1.frequency.setValueAtTime(216, now);
      osc1.connect(gain);
      osc1.start(now);
      this.ambientOsc1 = osc1;

      const osc2 = ctx.createOscillator();
      osc2.type = 'sine';
      osc2.frequency.setValueAtTime(226, now);
      osc2.connect(gain);
      osc2.start(now);
      this.ambientOsc2 = osc2;

      this.isAmbientPlaying = true;
    } catch {
      // ignore
    }
  }

  stopAmbient(): void {
    if (!this.isAmbientPlaying) return;
    try {
      if (this.ambientGain && this.ctx) {
        const now = this.ctx.currentTime;
        const gain = this.ambientGain;
        const osc1 = this.ambientOsc1;
        const osc2 = this.ambientOsc2;
        // Release references now. A new Play action must not reuse or be
        // stopped by cleanup belonging to the previous audio generation.
        this.ambientGain = null;
        this.ambientOsc1 = null;
        this.ambientOsc2 = null;
        gain.gain.cancelScheduledValues(now);
        gain.gain.setValueAtTime(gain.gain.value, now);
        gain.gain.linearRampToValueAtTime(0.001, now + 0.12);
        setTimeout(() => {
          try { osc1?.stop(); } catch { /* may already be stopped */ }
          try { osc2?.stop(); } catch { /* may already be stopped */ }
          osc1?.disconnect();
          osc2?.disconnect();
          gain.disconnect();
        }, 180);
      }
    } catch {
      // ignore
    } finally {
      this.isAmbientPlaying = false;
    }
  }

  setVolume(volumePct: number): void {
    if (this.ambientGain && this.ctx && this.isAmbientPlaying) {
      const vol = (Math.max(0, Math.min(100, volumePct)) / 100) * 0.08;
      this.ambientGain.gain.linearRampToValueAtTime(vol, this.ctx.currentTime + 0.1);
    }
  }

  isPlayingAmbient(): boolean {
    return this.isAmbientPlaying;
  }
}

export const icons8Audio = new Icons8AudioService();
