"""Helpers shared by the broker connection and broker research routers.

Kept separate so ``broker_research`` does not import ``brokers`` (which nests the
research router): that cycle made import order decide whether routes loaded.
"""
from contextlib import contextmanager

from fastapi import HTTPException
from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict

from app.services.auth import account_policy
from app.services.brokers import store
from app.services import research_workspace as research_archive


class BrokerRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def sanitized(request):
            try:
                return await original(request)
            except RequestValidationError:
                # FastAPI's default validation errors include rejected input.
                # Broker keys, authorization codes and tokens must never echo.
                raise HTTPException(422, 'Invalid broker request. Check required fields and supported lengths.') from None
        return sanitized


@contextmanager
def errors():
    try:
        yield
    except store.Denied as e:
        raise HTTPException(403, str(e)) from None
    except store.Conflict as e:
        raise HTTPException(409, str(e)) from None
    except store.BrokerError as e:
        raise HTTPException(422, str(e)) from None
    except (store.Unavailable, account_policy.PolicyUnavailable, research_archive.ResearchUnavailable) as e:
        raise HTTPException(503, str(e)) from None
    except PermissionError:
        raise HTTPException(403, 'This Sterling account cannot access broker research.') from None
    except research_archive.ResearchError as e:
        raise HTTPException(422, str(e)) from None


def live(user):
    if user.view or user.owner_uid or user.user_id.startswith('sim:'):
        raise HTTPException(403, 'Native broker connections are unavailable in Simulation.')
    policy = account_policy.read(user.user_id)
    if not policy.active:
        raise HTTPException(403, 'An active Sterling user is required.')


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
