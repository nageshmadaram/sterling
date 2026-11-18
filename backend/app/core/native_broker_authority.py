"""Read-only presence check. Never decrypts or creates a broker credential row."""


def native_broker_authority_present():
    from app.services import db
    if not db.is_available():
        return True  # Startup cannot certify absent broker authority without its store.
    try:
        with db.connection() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='broker_connections'").fetchone():
                return False
            return c.execute("SELECT 1 FROM broker_connections WHERE credentials_enc<>'' OR token_enc<>'' LIMIT 1").fetchone() is not None
    except Exception:
        return True  # Unreadable metadata is never evidence that no credential exists.
