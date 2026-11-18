"""Atomic operator credential edits: durable first, then revoke app sessions."""
import re
from dataclasses import replace
from app.services import db
from app.services.auth import user_store
from app.core.passwords import hash_password


def manage(actor_id: str, action: str, username: str, password: str, *, target_id: str | None = None, role: str | None = None, active: bool | None = None, features: dict | None = None, configuration: dict | None = None, visibility: dict | None = None):
    actor = user_store.get_by_id(actor_id)
    if not actor or not actor.is_active or actor.role != 'admin':
        raise PermissionError('Administrator access required')
    username = username.strip()
    if not re.fullmatch(r'[A-Za-z0-9_.@-]{3,64}', username):
        raise ValueError('Username must contain 3–64 letters, numbers, dots, @, underscores or dashes.')
    if action not in ('update', 'add'):
        raise ValueError('Unknown operator action')
    if (action == 'add' or password) and (len(password) < 12 or user_store._is_weak_admin_password(password)):
        raise ValueError('Use a password of at least 12 characters that is not common.')
    if len(password) > 256:
        raise ValueError('Password must be at most 256 characters.')
    if not db._available:
        raise RuntimeError('Credential storage unavailable; nothing changed.')
    target = user_store.get_by_id(target_id or actor_id) if action == 'update' else None
    if target is not None and target.archived_at_ms is not None:
        raise ValueError('Removed account cannot be edited or reactivated. Create a new account.')
    if action == 'update' and target is None:
        raise ValueError('User not found.')
    chosen_role = role or (target.role if target else 'user')
    if chosen_role not in ('admin', 'user'):
        raise ValueError('Role must be administrator or user.')
    if chosen_role == 'admin' and (target is None or target.role != 'admin'):
        raise ValueError('Only one designated administrator is allowed.')
    chosen_active = active if active is not None else (target.is_active if target else True)
    if target and (target.id == actor_id or target.id == 'default') and (not chosen_active or chosen_role != 'admin'):
        raise ValueError('Your own login and the primary Sterling administrator must remain active administrators.')
    if action == 'update':
        candidate = replace(target, username=username, password_hash=hash_password(password) if password else target.password_hash,
                            token_version=target.token_version+1, updated_at_ms=user_store._now_ms(), role=chosen_role, is_active=chosen_active)
    else:
        import uuid
        candidate = user_store._User(id='USR-'+uuid.uuid4().hex[:10].upper(), username=username,
                                     password_hash=hash_password(password), role=chosen_role, is_active=chosen_active)
    from app.services.auth import account_policy, configuration_policy
    if action != 'add' and (features is not None or configuration is not None or visibility is not None):
        raise ValueError('Use the access editor to change an existing user’s permissions.')
    if features is not None and (set(features) != set(account_policy.FEATURES)
            or any(type(v) is not bool for v in features.values())):
        raise ValueError('Provide explicit booleans for Kite, TV and Radio.')
    if visibility is not None and (set(visibility) != set(account_policy.FEATURES)
            or any(type(v) is not bool for v in visibility.values())):
        raise ValueError('Provide explicit workspace visibility booleans.')
    if configuration is not None:
        if set(configuration) - set(configuration_policy.SECTIONS):
            raise ValueError('Unknown configuration section.')
        for section, policy in configuration.items():
            if set(policy) != {'visible', 'grants'}:
                raise ValueError('Invalid configuration section fields.')
            configuration_policy.validate_section(section, **policy, now=candidate.updated_at_ms)
            if not policy['visible'] and policy['grants']:
                raise ValueError('Enable the section before granting actions.')
    import sqlite3
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            actor_row = c.execute("SELECT 1 FROM users u JOIN platform_admin a ON a.user_id=u.id WHERE u.id=? AND u.role='admin' AND u.is_active=1", (actor_id,)).fetchone()
            if not actor_row:
                raise PermissionError('Designated administrator access required')
            if c.execute('SELECT 1 FROM users WHERE username=? AND id<>?', (username,candidate.id)).fetchone():
                raise ValueError('That username is already in use.')
            if action == 'update':
                changed=c.execute('UPDATE users SET username=?, password_hash=?, token_version=?, updated_at_ms=?, role=?, is_active=? WHERE id=? AND token_version=?',
                                  (candidate.username,candidate.password_hash,candidate.token_version,candidate.updated_at_ms,candidate.role,int(candidate.is_active),target.id,target.token_version)).rowcount
                if changed != 1:raise RuntimeError('Operator changed meanwhile; reopen the form.')
            else:
                c.execute('INSERT INTO users (id,username,password_hash,role,is_active,token_version,created_at_ms,updated_at_ms) VALUES (?,?,?,?,?,?,?,?)',
                          (candidate.id,candidate.username,candidate.password_hash,candidate.role,int(candidate.is_active),candidate.token_version,candidate.created_at_ms,candidate.updated_at_ms))
            policy_revision = None
            if action == 'update':
                if target.is_active and not candidate.is_active:
                    # Suspend interactive/new-entry authority without detaching the
                    # broker or terminating its persisted protection workers.
                    c.execute('UPDATE user_feature_grants SET enabled=0,actor_id=?,updated_at_ms=? WHERE user_id=?',
                              (actor_id, candidate.updated_at_ms, candidate.id))
                    c.execute('UPDATE user_configuration_sections SET visible=0 WHERE user_id=?', (candidate.id,))
                    c.execute('DELETE FROM user_configuration_grants WHERE user_id=?', (candidate.id,))
                row = c.execute('SELECT revision FROM account_policy_revisions WHERE user_id=?', (candidate.id,)).fetchone()
                policy_revision = (int(row['revision']) if row else 0) + 1
                c.execute('INSERT INTO account_policy_revisions VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision',
                          (candidate.id, policy_revision))
            if action == 'add':
                policy_revision = 1
                c.execute('INSERT INTO account_policy_revisions VALUES(?,?)', (candidate.id, policy_revision))
                for feature in account_policy.FEATURES:
                    c.execute('INSERT INTO user_feature_grants VALUES(?,?,?,?,?)',
                              (candidate.id, feature, int((features or {}).get(feature, False)), actor_id, candidate.updated_at_ms))
                for feature in account_policy.FEATURES:
                    c.execute('INSERT INTO user_workspace_visibility(user_id,feature,visible) VALUES(?,?,?)',
                              (candidate.id, feature, int((visibility or {}).get(feature, True))))
                for section, policy in (configuration or {}).items():
                    c.execute('INSERT INTO user_configuration_sections VALUES(?,?,?)', (candidate.id, section, int(policy['visible'])))
                    for grant in policy['grants']:
                        c.execute('INSERT INTO user_configuration_grants VALUES(?,?,?,?,?,?,?)',
                                  (candidate.id, section, grant['action'], grant['resource_id'], grant['expires_at_ms'], actor_id, candidate.updated_at_ms))
            from app.services.auth.account_policy import audit
            event_id = audit(c, actor_id, candidate.id, 'user.' + action,
                  {'username': target.username, 'role': target.role, 'active': target.is_active} if target else {},
                  {'username': candidate.username, 'role': candidate.role, 'active': candidate.is_active, **({'features': features or dict.fromkeys(account_policy.FEATURES, False), 'configuration': configuration or {}, 'visibility': visibility or dict.fromkeys(account_policy.FEATURES, True)} if action == 'add' else {})},
                  candidate.updated_at_ms)
            if policy_revision is not None:
                c.execute('INSERT INTO auth_event_outbox(event_id,user_id,revision) VALUES(?,?,?)', (event_id,candidate.id,policy_revision))
            c.commit()
    except sqlite3.IntegrityError:
        raise ValueError('Identity conflicts with an existing username or administrator invariant.') from None
    except sqlite3.Error as exc:
        raise RuntimeError('Credential storage failed; nothing changed.') from exc
    user_store._users[candidate.id]=candidate
    return candidate


