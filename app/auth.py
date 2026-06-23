"""Authentication dependencies.

Two kinds of caller:

* Admin (you): manages sites and triggers ingestion. Authenticated with the
  ADMIN_TOKEN via the ``Authorization: Bearer <token>`` header.

* Website widget (the public): only asks questions. Authenticated with that
  site's own ``api_token``, sent as the ``X-Site-Token`` header. The token both
  identifies WHICH site to answer for and authorises the call — so a token can
  never reach another site's content.
"""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from . import store
from .config import settings
from .models import SiteOut


def require_admin(authorization: str = Header(default="")) -> None:
    expected = f"Bearer {settings.admin_token}"
    if not settings.admin_token or settings.admin_token == "change-me":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ADMIN_TOKEN is not configured. Set it in your .env file.",
        )
    if authorization != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin token.",
        )


def resolve_site(x_site_token: str = Header(default="")) -> SiteOut:
    if not x_site_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Site-Token header.",
        )
    site = store.get_site_by_token(x_site_token)
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unknown site token.",
        )
    return site
