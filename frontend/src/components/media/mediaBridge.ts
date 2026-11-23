import {readMediaSuggestions, type MediaSuggestion} from './mediaSuggestions';

export type MediaKind = 'tv' | 'radio';
export type MediaCommand = {
  action: 'section' | 'explore' | 'shortcut' | 'appearance' | 'theme' | 'search' | 'more' | 'startup' | 'suggest' | 'select-suggestion' | 'play-search' | 'collapse' | 'minimize' | 'sources' | 'back';
  value?: string;
  requestId?: string;
};
export type MediaSuggestionResponse = {query: string; items: MediaSuggestion[]; requestId?: string};
const common = new Set(['section','explore','shortcut','appearance','theme','search','more','startup','sources','suggest','select-suggestion','back']);
/** Sterling's players have one skin. */
export type MediaTheme = 'library';
// Legacy migration: skin ids saved or sent before the single Library skin are
// accepted and normalised to 'library'; anything else is rejected.
const LEGACY_MEDIA_THEMES = new Set(['spotify', 'youtube', 'ytmusic', 'netflix']);
export function normalizeMediaTheme(value: unknown): MediaTheme | null {
  if (value === 'library') return 'library';
  return typeof value === 'string' && LEGACY_MEDIA_THEMES.has(value) ? 'library' : null;
}
const validRequestId = (value: unknown): value is string => typeof value === 'string' && /^[a-zA-Z0-9-]{1,64}$/.test(value);

/** Copy only bounded display/player fields across the opaque iframe boundary. */
export function readMediaCommand(kind: MediaKind, value: unknown): MediaCommand | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const data = value as Record<string, unknown>;
  if (typeof data.action !== 'string' || !(common.has(data.action) ||
      (kind === 'tv' ? ['play-search','collapse'] : ['minimize']).includes(data.action))) return null;
  const result: MediaCommand = {action: data.action as MediaCommand['action']};
  // The host cannot send arbitrary URLs, event names or selectors into the
  // opaque-origin media iframe. Section routes are explicit allowlists.
  if(result.action==='section'){
    const destinations=kind==='tv'
      ? new Set(['channels','search','liked','guide'])
      : new Set(['home','search','library','liked']);
    if(typeof data.value!=='string'||!destinations.has(data.value))return null;
    result.value=data.value;
  }
  if (['shortcut','appearance','theme','search','suggest','select-suggestion'].includes(result.action)) {
    const limit = result.action === 'select-suggestion' ? 4096 : result.action === 'shortcut' ? 20 : 200;
    if (typeof data.value !== 'string' || data.value.length > limit) return null;
    if (result.action === 'appearance' && !['light','dark','grey'].includes(data.value)) return null;
    if (result.action === 'select-suggestion' && !data.value.trim()) return null;
    result.value = data.value;
    if (result.action === 'theme') {
      const theme = normalizeMediaTheme(data.value);
      if (!theme) return null;
      result.value = theme;
    }
  }
  if (result.action === 'suggest' && data.requestId !== undefined) {
    if (!validRequestId(data.requestId)) return null;
    result.requestId = data.requestId;
  }
  return result;
}

export function readMediaSuggestionResponse(value: unknown): MediaSuggestionResponse | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const data = value as Record<string, unknown>;
  if (typeof data.query !== 'string' || data.query.length > 200) return null;
  if (data.requestId !== undefined && !validRequestId(data.requestId)) return null;
  return {query: data.query, items: readMediaSuggestions(data.items),
    ...(data.requestId === undefined ? {} : {requestId: data.requestId as string})};
}
