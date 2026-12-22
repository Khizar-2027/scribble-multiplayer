class RoomNotFoundError(Exception):
    """Raised when a requested room does not exist."""


class RoomFullError(Exception):
    """Raised when a room has reached its player capacity."""


class RoomClosedError(Exception):
    """Raised when a player tries to join a room that is not accepting players."""