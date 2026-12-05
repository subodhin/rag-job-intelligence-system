"""Provider registration and resilient multi-provider retrieval."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.providers.base import JobProvider
from app.providers.normalizer import deduplicate_jobs, normalize_job

logger = logging.getLogger(__name__)


class ProviderUnavailableError(RuntimeError):
    """Raised when every registered provider fails."""

    def __init__(self, message: str, failed_providers: dict[str, str] | None = None):
        super().__init__(message)
        self.failed_providers = failed_providers or {}


@dataclass
class ProviderFetchResult:
    """Jobs and execution status returned by registered providers."""

    jobs: list[dict] = field(default_factory=list)
    successful_providers: list[str] = field(default_factory=list)
    failed_providers: dict[str, str] = field(default_factory=dict)


class ProviderRegistry:
    def __init__(self, providers: Iterable[JobProvider] = ()):
        self._providers: dict[str, JobProvider] = {}

        for provider in providers:
            self.register(provider)

    def register(self, provider: JobProvider) -> None:
        name = provider.source_name.strip().lower()

        if not name:
            raise ValueError("Provider source_name must not be empty")

        self._providers[name] = provider

    def get(self, source_name: str) -> JobProvider:
        try:
            return self._providers[source_name.strip().lower()]
        except KeyError as exc:
            raise KeyError(
                f"No job provider registered as {source_name!r}"
            ) from exc

    def all(self) -> tuple[JobProvider, ...]:
        return tuple(self._providers.values())

    def fetch_jobs_with_status(
        self,
        search: str | None = None,
        *,
        deduplicate: bool = True,
    ) -> ProviderFetchResult:
        """Fetch jobs while retaining individual provider execution status."""

        result = ProviderFetchResult()

        for provider in self.all():
            provider_name = provider.source_name

            try:
                raw_jobs = provider.fetch_jobs(search=search)

                # Normalize each record independently.
                # A malformed record must not discard valid records.
                normalized_jobs = []

                for index, raw_job in enumerate(raw_jobs):
                    try:
                        normalized_jobs.append(
                            normalize_job(raw_job, provider_name)
                        )
                    except (TypeError, ValueError) as exc:
                        logger.warning(
                            "Skipping malformed job from provider %s "
                            "at index %s: %s",
                            provider_name,
                            index,
                            exc,
                        )

                result.jobs.extend(normalized_jobs)
                result.successful_providers.append(provider_name)

            except Exception as exc:
                logger.exception(
                    "Job provider %s failed; continuing with other sources",
                    provider_name,
                )
                result.failed_providers[provider_name] = str(exc)

        if not result.successful_providers and result.failed_providers:
            error = ProviderUnavailableError(
                "All registered job providers failed: "
                + ", ".join(result.failed_providers),
                failed_providers=result.failed_providers,
            )
            raise error

        if deduplicate:
            result.jobs = deduplicate_jobs(result.jobs)

        return result

    def fetch_jobs(
        self,
        search: str | None = None,
        *,
        deduplicate: bool = True,
    ) -> list[dict]:
        """Return jobs as a list, preserving the existing interface."""

        return self.fetch_jobs_with_status(
            search=search,
            deduplicate=deduplicate,
        ).jobs
