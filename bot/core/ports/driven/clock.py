"""Port for the current time.

The session's rules take the time as an argument, and the use cases ask this
port for it, so tests can set the time instead of waiting.
"""

from abc import ABC, abstractmethod
from datetime import datetime


class Clock(ABC):
    @abstractmethod
    async def now(self) -> datetime:
        """The current time, as a timezone-aware datetime in UTC."""
