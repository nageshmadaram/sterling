/**
 * The outbound address, where an operator can copy it.
 *
 * Zerodha's API settings ask for addresses to be entered by hand, and an
 * operator reading them off a terminal and typing them into a browser is how a
 * digit gets transposed. So the value is shown here with a copy button.
 *
 * Two things this must not do. It must not imply an address is registered when
 * none is: an unrecorded address reads NOT RECORDED, not blank. And it must not
 * present a detected address as a broker-approved one. Sterling's background
 * observer uses independent public-IP echoes, but only the deployment record
 * and configured registration are displayed here. An unverified observation
 * must never grant permission to trade.
 */
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';

export interface EgressStatus {
  expected_ip: string | null;
  observed_ip: string | null;
  observed_at: string | null;
  router_generation: string | null;
  verified: boolean | null;
  reason: string;
  changed_from: string | null;
  record_command: string;
}

export const EGRESS_PATH = '/api/v1/operations/egress';
/** The user-maintained developer console is external to Sterling. */
export const KITE_DEVELOPER_PROFILE_URL = 'https://developers.kite.trade/profile';

function CopyButton({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      aria-label={`copy ${label}`}
      onClick={() => {
        void navigator.clipboard?.writeText(value).then(
          () => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1500);
          },
          () => setCopied(false),
        );
      }}
      style={{
        padding: '1px 6px',
        borderRadius: 4,
        border: '1px solid var(--k-border, #d3d6da)',
        background: 'transparent',
        color: copied ? '#59a96a' : '#475569',
        fontSize: 9.5,
        fontWeight: 600,
        cursor: 'pointer',
      }}
    >
      {copied ? 'copied' : 'copy'}
    </button>
  );
}

/** A lower-privilege, already-existing read-only status route. */
export const CONTINUITY_PATH = '/api/v1/continuity/status';

interface ContinuityEgress {
  expected: string | null;
  observed: string | null;
  observed_at: string | null;
  verified: boolean;
  reason: string;
}

interface ContinuitySnapshot {
  egress: ContinuityEgress;
}

/**
 * The detailed endpoint is admin-only; the session card is visible to ordinary
 * authenticated operators too. Fall back ONLY on 403/404 to the existing
 * authenticated continuity report. No mutation, IP discovery, or approval occurs.
 */
export async function readEgressStatus(): Promise<EgressStatus> {
  try {
    return await api.get<EgressStatus>(EGRESS_PATH);
  } catch (error) {
    const status = (error as { status?: number } | null)?.status;
    if (status !== 403 && status !== 404) throw error;
    const snapshot = await api.get<ContinuitySnapshot>(CONTINUITY_PATH);
    if (!snapshot?.egress) throw new Error('Continuity status did not contain an outbound IP assessment.');
    const egress = snapshot.egress;
    const expected = egress.expected || null;
    const observed = egress.observed || null;
    // Continuity reports only a boolean. "false" also covers stale/missing
    // evidence; never convert it into a false claim that the addresses differ.
    const mismatch = Boolean(expected && observed && expected !== observed);
    return {
      expected_ip: expected,
      observed_ip: observed,
      observed_at: egress.observed_at || null,
      router_generation: null,
      // A green verdict requires both values to be present and identical.
      // Never trust a contradictory or incomplete positive status.
      verified: mismatch ? false : egress.verified === true && Boolean(expected && observed) ? true : null,
      reason: egress.reason || 'Outbound IP verification is incomplete.',
      changed_from: null,
      record_command: 'scripts/sterlingctl egress',
    };
  }
}

function errorDescription(error: unknown): string {
  const status = (error as { status?: number } | null)?.status;
  if (status === 401) return 'Sign in to Sterling and retry the IP check.';
  if (status === 403) return 'Your account cannot read the IP status. Ask an administrator to check deployment access.';
  if (status === 404) return 'The IP status endpoint is missing from the running backend.';
  if (status && status >= 500) return 'The backend could not read the IP records. Check the server logs.';
  return 'Sterling could not reach its IP status service. Check the connection and retry.';
}

export function EgressAddressRow() {
  const { data, error, isPending, isError, isFetching, refetch } = useQuery<EgressStatus>({
    queryKey: ['operations-egress'],
    queryFn: readEgressStatus,
    staleTime: 60_000,
    retry: false,
  });

  const observed = data?.observed_ip || null;
  const expected = data?.expected_ip || null;
  const mismatch = Boolean(observed && expected && observed !== expected);
  // Fail closed for conflicting or missing fields, even if a response
  // accidentally returns verified:true. This is display-only.
  const verified = mismatch ? false : data?.verified === true && Boolean(observed && expected) ? true : null;
  const tone = verified === true ? 'var(--k-green)' : mismatch ? 'var(--k-red)' : 'var(--k-amber)';
  const word = isPending ? 'CHECKING' : isError ? 'UNAVAILABLE' : verified === true ? 'VERIFIED' : mismatch ? 'MISMATCH' : 'UNVERIFIED';

  const message = isPending ? 'Checking outbound IP…'
    : isError ? 'IP check is unavailable.'
    : verified === true ? 'Recorded outbound IP matches the registered IP.'
    : mismatch ? 'Outbound IP differs from the registered IP.'
    : data?.changed_from ? 'Your IP changed. Update your Kite IP settings.'
    : !observed && !expected ? 'Outbound IP and registration have not been recorded.'
    : !observed ? 'Outbound IP observation is missing.'
    : !expected ? 'Outbound IP observed; registration is missing.'
    : 'Outbound IP has not been verified.';

  return <div className="egress-address-section">
    <details className="kite-session-disclosure egress-summary" data-testid="egress-address">
    <summary><span style={{ color: tone }} aria-label={'egress ' + word}>{message}</span></summary>
    <div className="kite-session-disclosure-body">
      {isError ? (
        <p role="alert">{errorDescription(error)}</p>
      ) : isPending ? (
        <p role="status">Reading saved deployment IP evidence…</p>
      ) : (
        <>
          <div className="egress-ip-row"><span>Current IP</span><code>{observed || 'Not recorded'}</code>{observed && <CopyButton value={observed} label="observed outbound IP" />}</div>
          <div className="egress-ip-row"><span>Kite IP</span><code>{expected || 'Not recorded'}</code>{expected && <CopyButton value={expected} label="registered outbound IP" />}</div>
          {data?.observed_at && <p>Observed: {data.observed_at}</p>}
          {data?.reason && <p role="status">{data.reason}</p>}
          <p>“Kite IP” is Sterling’s recorded registration, not a live check of the Zerodha developer console. A detected address does not approve trading.</p>
          {!expected && <p>Check the address whitelisted in the Zerodha developer console before recording or accepting it. Do not register an unverified IP.</p>}
        </>
      )}
      <button type="button" onClick={() => void refetch()} disabled={isFetching}>{isFetching ? 'Checking…' : 'Retry IP check'}</button>
    </div>
    </details>
    <a
      href={KITE_DEVELOPER_PROFILE_URL}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Update Kite IP in developer portal (opens in new tab)"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 6,
        minHeight: 32,
        maxWidth: '100%',
        padding: '4px 0',
        fontSize: 11,
        fontWeight: 600,
        color: 'var(--k-blue-kite, #387ed1)',
        textDecoration: 'underline',
        textUnderlineOffset: 3,
      }}
    >
      Update Kite IP <span aria-hidden="true">↗</span>
    </a>
  </div>;
}

export default EgressAddressRow;
