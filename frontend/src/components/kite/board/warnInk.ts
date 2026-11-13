/**
 * Colour for warning TEXT on the board panels.
 *
 * The plain amber (`k.amber`) is for fills, dots and tints; as text it is about 2:1 on a white page,
 * too faint for a safety notice. `--k-warn-ink` is the token made to be read as text, and it flips to
 * a light gold on dark themes. Use this for the colour of warning text, never for a background.
 */
export const WARN_INK = 'var(--k-warn-ink)';
