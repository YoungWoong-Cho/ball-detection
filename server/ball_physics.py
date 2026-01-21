"""
Ball Physics Engine

Simulates a ball bouncing in 2D space with configurable physics parameters.
The ball bounces off walls with optional gravity and energy loss.
"""

import time
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass
class BallConfig:
    """Configuration for ball physics simulation."""

    # Canvas dimensions
    width: int = 1280
    height: int = 720

    # Ball properties
    radius: int = 30
    color: Tuple[int, int, int] = (255, 0, 0)  # RGB red

    # Initial position (center of canvas if None)
    initial_x: Optional[float] = None
    initial_y: Optional[float] = None

    # Initial velocity (pixels per second)
    initial_vx: float = 300.0
    initial_vy: float = 200.0

    # Physics parameters
    gravity: float = 0.0  # pixels per second squared (0 = no gravity)
    elasticity: float = 1.0  # 1.0 = perfect bounce, <1.0 = energy loss

    def __post_init__(self):
        if self.initial_x is None:
            self.initial_x = self.width / 2
        if self.initial_y is None:
            self.initial_y = self.height / 2


class BallPhysics:
    """
    Simulates ball physics with configurable parameters.

    The ball position is calculated based on elapsed time since start,
    ensuring frame-rate independent physics simulation.
    """

    def __init__(self, config: BallConfig = None):
        self.config = config or BallConfig()
        self.reset()

    def reset(self) -> None:
        """Reset ball to initial state."""
        self._start_time = time.time()
        self._x = float(self.config.initial_x)
        self._y = float(self.config.initial_y)
        self._vx = self.config.initial_vx
        self._vy = self.config.initial_vy
        self._last_update = self._start_time

    def update(self, current_time: float = None) -> Tuple[float, float]:
        """
        Update ball position based on elapsed time.

        Args:
            current_time: Current timestamp (uses time.time() if None)

        Returns:
            Tuple of (x, y) ball center coordinates
        """
        if current_time is None:
            current_time = time.time()

        dt = current_time - self._last_update
        self._last_update = current_time

        if dt <= 0:
            return self._x, self._y

        # Apply gravity to vertical velocity
        self._vy += self.config.gravity * dt

        # Update position
        self._x += self._vx * dt
        self._y += self._vy * dt

        # Handle wall collisions
        self._handle_collisions()

        return self._x, self._y

    def _handle_collisions(self) -> None:
        """Handle ball collisions with walls."""
        r = self.config.radius
        e = self.config.elasticity

        # Left wall
        if self._x - r < 0:
            self._x = r
            self._vx = abs(self._vx) * e

        # Right wall
        if self._x + r > self.config.width:
            self._x = self.config.width - r
            self._vx = -abs(self._vx) * e

        # Top wall
        if self._y - r < 0:
            self._y = r
            self._vy = abs(self._vy) * e

        # Bottom wall
        if self._y + r > self.config.height:
            self._y = self.config.height - r
            self._vy = -abs(self._vy) * e

    def get_position(self) -> Tuple[float, float]:
        """Get current ball position without updating."""
        return self._x, self._y

    def get_velocity(self) -> Tuple[float, float]:
        """Get current ball velocity."""
        return self._vx, self._vy

    def get_state(self, timestamp: float = None) -> dict:
        """
        Get complete ball state as dictionary.

        Args:
            timestamp: Timestamp to include (uses time.time() if None)

        Returns:
            Dictionary with timestamp, position, and velocity
        """
        if timestamp is None:
            timestamp = time.time()

        return {
            "t": timestamp,
            "x": round(self._x, 2),
            "y": round(self._y, 2),
            "vx": round(self._vx, 2),
            "vy": round(self._vy, 2),
        }

    def configure(self, **kwargs) -> None:
        """
        Update ball configuration dynamically.

        Supported parameters: width, height, radius, speed, gravity, elasticity
        """
        if "width" in kwargs:
            self.config.width = int(kwargs["width"])
        if "height" in kwargs:
            self.config.height = int(kwargs["height"])
        if "radius" in kwargs:
            self.config.radius = int(kwargs["radius"])
        if "speed" in kwargs:
            # Set both velocity components based on speed
            speed = float(kwargs["speed"])
            # Use fixed 0.8/0.6 ratio for consistent angle
            self._vx = speed * 0.8
            self._vy = speed * 0.6
            # Also update initial values so reset() uses new speed
            self.config.initial_vx = self._vx
            self.config.initial_vy = self._vy
        if "gravity" in kwargs:
            self.config.gravity = float(kwargs["gravity"])
        if "elasticity" in kwargs:
            self.config.elasticity = float(kwargs["elasticity"])

    def get_config(self) -> dict:
        """Get current configuration as dictionary."""
        current_speed = (self._vx**2 + self._vy**2) ** 0.5
        return {
            "width": self.config.width,
            "height": self.config.height,
            "radius": self.config.radius,
            "speed": round(current_speed, 1),
            "gravity": self.config.gravity,
            "elasticity": self.config.elasticity,
        }
