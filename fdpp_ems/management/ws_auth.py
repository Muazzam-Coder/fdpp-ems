from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken


@database_sync_to_async
def get_user_from_access_token(token):
    try:
        validated = AccessToken(token)
        return get_user_model().objects.get(pk=validated['user_id'], is_active=True)
    except (TokenError, KeyError, ValueError, get_user_model().DoesNotExist):
        return None


class JWTAuthMiddleware:
    """Allow browser WebSockets to authenticate with ?token=<JWT access token>."""
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get('query_string', b'').decode('utf-8'))
        token = query.get('token', [None])[0]
        if not token:
            headers = dict(scope.get('headers', []))
            authorization = headers.get(b'authorization', b'').decode('utf-8')
            if authorization.lower().startswith('bearer '):
                token = authorization[7:].strip()
        if token:
            user = await get_user_from_access_token(token)
            if user is not None:
                scope = dict(scope)
                scope['user'] = user
        return await self.inner(scope, receive, send)
