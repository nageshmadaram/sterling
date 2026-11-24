import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

export default function prepareVitestArtifacts() {
  for (const script of [
    'scripts/build-media-styles.mjs',
    'scripts/build-sdl-tokens.mjs',
  ]) {
    execFileSync(process.execPath, [path.join(root, script)], {
      cwd: root,
      stdio: 'inherit',
    });
  }
}
