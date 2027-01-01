# Copyright (c) 2026-2027 Meltano.

"""GoogleSearchConsole entry point."""

from __future__ import annotations

from tap_google_search_console.tap import TapGoogleSearchConsole

TapGoogleSearchConsole.cli()
