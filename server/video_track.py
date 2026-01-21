"""
Ball Video Track

Generates a synthetic video stream of a bouncing ball using aiortc.
Each frame is rendered using PIL/numpy and encoded as a VideoStreamTrack.
"""

import asyncio
import logging
import time
from fractions import Fraction
from typing import Callable, Optional

import numpy as np
from av import VideoFrame
from aiortc import MediaStreamTrack
from PIL import Image, ImageDraw

from .ball_physics import BallPhysics, BallConfig

logger = logging.getLogger(__name__)


class BallVideoTrack(MediaStreamTrack):
    """
    MediaStreamTrack that generates video frames of a bouncing ball.

    The track runs at the configured frame rate and calls an optional
    callback with ground-truth coordinates for each frame.
    """

    kind = "video"

    def __init__(
        self,
        config: BallConfig = None,
        on_frame: Optional[Callable[[float, float, float], None]] = None,
    ):
        """
        Initialize the ball video track.

        Args:
            config: Ball physics configuration
            on_frame: Callback called with (timestamp, x, y) for each frame
        """
        super().__init__()
        self.config = config or BallConfig()
        self.physics = BallPhysics(self.config)
        self.on_frame = on_frame

        self._frame_rate = 30
        self._frame_duration = 1 / self._frame_rate
        self._start_time = None
        self._frame_count = 0

    async def recv(self) -> VideoFrame:
        """
        Generate and return the next video frame.

        This method is called by aiortc to get frames for the video stream.
        """
        if self._start_time is None:
            self._start_time = time.time()
            logger.info("Video track started generating frames")

        # Calculate target time for this frame
        target_time = self._start_time + self._frame_count * self._frame_duration
        current_time = time.time()

        # Wait if we're ahead of schedule
        if current_time < target_time:
            await asyncio.sleep(target_time - current_time)

        # Update physics and get ball position
        frame_time = time.time()
        x, y = self.physics.update(frame_time)

        # Notify ground-truth callback
        if self.on_frame:
            self.on_frame(frame_time, x, y)

        # Render frame
        frame = self._render_frame(x, y)

        # Convert to VideoFrame with proper timestamp
        pts = self._frame_count
        self._frame_count += 1

        # Log every 30 frames (once per second)
        if self._frame_count % 30 == 0:
            logger.debug(f"Generated frame {self._frame_count}, ball at ({x:.0f}, {y:.0f})")

        video_frame = VideoFrame.from_ndarray(frame, format="rgb24")
        video_frame.pts = pts
        video_frame.time_base = Fraction(1, self._frame_rate)

        return video_frame

    def _render_frame(self, x: float, y: float) -> np.ndarray:
        """
        Render a frame with the ball at the given position.

        Args:
            x: Ball center x coordinate
            y: Ball center y coordinate

        Returns:
            numpy array of shape (height, width, 3) with RGB values
        """
        # Create black background
        img = Image.new("RGB", (self.config.width, self.config.height), (0, 0, 0))
        draw = ImageDraw.Draw(img)

        # Draw ball as filled circle
        r = self.config.radius
        bbox = (int(x - r), int(y - r), int(x + r), int(y + r))
        draw.ellipse(bbox, fill=self.config.color)

        return np.array(img)

    def stop(self) -> None:
        """Stop the track and cleanup resources."""
        super().stop()
        self._start_time = None
        self._frame_count = 0
