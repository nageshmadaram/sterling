import { k } from '../../../styles/kiteUI';

/**
 * Colour for warning TEXT on the board panels.
 *
 * The plain amber (`k.amber`) is for fills, dots and tints; as text it is about 2:1 on a white page,
 * too faint for a safety notice. `--k-warn-ink` is the token made to be read as text, and it flips to
 * a light gold on dark themes. Use this for the colour of warning text, never for a background.
 */
export const WARN_INK = 'var(--k-warn-ink)';

/**
 * The readable colour for TEXT drawn in a tone. Only the plain amber is swapped; every other tone
 * (green, red, blue, dim) is returned unchanged. Use it for `color:` only: tints, borders and dots
 * keep the plain amber, since a pale fill is what makes the ink readable on top of it.
 */
export const inkOf = (tone: string): string => (tone === k.amber ? WARN_INK : tone);
