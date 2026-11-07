"""Atomic operator credential edits: durable first, then revoke app sessions."""
import re
from dataclasses import replace
from app.services import db
from app.services.auth import user_store
from app.core.passwords import hash_password


def manage(actor_id: str, action: str, username: str, password: str, *, target_id: str | None = None, role: str | None = None, active: bool | None = None, features: dict | None = None, configuration: dict | None = None, visibility: dict | None = None, tier: str | None = None):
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
    if action == 'update' and target is None:
        raise ValueError('User not found.')
    chosen_role = role or (target.role if target else 'user')
    if chosen_role not in ('admin', 'user'):
        raise ValueError('Role must be administrator or user.')
    if chosen_role == 'admin' and (target is None or target.role != 'admin'):
        raise ValueError('Only one designated administrator is allowed.')
    from app.services.auth import account_policy, configuration_policy
    if tier is not None and tier not in account_policy.USER_TIERS:
        raise ValueError('Choose Sterling Basic, Pro or Pro+.')
    if chosen_role == 'admin' and tier is not None:
        raise ValueError('The singleton administrator has no customer tier.')
    # Existing unclassified identities retain their previous delegation only
    # when already explicitly granted; actual API-created users default Basic.
    previous_tier = account_policy.read(target.id).tier if target and target.role != 'admin' else None
    chosen_tier = tier or previous_tier or 'basic'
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
    if action == 'add' and chosen_tier == 'basic' and features is not None and features.get('kite'):
        raise ValueError('Sterling Basic cannot receive Kite.')
    # Presentation visibility must not retain a dormant Kite flag for Basic,
    # even when an older API client sends the former all-visible defaults.
    effective_visibility = dict(visibility or {})
    if action == 'add' and chosen_tier == 'basic':
        effective_visibility['kite'] = False
    if action == 'add' and configuration is not None:
        if chosen_tier == 'basic' and any(entry['visible'] or entry['grants'] for entry in configuration.values()):
            raise ValueError('Sterling Basic cannot access administration or configuration sections.')
        if chosen_tier != 'pro_plus' and any(entry['grants'] for entry in configuration.values()):
            raise ValueError('Only Sterling Pro+ can receive configuration editing grants.')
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
            if chosen_role != 'admin':
                c.execute("""INSERT INTO user_account_tiers(user_id,tier) VALUES(?,?)
                    ON CONFLICT(user_id) DO UPDATE SET tier=excluded.tier""",
                    (candidate.id, chosen_tier))
                if chosen_tier != 'pro_plus':
                    c.execute('DELETE FROM user_configuration_grants WHERE user_id=?', (candidate.id,))
                if chosen_tier == 'basic':
                    c.execute("UPDATE user_feature_grants SET enabled=0 WHERE user_id=? AND feature='kite'", (candidate.id,))
                    c.execute("UPDATE user_workspace_visibility SET visible=0 WHERE user_id=? AND feature='kite'", (candidate.id,))
                    c.execute('UPDATE user_configuration_sections SET visible=0 WHERE user_id=?', (candidate.id,))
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
                              (candidate.id, feature, int(effective_visibility.get(feature, True))))
                for section, policy in (configuration or {}).items():
                    c.execute('INSERT INTO user_configuration_sections VALUES(?,?,?)', (candidate.id, section, int(policy['visible'])))
                    for grant in policy['grants']:
                        c.execute('INSERT INTO user_configuration_grants VALUES(?,?,?,?,?,?,?)',
                                  (candidate.id, section, grant['action'], grant['resource_id'], grant['expires_at_ms'], actor_id, candidate.updated_at_ms))
            from app.services.auth.account_policy import audit
            event_id = audit(c, actor_id, candidate.id, 'user.' + action,
                  {'username': target.username, 'role': target.role, 'tier': previous_tier, 'active': target.is_active} if target else {},
                  {'username': candidate.username, 'role': candidate.role, 'tier': chosen_tier if chosen_role != 'admin' else 'admin', 'active': candidate.is_active, **({'features': features or dict.fromkeys(account_policy.FEATURES, False), 'configuration': configuration or {}, 'visibility': {f: effective_visibility.get(f, True) for f in account_policy.FEATURES}} if action == 'add' else {})},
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
