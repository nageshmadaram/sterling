import '@testing-library/jest-dom';
import { afterEach } from 'vitest';

afterEach(() => {
  try {
    sessionStorage.removeItem('sterling.auth.pending-mfa.v1');
    localStorage.clear();
  } catch { /* ignore */ }
});

