"""Private administrator diagnostics. Never read customer broker/strategy state."""
from __future__ import annotations


def deployments() -> str:
    from app.api.v1.endpoints import release_control
    state, age = release_control._record(release_control._state() / 'status.json')
    manifest, _ = release_control._record(release_control._state() / 'published.json')
    verified = release_control._verified_manager(state) and age is not None and age <= 15_000
    short = lambda value: value[:12] if release_control._sha(value) else 'Not verified'
    lines = ['🚀 Deployments', 'Published frontend: ' + short(manifest.get('sha'))]
    if verified:
        lines += ['Running backend: ' + short(state.get('backend_runtime_sha')),
                  'Public frontend: ' + short(state.get('cloudflare_release_commit'))]
        notice = state.get('deployment_notification') or {}
        code = notice.get('state', 'not_checked') if isinstance(notice, dict) else 'not_checked'
        labels = {'sent':'Delivered', 'already_notified':'Previously delivered',
                  'pending':'Sending', 'retrying':'Retry scheduled',
                  'unconfigured':'Admin bot is not configured', 'disabled':'Disabled by operator',
                  'awaiting_verification':'Waiting for verified publication'}
        lines.append('Admin announcement: ' + labels.get(code, 'Not confirmed'))
    else:
        lines.append('Live manager evidence is unavailable or stale. Publication above is stored evidence only.')
    lines += ['Frontend and backend versions may differ after a verified UI-only release.',
              'This menu never merges, deploys, restarts services or changes trading controls.']
    return '\n'.join(lines)


def approvals() -> str:
    from app.services.auth import telegram_user_policy as policy
    rows = policy.list_for_admin('default')
    verified = 0
    requested = 0
    notification_requests = 0
    for row in rows:
        binding = row.get('binding')
        if not row.get('active', True) or binding is None:
            continue
        verified += binding.status == 'verified'
        if binding.status=='approved':
            from app.services.notifications import telegram_user_signals as updates
            notification_requests += bool(updates.requested(binding) and policy.alert_route_status(row['user_id'])['mode']!='user_bot')
        requested += bool(row.get('dashboard_requested_ms') and not
                          {'account_health','broker_read','signals_read'}.issubset(binding.features))
    return ('👥 Telegram access review\n'
            f'Verified identities awaiting approval: {verified}\n'
            f'Read-only dashboard requests: {requested}\n'
            f'New-signal notification requests awaiting private routing: {notification_requests}\n'
            'Open Sterling → Administration → Telegram → User access to review each identity and permission.\n'
            'Permissions and alert-route activation are never granted from this bot.')
