import { Image } from 'expo-image';
import type { StyleProp, ImageStyle } from 'react-native';
import { GLYPHS } from './glyphs';
import { glyphSvg } from './glyphSvg';

/** A Sterling glyph (original icon set) for the mobile app. Unknown names render nothing. */
export function Glyph({ name, size = 20, color, style }: { name: string; size?: number; color?: string; style?: StyleProp<ImageStyle> }) {
  const glyph = GLYPHS[name];
  if (!glyph) return null;
  return (
    <Image source={{ uri: `data:image/svg+xml;utf8,${encodeURIComponent(glyphSvg(glyph))}` }}
      style={[{ width: size, height: size }, style]} tintColor={color} contentFit="contain"
      accessible={false} importantForAccessibility="no" />
  );
}
