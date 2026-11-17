"""Public, protected-browser destinations; no credentials or sign-in bypass links."""
def web_url(section: str) -> str | None:
    from app.services import public_access
    paths={'user':'/login','admin':'/administration'}
    if section not in paths:return None
    try:
        origin=public_access.validate_origin(public_access.status().get('app_url',''))
        return origin+paths[section]
    except Exception:return None
