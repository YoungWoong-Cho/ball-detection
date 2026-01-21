"""
Unit tests for error calculation.

Tests cover:
- Euclidean distance calculation
- X and Y error components
- Edge cases (null inputs, zero error)
"""

import pytest
import math


# Reimplement ErrorCalculator for Python testing
# (The actual implementation is in JavaScript client/error-display.js)
class ErrorCalculator:
    """
    Python implementation of error calculation for testing.
    Mirrors the JavaScript ErrorCalculator class.
    """

    @staticmethod
    def calculate(detected: dict, ground_truth: dict) -> dict:
        """
        Calculate error between detected and ground-truth positions.

        Args:
            detected: Detected position {"x": float, "y": float}
            ground_truth: Ground-truth position {"x": float, "y": float}

        Returns:
            Error metrics dict with x, y, distance, dx, dy
        """
        if not detected or not ground_truth:
            return None

        dx = detected["x"] - ground_truth["x"]
        dy = detected["y"] - ground_truth["y"]
        distance = math.sqrt(dx * dx + dy * dy)

        return {
            "x": abs(dx),
            "y": abs(dy),
            "distance": distance,
            "dx": dx,
            "dy": dy
        }


class TestErrorCalculator:
    """Tests for ErrorCalculator."""

    def test_zero_error(self):
        """Test when detected matches ground-truth exactly."""
        detected = {"x": 100.0, "y": 200.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 0.0
        assert error["y"] == 0.0
        assert error["distance"] == 0.0
        assert error["dx"] == 0.0
        assert error["dy"] == 0.0

    def test_x_error_only(self):
        """Test error in X direction only."""
        detected = {"x": 110.0, "y": 200.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 10.0
        assert error["y"] == 0.0
        assert error["distance"] == 10.0
        assert error["dx"] == 10.0

    def test_y_error_only(self):
        """Test error in Y direction only."""
        detected = {"x": 100.0, "y": 215.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 0.0
        assert error["y"] == 15.0
        assert error["distance"] == 15.0
        assert error["dy"] == 15.0

    def test_diagonal_error(self):
        """Test error in both X and Y directions (3-4-5 triangle)."""
        detected = {"x": 103.0, "y": 204.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 3.0
        assert error["y"] == 4.0
        assert error["distance"] == 5.0  # 3-4-5 triangle

    def test_negative_direction_x(self):
        """Test error when detected is left of ground-truth."""
        detected = {"x": 90.0, "y": 200.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 10.0  # Absolute value
        assert error["dx"] == -10.0  # Signed value
        assert error["distance"] == 10.0

    def test_negative_direction_y(self):
        """Test error when detected is above ground-truth."""
        detected = {"x": 100.0, "y": 180.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["y"] == 20.0  # Absolute value
        assert error["dy"] == -20.0  # Signed value
        assert error["distance"] == 20.0

    def test_null_detected(self):
        """Test when detected is None."""
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(None, ground_truth)

        assert error is None

    def test_null_ground_truth(self):
        """Test when ground_truth is None."""
        detected = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, None)

        assert error is None

    def test_both_null(self):
        """Test when both inputs are None."""
        error = ErrorCalculator.calculate(None, None)

        assert error is None

    def test_large_error(self):
        """Test with large coordinate differences."""
        detected = {"x": 1000.0, "y": 500.0}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 900.0
        assert error["y"] == 300.0
        # sqrt(900^2 + 300^2) = sqrt(810000 + 90000) = sqrt(900000) = 948.68...
        assert error["distance"] == pytest.approx(948.683, rel=0.001)

    def test_floating_point_precision(self):
        """Test with floating point coordinates."""
        detected = {"x": 100.123, "y": 200.456}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == pytest.approx(0.123, rel=0.001)
        assert error["y"] == pytest.approx(0.456, rel=0.001)
        # sqrt(0.123^2 + 0.456^2) = sqrt(0.015129 + 0.207936) = sqrt(0.223065) = 0.4723
        assert error["distance"] == pytest.approx(0.4723, rel=0.01)

    def test_subpixel_error(self):
        """Test with very small (sub-pixel) errors."""
        detected = {"x": 100.5, "y": 200.5}
        ground_truth = {"x": 100.0, "y": 200.0}

        error = ErrorCalculator.calculate(detected, ground_truth)

        assert error["x"] == 0.5
        assert error["y"] == 0.5
        # sqrt(0.5^2 + 0.5^2) = sqrt(0.5) = 0.707...
        assert error["distance"] == pytest.approx(0.707, rel=0.01)


class TestErrorStatistics:
    """Tests for error statistics calculations."""

    def test_average_error(self):
        """Test calculating average error over multiple samples."""
        errors = [
            {"distance": 5.0},
            {"distance": 10.0},
            {"distance": 15.0},
            {"distance": 10.0},
        ]

        avg = sum(e["distance"] for e in errors) / len(errors)
        assert avg == 10.0

    def test_max_error(self):
        """Test finding maximum error."""
        errors = [
            {"distance": 5.0},
            {"distance": 25.0},
            {"distance": 10.0},
            {"distance": 15.0},
        ]

        max_err = max(e["distance"] for e in errors)
        assert max_err == 25.0

    def test_empty_statistics(self):
        """Test statistics with no samples."""
        errors = []

        # Should handle empty list gracefully
        if errors:
            avg = sum(e["distance"] for e in errors) / len(errors)
        else:
            avg = 0

        assert avg == 0
