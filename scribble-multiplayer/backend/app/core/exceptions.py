class RoomNotFoundError(Exception):
    """Raised when a requested room does not exist."""


class RoomFullError(Exception):
    """Raised when a room has reached its player capacity."""


class RoomClosedError(Exception):
    """Raised when a player tries to join a room that is not accepting players."""

class MembershipNotFoundError(Exception):
    """Raised when a membership does not belong to the requested room."""


class MembershipAlreadyLeftError(Exception):
    """Raised when a player has already left the room."""

class HostTransferForbiddenError(Exception):
    """Raised when a non-host tries to transfer host ownership."""


class InvalidHostTransferTargetError(Exception):
    """Raised when the target cannot become the new host."""