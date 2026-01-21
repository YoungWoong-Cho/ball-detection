"""
Unit tests for the ball physics engine.

Tests cover:
- Initial position and velocity
- Wall collision detection
- Bounce behavior with elasticity
- Gravity effects
- Position updates over time
"""

import pytest
import time
from server.ball_physics import BallPhysics, BallConfig


class TestBallConfig:
    """Tests for BallConfig dataclass."""

    def test_default_config(self):
        """Test default configuration values."""
        config = BallConfig()
        assert config.width == 1280
        assert config.height == 720
        assert config.radius == 30
        assert config.elasticity == 1.0
        assert config.gravity == 0.0

    def test_initial_position_defaults_to_center(self):
        """Test that initial position defaults to canvas center."""
        config = BallConfig(width=800, height=600)
        assert config.initial_x == 400.0
        assert config.initial_y == 300.0

    def test_custom_initial_position(self):
        """Test custom initial position."""
        config = BallConfig(initial_x=100, initial_y=200)
        assert config.initial_x == 100
        assert config.initial_y == 200


class TestBallPhysics:
    """Tests for BallPhysics simulation."""

    def test_initial_position(self):
        """Test ball starts at configured position."""
        config = BallConfig(initial_x=100, initial_y=200)
        physics = BallPhysics(config)
        x, y = physics.get_position()
        assert x == 100.0
        assert y == 200.0

    def test_initial_velocity(self):
        """Test ball has configured initial velocity."""
        config = BallConfig(initial_vx=100, initial_vy=50)
        physics = BallPhysics(config)
        vx, vy = physics.get_velocity()
        assert vx == 100.0
        assert vy == 50.0

    def test_position_changes_over_time(self):
        """Test ball position changes with velocity."""
        config = BallConfig(
            initial_x=640, initial_y=360,
            initial_vx=100, initial_vy=0,
            width=1280, height=720
        )
        physics = BallPhysics(config)

        # Simulate 0.1 seconds
        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)

        x, y = physics.get_position()
        # Ball should have moved ~10 pixels right (100 px/s * 0.1s)
        assert 649 < x < 651  # Allow small floating point error
        assert y == 360.0  # No vertical movement

    def test_right_wall_bounce(self):
        """Test ball bounces off right wall."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=185, initial_y=100,  # Near right wall
            initial_vx=100, initial_vy=0,
            elasticity=1.0
        )
        physics = BallPhysics(config)

        # Simulate until ball would hit wall
        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)  # Ball tries to go to x=195, wall at 190

        x, y = physics.get_position()
        vx, vy = physics.get_velocity()

        # Ball should be at or before wall
        assert x <= 200 - config.radius
        # Velocity should be reversed (bounced)
        assert vx < 0

    def test_left_wall_bounce(self):
        """Test ball bounces off left wall."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=15, initial_y=100,  # Near left wall
            initial_vx=-100, initial_vy=0,
            elasticity=1.0
        )
        physics = BallPhysics(config)

        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)

        x, y = physics.get_position()
        vx, vy = physics.get_velocity()

        assert x >= config.radius
        assert vx > 0  # Velocity reversed

    def test_top_wall_bounce(self):
        """Test ball bounces off top wall."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=100, initial_y=15,
            initial_vx=0, initial_vy=-100,
            elasticity=1.0
        )
        physics = BallPhysics(config)

        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)

        x, y = physics.get_position()
        vx, vy = physics.get_velocity()

        assert y >= config.radius
        assert vy > 0

    def test_bottom_wall_bounce(self):
        """Test ball bounces off bottom wall."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=100, initial_y=185,
            initial_vx=0, initial_vy=100,
            elasticity=1.0
        )
        physics = BallPhysics(config)

        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)

        x, y = physics.get_position()
        vx, vy = physics.get_velocity()

        assert y <= 200 - config.radius
        assert vy < 0

    def test_elasticity_reduces_velocity(self):
        """Test elasticity < 1 reduces velocity on bounce."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=185, initial_y=100,
            initial_vx=100, initial_vy=0,
            elasticity=0.8
        )
        physics = BallPhysics(config)

        initial_speed = abs(config.initial_vx)

        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 0.1)  # Should bounce

        vx, vy = physics.get_velocity()
        # Speed after bounce should be 80% of initial
        assert abs(vx) == pytest.approx(initial_speed * 0.8, rel=0.01)

    def test_gravity_accelerates_ball(self):
        """Test gravity increases downward velocity."""
        config = BallConfig(
            width=1000, height=1000, radius=10,
            initial_x=500, initial_y=100,
            initial_vx=0, initial_vy=0,
            gravity=100  # 100 px/s^2
        )
        physics = BallPhysics(config)

        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 1.0)  # 1 second

        vx, vy = physics.get_velocity()
        # After 1 second, vy should be ~100 (gravity * time)
        assert vy == pytest.approx(100, rel=0.01)

    def test_reset_restores_initial_state(self):
        """Test reset returns ball to initial position."""
        config = BallConfig(initial_x=100, initial_y=100, initial_vx=50, initial_vy=50)
        physics = BallPhysics(config)

        # Move the ball
        t0 = time.time()
        physics.update(t0)
        physics.update(t0 + 1.0)

        # Reset
        physics.reset()

        x, y = physics.get_position()
        vx, vy = physics.get_velocity()

        assert x == 100.0
        assert y == 100.0
        assert vx == 50.0
        assert vy == 50.0

    def test_get_state_returns_dict(self):
        """Test get_state returns complete state dictionary."""
        config = BallConfig(initial_x=100, initial_y=200, initial_vx=30, initial_vy=40)
        physics = BallPhysics(config)

        state = physics.get_state(timestamp=12345.678)

        assert state["t"] == 12345.678
        assert state["x"] == 100.0
        assert state["y"] == 200.0
        assert state["vx"] == 30.0
        assert state["vy"] == 40.0

    def test_ball_stays_within_bounds(self):
        """Test ball never leaves the canvas bounds."""
        config = BallConfig(
            width=200, height=200, radius=10,
            initial_x=100, initial_y=100,
            initial_vx=500, initial_vy=500,  # High speed
            elasticity=1.0
        )
        physics = BallPhysics(config)

        t0 = time.time()
        # Simulate many updates
        for i in range(100):
            x, y = physics.update(t0 + i * 0.016)  # ~60 fps

            # Ball center should always be within bounds accounting for radius
            assert config.radius <= x <= config.width - config.radius
            assert config.radius <= y <= config.height - config.radius
