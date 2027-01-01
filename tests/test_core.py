# Copyright (c) 2026-2027 Meltano.

"""Tests standard tap features using the built-in SDK tests library."""

import datetime as dt
import os

import pytest
from singer_sdk.testing import get_tap_test_class

from tap_google_search_console.tap import TapGoogleSearchConsole

# the test class syncs the live API when it is built
if "TAP_GOOGLE_SEARCH_CONSOLE_CLIENT_SECRETS" not in os.environ:
    pytest.skip(
        "the standard tap tests need Google Search Console credentials",
        allow_module_level=True,
    )

SAMPLE_CONFIG = {
    "start_date": dt.datetime.now(dt.timezone.utc).isoformat(),
    "site_url": os.environ["TAP_GOOGLE_SEARCH_CONSOLE_SITE_URL"],
    "client_secrets": os.environ["TAP_GOOGLE_SEARCH_CONSOLE_CLIENT_SECRETS"],
}


# Run standard built-in tap tests from the SDK:
TestTapGoogleSearchConsole = get_tap_test_class(
    tap_class=TapGoogleSearchConsole,
    config=SAMPLE_CONFIG,
)
