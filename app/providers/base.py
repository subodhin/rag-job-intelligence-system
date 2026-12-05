from abc import ABC, abstractmethod
from typing import Any


class JobProvider(ABC):

    """Interface implemented by external job listing providers."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Unique provider identifier."""
        raise NotImplementedError

    @abstractmethod
    def fetch_jobs(
        self,
        search: str | None = None
    ) -> list[dict[str, Any]]:
        """Fetch raw jobs from the provider."""
        raise NotImplementedError
