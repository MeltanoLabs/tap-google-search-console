# Copyright (c) 2026-2027 Meltano.

"""google-search-console tap class."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from typing import TYPE_CHECKING

from google.auth import exceptions
from google.oauth2 import credentials, service_account
from googleapiclient.discovery import build  # type: ignore[import-untyped]
from singer_sdk import Tap
from singer_sdk import typing as th  # JSON schema typing helpers

from tap_google_search_console import streams

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Sequence

    from google.auth.transport import Request, Response

SCOPES = [
    "https://www.googleapis.com/auth/webmasters",
    "https://www.googleapis.com/auth/webmasters.readonly",
]

API_SERVICE_NAME = "searchconsole"
API_VERSION = "v1"


class ProxyOAuthCredentials(credentials.Credentials):
    """Google OAuth credentials that refresh the access token through a proxy."""

    def __init__(
        self,
        token: str | None,
        refresh_token: str | None,
        refresh_proxy_url: str | None,
        refresh_proxy_url_auth: str | None,
    ) -> None:
        """Initialise the credentials with the token and the proxy that refreshes it."""

        # google-auth passes `scopes` by keyword
        def refresh_handler(
            request: Request,
            scopes: Sequence[str],  # noqa: ARG001
        ) -> tuple[str, datetime]:
            if not refresh_proxy_url or not refresh_token:
                msg = (
                    "Insufficient config for proxy token refresh - "
                    "'refresh_proxy_url' and 'refresh_token' required"
                )
                raise ValueError(msg)

            response: Response = request(
                refresh_proxy_url,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": refresh_proxy_url_auth,
                },
                body=json.dumps(
                    {
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_token,
                    }
                ),
            )

            if response.status != HTTPStatus.OK:
                raise exceptions.RefreshError(response.data)

            data: dict = json.loads(response.data)
            access_token = data["access_token"]
            # google-auth compares the expiry with the UTC time without a time zone
            now = datetime.now(tz=timezone.utc).replace(tzinfo=None)
            expiry = now + timedelta(seconds=data["expires_in"])

            return access_token, expiry

        super().__init__(token, refresh_handler=refresh_handler)


class TapGoogleSearchConsole(Tap):
    """google-search-console tap class."""

    name = "tap-google-search-console"

    config_jsonschema = th.PropertiesList(
        th.Property(
            "oauth_credentials",
            th.ObjectType(
                th.Property(
                    "refresh_proxy_url",
                    th.StringType,
                    title="Refresh Proxy URL",
                    description="URL of a proxy that refreshes the access token",
                ),
                th.Property(
                    "refresh_proxy_url_auth",
                    th.StringType,
                    secret=True,
                    title="Refresh Proxy URL Auth",
                    description="`Authorization` header value for the refresh proxy request",
                ),
                th.Property(
                    "access_token",
                    th.StringType,
                    secret=True,
                    title="Access Token",
                    description="Google OAuth2 access token",
                ),
                th.Property(
                    "refresh_token",
                    th.StringType,
                    secret=True,
                    title="Refresh Token",
                    description="Google OAuth2 refresh token",
                ),
            ),
            title="OAuth Credentials",
            description="Google OAuth credentials - required when `client_secrets` is not set",
        ),
        th.Property(
            "site_url",
            th.StringType,
            required=True,
            title="Site URL",
            description="Search Console property to sync, such as `sc-domain:example.com`",
        ),
        th.Property(
            "client_secrets",
            th.StringType,
            secret=True,
            title="Client Secrets",
            description=(
                "Google service account key, as JSON or as a path to a JSON file - "
                "required when `oauth_credentials` is not set"
            ),
        ),
        th.Property(
            "start_date",
            th.DateTimeType,
            title="Start Date",
            description="Date to start the sync from",
            default="2017-01-01",
        ),
        th.Property(
            "include_freshest_data",
            th.BooleanType,
            title="Include Freshest Data",
            description=(
                "Whether to include the [fresh data](https://developers.google.com/search/blog/2019/09/search-performance-fresh-data) "  # noqa: E501
                "of the most recent days, which can still change"
            ),
            default=True,
        ),
        th.Property(
            "backfill_days",
            th.IntegerType,
            title="Backfill Days",
            description="Number of days before the bookmark to read again on each sync",
            default=3,
        ),
    ).to_dict()

    def _get_credentials(self) -> credentials.Credentials:
        oauth_credentials: dict | None = self.config.get("oauth_credentials")

        if oauth_credentials:
            return ProxyOAuthCredentials(
                token=oauth_credentials.get("access_token"),
                refresh_token=oauth_credentials.get("refresh_token"),
                refresh_proxy_url=oauth_credentials.get("refresh_proxy_url"),
                refresh_proxy_url_auth=oauth_credentials.get("refresh_proxy_url_auth"),
            )

        client_secrets_raw = self.config["client_secrets"]
        if os.path.isfile(client_secrets_raw):  # noqa: PTH113
            with open(client_secrets_raw) as f:  # noqa: PTH123
                client_secrets = json.load(f)
        else:
            client_secrets = json.loads(client_secrets_raw)

        return service_account.Credentials.from_service_account_info(
            client_secrets,
            scopes=SCOPES,
        )

    @override
    def discover_streams(self) -> list[streams.GoogleSearchConsoleStream]:
        """Return a list of discovered streams.

        Returns:
            A list of discovered streams.
        """
        service = build(
            API_SERVICE_NAME,
            API_VERSION,
            credentials=self._get_credentials(),
            cache_discovery=False,
        )

        return [
            streams.PerformanceReportPage(self, service=service),
            streams.PerformanceReportDate(self, service=service),
            streams.PerformanceReportCountry(self, service=service),
            streams.PerformanceReportQuery(self, service=service),
            streams.PerformanceReportDevice(self, service=service),
            streams.PerformanceReportKeys(self, service=service),
        ]


if __name__ == "__main__":
    TapGoogleSearchConsole.cli()
