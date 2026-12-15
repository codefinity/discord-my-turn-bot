"""Port for looking up the members of a server."""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ServerMember:
    member_id: int
    is_bot: bool


class MemberDirectory(ABC):
    @abstractmethod
    async def get_member(self, *, guild_id: int, member_id: int) -> ServerMember | None:
        """Return the member of the server, or None if they are not (or no longer) in it."""
