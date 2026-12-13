"""Negotiate gzip for historical replay calendar JSON only."""
from starlette.middleware.gzip import GZipMiddleware


class ReplayCompression:
    def __init__(self, app):
        self.app = app
        self.compressed = GZipMiddleware(app, minimum_size=1024, compresslevel=3)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/api/v1/simulation/available-dates":
            await self.compressed(scope, receive, send)
        else:
            await self.app(scope, receive, send)
