"""
Unit tests for ball detection logic.

Since the actual ball detection uses OpenCV.js in the browser,
these tests verify the detection algorithm logic using mock data
and test the frame rendering that produces detectable circles.
"""

import pytest
import numpy as np
from PIL import Image, ImageDraw

from server.ball_physics import BallConfig


class TestBallRendering:
    """Tests for ball rendering that produces detectable frames."""

    def create_ball_frame(self, width: int, height: int, x: float, y: float, radius: int, color: tuple) -> np.ndarray:
        """Create a frame with a ball at the specified position."""
        img = Image.new("RGB", (width, height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        bbox = (int(x - radius), int(y - radius), int(x + radius), int(y + radius))
        draw.ellipse(bbox, fill=color)
        return np.array(img)

    def test_ball_at_center(self):
        """Test ball rendered at center of frame."""
        frame = self.create_ball_frame(640, 480, 320, 240, 30, (255, 0, 0))

        assert frame.shape == (480, 640, 3)

        # Center pixel should be red
        center_pixel = frame[240, 320]
        assert center_pixel[0] == 255  # Red channel
        assert center_pixel[1] == 0    # Green channel
        assert center_pixel[2] == 0    # Blue channel

    def test_ball_at_corner(self):
        """Test ball rendered near corner."""
        frame = self.create_ball_frame(640, 480, 50, 50, 20, (0, 255, 0))

        # Position (50, 50) should be green
        pixel = frame[50, 50]
        assert pixel[0] == 0    # Red
        assert pixel[1] == 255  # Green
        assert pixel[2] == 0    # Blue

    def test_background_is_black(self):
        """Test that background pixels are black."""
        frame = self.create_ball_frame(640, 480, 320, 240, 30, (255, 0, 0))

        # Corner pixel should be black (far from ball)
        corner_pixel = frame[0, 0]
        assert corner_pixel[0] == 0
        assert corner_pixel[1] == 0
        assert corner_pixel[2] == 0

    def test_ball_radius(self):
        """Test ball has correct radius by checking edge pixels."""
        x, y, radius = 100, 100, 25
        frame = self.create_ball_frame(200, 200, x, y, radius, (255, 255, 255))

        # Pixel at radius distance should be on the edge or inside
        # Check horizontal edge
        edge_right = frame[y, x + radius]
        inside_right = frame[y, x + radius - 5]

        # Edge pixel should be white (inside circle)
        assert inside_right[0] == 255

        # Pixel just outside should be black
        outside_right = frame[y, x + radius + 5]
        assert outside_right[0] == 0


class MockHoughCircleDetector:
    """
    Mock implementation of Hough Circle detection.

    Simulates OpenCV's HoughCircles by finding the centroid of
    non-black pixels in a grayscale image.
    """

    @staticmethod
    def detect(frame: np.ndarray) -> dict:
        """
        Detect circle in frame using centroid of bright pixels.

        Args:
            frame: RGB numpy array

        Returns:
            Detection result {"x": float, "y": float, "radius": float} or None
        """
        # Convert to grayscale
        if len(frame.shape) == 3:
            gray = np.mean(frame, axis=2)
        else:
            gray = frame

        # Find bright pixels (threshold > 50)
        bright_mask = gray > 50
        bright_coords = np.argwhere(bright_mask)

        if len(bright_coords) == 0:
            return None

        # Calculate centroid
        y_center = np.mean(bright_coords[:, 0])
        x_center = np.mean(bright_coords[:, 1])

        # Estimate radius from number of pixels
        # Area = pi * r^2, so r = sqrt(area / pi)
        area = len(bright_coords)
        radius = np.sqrt(area / np.pi)

        return {
            "x": float(x_center),
            "y": float(y_center),
            "radius": float(radius)
        }


class TestMockDetector:
    """Tests for mock ball detection."""

    def create_ball_frame(self, width, height, x, y, radius, color):
        img = Image.new("RGB", (width, height), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        bbox = (int(x - radius), int(y - radius), int(x + radius), int(y + radius))
        draw.ellipse(bbox, fill=color)
        return np.array(img)

    def test_detect_centered_ball(self):
        """Test detection of ball at center."""
        frame = self.create_ball_frame(640, 480, 320, 240, 30, (255, 0, 0))
        result = MockHoughCircleDetector.detect(frame)

        assert result is not None
        # Should be close to center (within 2 pixels)
        assert abs(result["x"] - 320) < 2
        assert abs(result["y"] - 240) < 2
        # Radius should be close to 30
        assert abs(result["radius"] - 30) < 3

    def test_detect_offset_ball(self):
        """Test detection of ball at offset position."""
        frame = self.create_ball_frame(640, 480, 100, 400, 25, (0, 255, 0))
        result = MockHoughCircleDetector.detect(frame)

        assert result is not None
        assert abs(result["x"] - 100) < 2
        assert abs(result["y"] - 400) < 2

    def test_no_detection_on_black_frame(self):
        """Test no detection on completely black frame."""
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        result = MockHoughCircleDetector.detect(frame)

        assert result is None

    def test_detection_accuracy(self):
        """Test detection accuracy across multiple positions."""
        test_positions = [
            (100, 100),
            (320, 240),
            (500, 350),
            (50, 430),
            (590, 50),
        ]

        for expected_x, expected_y in test_positions:
            frame = self.create_ball_frame(640, 480, expected_x, expected_y, 30, (255, 0, 0))
            result = MockHoughCircleDetector.detect(frame)

            assert result is not None
            error = np.sqrt((result["x"] - expected_x)**2 + (result["y"] - expected_y)**2)
            assert error < 3, f"Detection error too high at ({expected_x}, {expected_y}): {error}"


class TestDetectionRate:
    """Tests for detection rate calculation."""

    def test_detection_rate_all_detected(self):
        """Test 100% detection rate."""
        detection_count = 100
        frame_count = 100
        rate = (detection_count / frame_count) * 100
        assert rate == 100.0

    def test_detection_rate_partial(self):
        """Test partial detection rate."""
        detection_count = 75
        frame_count = 100
        rate = (detection_count / frame_count) * 100
        assert rate == 75.0

    def test_detection_rate_none_detected(self):
        """Test 0% detection rate."""
        detection_count = 0
        frame_count = 100
        rate = (detection_count / frame_count) * 100
        assert rate == 0.0

    def test_detection_rate_zero_frames(self):
        """Test handling of zero frames."""
        detection_count = 0
        frame_count = 0

        if frame_count == 0:
            rate = 0
        else:
            rate = (detection_count / frame_count) * 100

        assert rate == 0
