"""
Unit tests for the ground-truth manager.

Tests cover:
- GroundTruthPoint serialization
- Handler registration and removal
- Broadcasting to multiple handlers
"""

import pytest
from unittest.mock import Mock, MagicMock
from server.ground_truth import GroundTruthPoint, GroundTruthManager


class TestGroundTruthPoint:
    """Tests for GroundTruthPoint dataclass."""

    def test_to_json(self):
        """Test JSON serialization."""
        point = GroundTruthPoint(timestamp=1234567890.123, x=640.5, y=360.25)
        json_str = point.to_json()

        assert '"t": 1234567890.123' in json_str
        assert '"x": 640.5' in json_str
        assert '"y": 360.25' in json_str

    def test_to_json_rounds_coordinates(self):
        """Test that coordinates are rounded to 2 decimal places."""
        point = GroundTruthPoint(timestamp=0, x=123.456789, y=987.654321)
        json_str = point.to_json()

        assert '"x": 123.46' in json_str
        assert '"y": 987.65' in json_str

    def test_from_json(self):
        """Test JSON deserialization."""
        json_str = '{"t": 1234567890.123, "x": 640.5, "y": 360.25}'
        point = GroundTruthPoint.from_json(json_str)

        assert point.timestamp == 1234567890.123
        assert point.x == 640.5
        assert point.y == 360.25

    def test_roundtrip(self):
        """Test serialization/deserialization roundtrip."""
        original = GroundTruthPoint(timestamp=999.999, x=100.0, y=200.0)
        json_str = original.to_json()
        restored = GroundTruthPoint.from_json(json_str)

        assert restored.timestamp == original.timestamp
        assert restored.x == original.x
        assert restored.y == original.y


class TestGroundTruthManager:
    """Tests for GroundTruthManager."""

    def test_add_handler(self):
        """Test adding handlers."""
        manager = GroundTruthManager()
        handler = Mock()

        manager.add_handler(handler)

        assert manager.handler_count == 1

    def test_remove_handler(self):
        """Test removing handlers."""
        manager = GroundTruthManager()
        handler = Mock()

        manager.add_handler(handler)
        manager.remove_handler(handler)

        assert manager.handler_count == 0

    def test_remove_nonexistent_handler(self):
        """Test removing handler that doesn't exist (no error)."""
        manager = GroundTruthManager()
        handler = Mock()

        # Should not raise
        manager.remove_handler(handler)

        assert manager.handler_count == 0

    def test_broadcast_to_single_handler(self):
        """Test broadcasting to a single handler."""
        manager = GroundTruthManager()
        handler = Mock()
        handler.send_datagram = Mock()

        manager.add_handler(handler)
        manager.broadcast(1234.567, 100.0, 200.0)

        handler.send_datagram.assert_called_once()
        call_data = handler.send_datagram.call_args[0][0]
        assert b'"t": 1234.567' in call_data
        assert b'"x": 100.0' in call_data
        assert b'"y": 200.0' in call_data

    def test_broadcast_to_multiple_handlers(self):
        """Test broadcasting to multiple handlers."""
        manager = GroundTruthManager()
        handlers = [Mock() for _ in range(3)]
        for h in handlers:
            h.send_datagram = Mock()
            manager.add_handler(h)

        manager.broadcast(0, 50.0, 75.0)

        for h in handlers:
            h.send_datagram.assert_called_once()

    def test_broadcast_with_no_handlers(self):
        """Test broadcasting with no handlers (no error)."""
        manager = GroundTruthManager()

        # Should not raise
        manager.broadcast(0, 100.0, 200.0)

    def test_get_latest(self):
        """Test retrieving the latest point."""
        manager = GroundTruthManager()

        manager.broadcast(100.0, 10.0, 20.0)
        manager.broadcast(200.0, 30.0, 40.0)

        latest = manager.get_latest()

        assert latest.timestamp == 200.0
        assert latest.x == 30.0
        assert latest.y == 40.0

    def test_get_latest_when_none(self):
        """Test retrieving latest when no broadcasts have occurred."""
        manager = GroundTruthManager()

        assert manager.get_latest() is None

    def test_failed_handler_is_removed(self):
        """Test that handlers throwing exceptions are removed."""
        manager = GroundTruthManager()

        good_handler = Mock()
        good_handler.send_datagram = Mock()

        bad_handler = Mock()
        bad_handler.send_datagram = Mock(side_effect=Exception("Connection closed"))

        manager.add_handler(good_handler)
        manager.add_handler(bad_handler)

        assert manager.handler_count == 2

        # First broadcast - bad handler fails and is removed
        manager.broadcast(0, 0, 0)

        assert manager.handler_count == 1
        good_handler.send_datagram.assert_called_once()

        # Second broadcast - only good handler receives
        manager.broadcast(1, 1, 1)

        assert good_handler.send_datagram.call_count == 2


class TestGroundTruthIntegration:
    """Integration tests for ground-truth system."""

    def test_coordinate_precision(self):
        """Test that coordinates maintain precision through the system."""
        manager = GroundTruthManager()
        handler = Mock()
        handler.send_datagram = Mock()
        manager.add_handler(handler)

        # Broadcast with high-precision coordinates
        manager.broadcast(1000000.123456, 1234.5678, 9876.5432)

        call_data = handler.send_datagram.call_args[0][0].decode('utf-8')

        # Verify coordinates are rounded to 2 decimal places
        assert '"x": 1234.57' in call_data
        assert '"y": 9876.54' in call_data

    def test_timestamp_precision(self):
        """Test that timestamps maintain precision."""
        point = GroundTruthPoint(timestamp=1705555555.123456, x=0, y=0)
        json_str = point.to_json()

        # Timestamp should not be rounded
        assert '1705555555.123456' in json_str
