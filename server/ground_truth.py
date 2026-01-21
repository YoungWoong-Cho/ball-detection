"""
Ground Truth Manager

Manages the collection and distribution of ground-truth ball coordinates.
Coordinates are sent to connected WebTransport clients via datagrams.
"""

import json
import logging
from dataclasses import dataclass
from typing import Optional, Set, TYPE_CHECKING

if TYPE_CHECKING:
    from .webtransport_server import GroundTruthHandler

logger = logging.getLogger(__name__)


@dataclass
class GroundTruthPoint:
    """A single ground-truth coordinate point."""

    timestamp: float
    x: float
    y: float

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps({"t": self.timestamp, "x": round(self.x, 2), "y": round(self.y, 2)})

    @classmethod
    def from_json(cls, data: str) -> "GroundTruthPoint":
        """Deserialize from JSON string."""
        d = json.loads(data)
        return cls(timestamp=d["t"], x=d["x"], y=d["y"])


class GroundTruthManager:
    """
    Manages ground-truth coordinate distribution to connected clients.

    This class maintains a set of connected WebTransport handlers and
    broadcasts ground-truth coordinates to all of them.
    """

    def __init__(self):
        self._handlers: Set["GroundTruthHandler"] = set()
        self._latest: Optional[GroundTruthPoint] = None

    def add_handler(self, handler: "GroundTruthHandler") -> None:
        """Add a handler to receive ground-truth updates."""
        self._handlers.add(handler)
        logger.info(f"Ground-truth handler added, total: {len(self._handlers)}")

    def remove_handler(self, handler: "GroundTruthHandler") -> None:
        """Remove a handler from updates."""
        self._handlers.discard(handler)
        logger.info(f"Ground-truth handler removed, total: {len(self._handlers)}")

    def broadcast(self, timestamp: float, x: float, y: float) -> None:
        """
        Broadcast ground-truth coordinates to all connected handlers.

        Args:
            timestamp: Frame timestamp
            x: Ball center x coordinate
            y: Ball center y coordinate
        """
        point = GroundTruthPoint(timestamp=timestamp, x=x, y=y)
        self._latest = point

        if not self._handlers:
            return

        data = point.to_json().encode("utf-8")

        for handler in list(self._handlers):
            try:
                handler.send_datagram(data)
            except Exception as e:
                logger.error(f"Error broadcasting to handler: {e}")
                self._handlers.discard(handler)

    def get_latest(self) -> Optional[GroundTruthPoint]:
        """Get the most recent ground-truth point, or None if no broadcasts have occurred."""
        return self._latest

    @property
    def handler_count(self) -> int:
        """Number of connected handlers."""
        return len(self._handlers)


# Global instance for the application
ground_truth_manager = GroundTruthManager()