def archive(actor_id: str, target_id: str):
    """Remove a regular user from the directory without destroying audit identities.

    Durable, atomic revocation. Broker ownership or in-flight Telegram deliveries
    block removal: neither can safely be abandoned by account administration.
    """
    import sqlite3
    from dataclasses import replace
    from app.services.auth import account_policy

    actor = user_store.get_by_id(actor_id)
    target = user_store.get_by_id(target_id)
    if not actor or not actor.is_active or actor.role != 'admin':
        raise PermissionError('Administrator access required.')
    if target is None:
        raise ValueError('User not found.')
    if target.id in ('default', actor_id) or target.role != 'user':
        raise ValueError('The administrator account cannot be removed.')
    if target.archived_at_ms is not None:
        raise ValueError('This user has already been removed.')
    if not db.is_available():
        raise RuntimeError('Credential storage unavailable; nothing changed.')

    now = user_store._now_ms()
    # Release the former username for a new, independently provisioned identity.
    # Preserve the original name only in the immutable audit trail.
    import hashlib
    tombstone_name = 'removed-' + hashlib.sha256(target_id.encode('utf-8')).hexdigest()[:24]
    try:
        with db._conn() as c:
            c.execute('BEGIN IMMEDIATE')
            designated = c.execute("""SELECT 1 FROM users u JOIN platform_admin a
                ON a.user_id=u.id WHERE u.id=? AND u.role='admin'
                AND u.is_active=1""", (actor_id,)).fetchone()
            if designated is None:
                raise PermissionError('Designated administrator access required.')
            row = c.execute('SELECT role,token_version,archived_at_ms FROM users WHERE id=?',
                            (target_id,)).fetchone()
            if not row or row['archived_at_ms'] is not None or row['role'] != 'user':
                raise ValueError('Account changed; refresh before removing it.')
            if int(row['token_version']) != target.token_version:
                raise ValueError('Account changed; refresh before removing it.')
            # No broker detachment here. A suspended user can still own live
            # protection, pending orders, GTTs or an unknown recovery state.
            if c.execute('SELECT 1 FROM kite_accounts WHERE user_id=? LIMIT 1',
                         (target_id,)).fetchone():
                raise ValueError('Broker account assigned. Safely reassign or remove '
                                 'the broker connection first; user removal refused.')
            # A detached broker row does not prove order recovery is complete.
            # Refuse archival while canonical orders are unresolved or projection
            # / reconciliation is still pending. Do not delete or mutate intents.
            if c.execute("""SELECT 1 FROM kite_order_intents
                WHERE uid=? AND (
                    state NOT IN ('FILLED','REJECTED','CANCELLED')
                    OR reconciliation_required<>0 OR projection_pending<>0
                ) LIMIT 1""", (target_id,)).fetchone():
                raise ValueError('Unresolved broker order or recovery projection exists. '
                                 'Complete independent reconciliation before removing the user.')
            if c.execute('SELECT 1 FROM telegram_alert_legacy_leases WHERE user_id=? LIMIT 1',
                         (target_id,)).fetchone():
                raise ValueError('Telegram deliveries are in flight. Retry only after '
                                 'delivery workers finish and leases clear.')

            changed = c.execute("""UPDATE users SET is_active=0,password_hash='',username=?,
                token_version=token_version+1,archived_at_ms=?,updated_at_ms=?
                WHERE id=? AND token_version=? AND archived_at_ms IS NULL AND role='user'""",
                (tombstone_name,now,now,target_id,target.token_version)).rowcount
            if changed != 1:
                raise ValueError('Account changed; refresh before removing it.')
            # Revoke interactive features, grants and MFA material. Do not touch
            # journal owners or historical audit events.
            c.execute('UPDATE user_feature_grants SET enabled=0,actor_id=?,updated_at_ms=? WHERE user_id=?',
                      (actor_id,now,target_id))
            c.execute('UPDATE user_configuration_sections SET visible=0 WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM user_configuration_grants WHERE user_id=?',(target_id,))
            c.execute('UPDATE user_kite_login_grants SET enabled=0,actor_id=?,updated_at_ms=? WHERE user_id=?',
                      (actor_id,now,target_id))
            c.execute('DELETE FROM user_mfa_challenges WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM user_mfa_recovery WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM user_mfa_attempts WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM user_totp WHERE user_id=?',(target_id,))
            c.execute("UPDATE telegram_user_bindings SET status='revoked',nonce_hash=NULL,nonce_expires_ms=NULL,updated_ms=?,revision=revision+1 WHERE user_id=?",
                      (now,target_id))
            c.execute('DELETE FROM telegram_user_grants WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM telegram_user_desk_grants WHERE user_id=?',(target_id,))
            c.execute('DELETE FROM telegram_user_quick_links WHERE user_id=?',(target_id,))
            # Push subscriptions are delivery credentials. Retire them so a
            # removed user's saved browsers cannot receive future notifications.
            # Older installations may have no web-push schema yet.
            if c.execute("""SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='push_devices'""").fetchone():
                c.execute("""UPDATE push_devices SET enabled=0,subscription_enc=''
                    WHERE uid=?""",(target_id,))
            # Drop saved legacy chat destinations; do not change fenced cutover
            # routing/leases or shared operator-bot configuration.
            c.execute("UPDATE system_config SET value='[]' WHERE key=?", ('kite_tg_targets:'+target_id,))
            prior = c.execute('SELECT revision FROM account_policy_revisions WHERE user_id=?',
                              (target_id,)).fetchone()
            revision = (int(prior['revision']) if prior else 0) + 1
            c.execute('INSERT INTO account_policy_revisions VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET revision=excluded.revision',
                      (target_id,revision))
            event_id = account_policy.audit(c,actor_id,target_id,'user.archive',
                          {'username':target.username,'active':target.is_active},
                          {'archived':True,'active':False},now)
            c.execute('INSERT INTO auth_event_outbox(event_id,user_id,revision) VALUES(?,?,?)',
                      (event_id,target_id,revision))
            c.commit()
    except sqlite3.Error as exc:
        raise RuntimeError('Account removal could not be committed; nothing changed.') from exc
    result = replace(target, is_active=False, password_hash='',username=tombstone_name,
                     token_version=target.token_version+1,archived_at_ms=now,updated_at_ms=now)
    user_store._users[target_id] = result
    return result
