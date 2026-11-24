import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    globalSetup: './scripts/prepare-vitest-artifacts.mjs',
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
    // Vitest blanks CSS it does not process, so `*.css?raw` imports used by
    // stylesheet contract tests resolved to ''. Process only raw CSS reads.
    css: { include: [/\.css\?raw$/] },
    exclude: ['**/node_modules/**', '**/dist/**', 'e2e/**', '**/*.e2e.{test,spec}.{js,mjs,cjs,ts,mts,cts,jsx,tsx}'],
  },
});
