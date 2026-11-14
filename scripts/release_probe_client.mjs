// Test-only, read-only Node release evidence client. Never bundle into frontend.
import {initializeReleaseProbeKey, signReleaseProbe} from './release_probe_auth.mjs';
export const probeHeaders = pathname =>
  ({'X-Sterling-Release-Probe':signReleaseProbe(pathname,initializeReleaseProbeKey())});
