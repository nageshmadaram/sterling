/**
 * Dynamic Expo config that embeds build identity for version compatibility.
 * Falls back to app.json for static fields.
 *
 * Usage: STERLING_BUILD_SHA=<sha> npx expo start
 * In CI: STERLING_BUILD_SHA=$GITHUB_SHA npx expo export
 */
import type { ExpoConfig } from 'expo/config';

const staticConfig = require('./app.json');
const buildSha = process.env.STERLING_BUILD_SHA || 'UNKNOWN';

const config: ExpoConfig = {
  ...staticConfig.expo,
  extra: {
    ...(staticConfig.expo?.extra || {}),
    buildSha,
    apiContract: 'sterling-api-v1',
    buildTimestamp: new Date().toISOString(),
  },
};

export default config;
