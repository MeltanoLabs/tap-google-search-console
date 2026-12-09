# Copyright (c) 2026 Meltano.

"""Stream type classes for tap-google-search-console."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from tap_google_search_console.client import AggType, GoogleSearchConsoleStream

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Generator

    from singer_sdk.helpers.types import Context


class PerformanceReportQuery(GoogleSearchConsoleStream):
    """Class for Performance Report Query."""

    name = "performance_report_query"
    dimensions = (
        "date",
        "query",
    )
    agg_type = AggType.byProperty


class PerformanceReportPage(GoogleSearchConsoleStream):
    """Class for Performance Report Query by Page."""

    name = "performance_report_page"
    dimensions = (
        "date",
        "page",
    )
    agg_type = AggType.byPage


class PerformanceReportDate(GoogleSearchConsoleStream):
    """Class for Performance Report By Date."""

    name = "performance_report_date"
    dimensions = ("date",)
    agg_type = AggType.byProperty


class PerformanceReportCountry(GoogleSearchConsoleStream):
    """Class for Performance Report by Country."""

    name = "performance_report_country"
    dimensions = (
        "date",
        "country",
    )
    agg_type = AggType.byProperty


class PerformanceReportDevice(GoogleSearchConsoleStream):
    """Class for Performance Report by Device."""

    name = "performance_report_device"
    dimensions = (
        "date",
        "device",
    )
    agg_type = AggType.byProperty


# New stream class that pulls all dimensions from keys
class PerformanceReportKeys(GoogleSearchConsoleStream):
    """Stream for raw Google Search Console performance data (preserves 'keys')."""

    name = "performance_report_keys"
    dimensions = (
        "date",  # Include 'date' for replication key support
    )
    # Use auto aggregation type (byProperty is invalid for multi-dimension)
    agg_type = AggType.auto

    @override
    def get_records(
        self,
        context: Context | None,
    ) -> Generator[dict, None, None]:
        """Yield raw API data keeping 'keys' in each row."""
        yield from self.get_raw_records(context)
