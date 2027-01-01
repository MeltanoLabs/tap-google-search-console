# Copyright (c) 2026-2027 Meltano.

"""Custom client handling, including google-search-consoleStream base class."""

# ruff: noqa: ANN002, ANN003

from __future__ import annotations

import datetime as dt
import sys
from enum import Enum, auto
from typing import TYPE_CHECKING

from singer_sdk import SchemaDirectory, StreamSchema
from singer_sdk.streams import Stream

from tap_google_search_console import schemas

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Generator

    from singer_sdk.helpers.types import Context

API_SERVICE_NAME = "searchconsole"
API_VERSION = "v1"
NOW = dt.datetime.now(tz=dt.timezone.utc).date()

BLOCK_SIZE = 25000
NUM_RETRIES = 5


class DataState(Enum):
    """Used to indicate whether all data should be extracted or just finalised data."""

    all = auto()
    final = auto()


class AggType(Enum):
    """Used to indicate how data should be aggregated in the API call."""

    byProperty = auto()  # noqa: N815
    byPage = auto()  # noqa: N815
    auto = auto()


class GoogleSearchConsoleStream(Stream):
    """Stream class for google-search-console streams."""

    name: str
    dimensions: tuple[str, ...]
    replication_key = "date"
    is_timestamp_replication_key = True
    agg_type: AggType = AggType.auto
    schema = StreamSchema(SchemaDirectory(schemas))

    def __init__(self, *args, **kwargs) -> None:  # noqa: D107
        self.service = kwargs.pop("service")
        super().__init__(*args, **kwargs)
        self._primary_keys = [*self.dimensions, "site_url"]

    @staticmethod
    def get_site_url(full_url: str) -> str:
        """Return the site URL without its property type prefix."""
        return full_url.partition(":")[-1]

    @property
    def datastate(self) -> str:
        """Return whether the API includes the freshest data or only the final data."""
        choice = DataState.all if self.config["include_freshest_data"] else DataState.final
        return choice.name

    def _get_request_body(self, day: str) -> dict:
        return {
            "startDate": day,
            "endDate": day,
            "dimensions": self.dimensions,
            "rowLimit": BLOCK_SIZE,
            "startRow": 0,
            "aggregationType": self.agg_type.name,
            "dataState": self.datastate,
        }

    def _get_query_dates(self, start: dt.datetime) -> list[str]:
        # add in a couple days to cover overlap
        starting_date = start.date() - dt.timedelta(days=self.config["backfill_days"])
        delta = NOW - starting_date
        return [(starting_date + dt.timedelta(days=d)).isoformat() for d in range(delta.days)]

    @override
    def get_records(
        self,
        context: Context | None,
    ) -> Generator[dict, None, None]:
        """Yields records from the API call."""
        site_url = self.get_site_url(self.config["site_url"])
        start = self.get_starting_timestamp(context)
        for day in self._get_query_dates(start):  # type: ignore[arg-type]  # ty: ignore[invalid-argument-type]
            body = self._get_request_body(day)
            self.logger.debug("Syncing data for %s", day)
            step = 0
            while True:
                body["startRow"] = BLOCK_SIZE * step
                query = self.service.searchanalytics().query(
                    siteUrl=self.config["site_url"],
                    body=body,
                )
                resp = query.execute(num_retries=NUM_RETRIES)

                if rows := resp.get("rows"):
                    for row in rows:
                        row["site_url"] = site_url
                        yield row
                    step += 1
                else:
                    break

    @override
    def post_process(self, row: dict, context: Context | None = None) -> dict:
        keys = row.pop("keys")
        return row | dict(zip(self.dimensions, keys, strict=False))
