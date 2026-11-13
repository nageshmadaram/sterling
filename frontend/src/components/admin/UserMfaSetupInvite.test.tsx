import { beforeEach, afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { UserMfaSetupInvite } from './CentralIntegrations';

const api = vi.hoisted(() => ({ post: vi.fn(), get: vi.fn(), put: vi.fn() }));
vi.mock('../../utils/api', () => ({ api }));
beforeEach(() => {vi.clearAllMocks();api.post.mockResolvedValue({sent:true,message:'Invitation delivered'});});
afterEach(cleanup);

it('sends only a scoped, nonsecret invitation through admin action', async () => {
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}>
    <UserMfaSetupInvite userId="customer-3" />
  </QueryClientProvider>);
  expect(screen.getByText(/setup QR and manual key are displayed only after/i)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button',{name:'Send secure MFA setup invitation'}));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith(
    '/api/v1/admin/users/customer-3/telegram/mfa/setup-invite', {},
  ));
  expect(screen.getByText(/recipient must sign in/i)).toBeInTheDocument();
});
