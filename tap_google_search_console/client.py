# Copyright (c) 2026 Meltano.

"""Custom client handling, including google-search-consoleStream base class."""

# ruff: noqa: ANN002, ANN003, G004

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
    agg_type: AggType = AggType.auto
    schema = StreamSchema(SchemaDirectory(schemas))

    def __init__(self, *args, **kwargs) -> None:  # noqa: D107
        self.service = kwargs.pop("service")
        super().__init__(*args, **kwargs)
        self._primary_keys = [*self.dimensions, "site_url"]

    @property
    def start_date(self) -> str:
        """Return start date for data."""
        return self.config["start_date"]

    @property
    def end_date(self) -> str:
        """Return end date for data."""
        return self.config.get("end_date", NOW).isoformat()

    @staticmethod
    def get_site_url(full_url: str) -> str:
        """Return"""
        return full_url.partition(":")[-1]

    @property
    def datastate(self) -> str:
        """Return enum corresponding to whether API should include."""
        """freshest data or not."""
        choice = DataState.all if self.config.get("include_freshest_data") else DataState.final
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

    def _get_query_dates(self, input_ts: str | None) -> list[str]:
        if not input_ts:
            input_ts = "2024-01-01"

        backfill = self.config["backfill_days"]

        # add in a couple days to cover overlap
        starting_ts = dt.datetime.fromisoformat(input_ts) - dt.timedelta(
            days=backfill,
        )
        delta = dt.datetime.fromisoformat(self.end_date) - starting_ts  # ty: ignore[unsupported-operator]
        return [(starting_ts + dt.timedelta(days=d)).date().isoformat() for d in range(delta.days)]

    @override
    def get_records(
        self,
        context: Context | None,
    ) -> Generator[dict, None, None]:
        """Yields records from the API call."""
        ts = self.get_starting_replication_key_value(context)
        for day in self._get_query_dates(ts):
            body = self._get_request_body(day)
            self.logger.debug(f"Syncing data for {day}")
            step = 0
            while True:
                body["startRow"] = BLOCK_SIZE * step
                query = self.service.searchanalytics().query(
                    siteUrl=self.config["site_url"],
                    body=body,
                )
                resp = query.execute(num_retries=NUM_RETRIES)

                site_url = self.get_site_url(self.config["site_url"])

                if rows := resp.get("rows"):
                    for row in rows:
                        dim_values = row.pop("keys")
                        for k, v in zip(self.dimensions, dim_values, strict=False):
                            row[k] = v
                        row["site_url"] = site_url
                        yield row
                    step += 1
                else:
                    break

    def get_raw_records(
        self,
        context: Context | None,
    ) -> Generator[dict, None, None]:
        """Yields raw records from the API call, keeping the 'keys' field."""
        ts = self.get_starting_replication_key_value(context)
        for day in self._get_query_dates(ts):
            body = self._get_request_body(day)
            self.logger.debug(f"Syncing raw data for {day}")
            step = 0
            while True:
                body["startRow"] = BLOCK_SIZE * step
                query = self.service.searchanalytics().query(
                    siteUrl=self.config["site_url"],
                    body=body,
                )
                resp = query.execute(num_retries=NUM_RETRIES)

                site_url = self.get_site_url(self.config["site_url"])

                if rows := resp.get("rows"):
                    for row in rows:
                        row["site_url"] = site_url
                        if self.dimensions and "date" in self.dimensions:
                            date_index = self.dimensions.index("date")
                            try:
                                row["date"] = row["keys"][date_index]
                            except (IndexError, KeyError):
                                row["date"] = day  # fallback to API day

                        yield row
                    step += 1
                else:
                    break
