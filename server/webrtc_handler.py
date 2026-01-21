"""
WebRTC Handler

Manages WebRTC peer connections and video streaming using aiortc.
Processes SDP offers and generates answers with the ball video track.

Docker Support:
    When running in Docker, set ICE_PORTS (e.g., "49152-49162") and ICE_HOST
    (e.g., "host.docker.internal") environment variables to enable WebRTC
    connectivity through Docker's NAT.
"""

import json
import logging
import os
import re
import socket
from typing import Optional

from aiortc import RTCPeerConnection, RTCSessionDescription

from .ball_physics import BallConfig
from .video_track import BallVideoTrack
from .ground_truth import ground_truth_manager

logger = logging.getLogger(__name__)

# Docker WebRTC port configuration
ICE_PORT_RANGE = os.environ.get("ICE_PORTS", "")  # e.g., "49152-49162"
ICE_HOST = os.environ.get("ICE_HOST", "")  # e.g., "host.docker.internal"

def _patch_aioice_ports():
    """
    Patch aioice to use a fixed port range for Docker compatibility.
    WebRTC requires UDP connectivity, and Docker NAT only forwards exposed ports.
    """
    if not ICE_PORT_RANGE:
        return

    try:
        start, end = map(int, ICE_PORT_RANGE.split("-"))
    except ValueError:
        logger.warning(f"Invalid ICE_PORTS format: {ICE_PORT_RANGE}, expected 'start-end'")
        return

    import asyncio
    import aioice.ice
    from aioice.candidate import Candidate, candidate_foundation, candidate_priority
    from aioice.ice import StunProtocol
    from aioice import turn

    # Track allocated ports
    _port_counter = [start]  # Use list for mutable closure

    # Store original method
    _original_get_component_candidates = aioice.ice.Connection.get_component_candidates

    async def _patched_get_component_candidates(self, component, addresses, timeout=5):
        """Patched to use fixed port range for Docker compatibility."""
        candidates = []
        loop = asyncio.get_event_loop()

        # Get next port from range
        port = _port_counter[0]
        _port_counter[0] += 1
        if _port_counter[0] > end:
            _port_counter[0] = start

        host_protocols = []
        for address in addresses:
            # Skip IPv6 addresses for simplicity in Docker
            if ":" in address:
                continue

            try:
                # Create transport with fixed port
                transport, protocol = await loop.create_datagram_endpoint(
                    lambda: StunProtocol(self),
                    local_addr=(address, port)
                )
                sock = transport.get_extra_info("socket")
                if sock is not None:
                    sock.setsockopt(
                        socket.SOL_SOCKET, socket.SO_RCVBUF, turn.UDP_SOCKET_BUFFER_SIZE
                    )
            except OSError as exc:
                logger.debug(f"Could not bind to {address}:{port} - {exc}")
                continue

            host_protocols.append(protocol)

            # Add host candidate
            candidate_address = protocol.transport.get_extra_info("sockname")
            protocol.local_candidate = Candidate(
                foundation=candidate_foundation("host", "udp", candidate_address[0]),
                component=component,
                transport="udp",
                priority=candidate_priority(component, "host"),
                host=candidate_address[0],
                port=candidate_address[1],
                type="host",
            )
            candidates.append(protocol.local_candidate)
            logger.debug(f"Created fixed-port candidate: {candidate_address[0]}:{candidate_address[1]}")

        # Store protocols for later use
        self._protocols.extend(host_protocols)

        return candidates

    aioice.ice.Connection.get_component_candidates = _patched_get_component_candidates
    logger.info(f"Patched aioice to use port range {start}-{end}")

# Apply patch at module load if configured
_patch_aioice_ports()


class WebRTCHandler:
    """
    Handles WebRTC signaling and peer connection management.

    Creates RTCPeerConnection instances with BallVideoTrack for each
    connected client.
    """

    def __init__(self, ball_config: BallConfig = None):
        """
        Initialize the WebRTC handler.

        Args:
            ball_config: Configuration for the ball physics simulation
        """
        self.ball_config = ball_config or BallConfig()
        self._peer_connections: dict[int, RTCPeerConnection] = {}
        self._video_tracks: dict[int, BallVideoTrack] = {}
        self._connection_counter = 0

    async def handle_offer(self, sdp_offer: str) -> Optional[str]:
        """
        Process an SDP offer and return an SDP answer.

        Creates a new RTCPeerConnection with a BallVideoTrack and
        generates an answer.

        Args:
            sdp_offer: The SDP offer string from the client

        Returns:
            SDP answer string, or None if processing failed
        """
        try:
            # Parse the offer
            offer = RTCSessionDescription(sdp=sdp_offer, type="offer")

            # Create peer connection
            pc = RTCPeerConnection()
            connection_id = self._connection_counter
            self._connection_counter += 1

            self._peer_connections[connection_id] = pc

            # Set up connection state change handler
            @pc.on("connectionstatechange")
            async def on_connection_state_change():
                logger.info(f"Connection {connection_id} state: {pc.connectionState}")
                if pc.connectionState in ("failed", "closed"):
                    await self._cleanup_connection(connection_id)

            @pc.on("iceconnectionstatechange")
            async def on_ice_connection_state_change():
                logger.info(f"Connection {connection_id} ICE state: {pc.iceConnectionState}")

            # Create video track with ground-truth callback
            video_track = BallVideoTrack(
                config=self.ball_config,
                on_frame=lambda t, x, y: ground_truth_manager.broadcast(t, x, y),
            )
            self._video_tracks[connection_id] = video_track

            # Add video track to peer connection
            pc.addTrack(video_track)

            # Set remote description (the offer)
            await pc.setRemoteDescription(offer)

            # Create and set local description (the answer)
            answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)

            logger.info(f"Created WebRTC connection {connection_id}")

            sdp = pc.localDescription.sdp

            # Rewrite ICE candidates for Docker if ICE_HOST is set
            if ICE_HOST:
                sdp = self._rewrite_sdp_for_docker(sdp)

            return sdp

        except Exception as e:
            logger.error(f"Error handling SDP offer: {e}")
            return None

    def _rewrite_sdp_for_docker(self, sdp: str) -> str:
        """
        Rewrite SDP to replace Docker internal IPs with the host IP.

        This is needed because Docker uses NAT, and the container's internal
        IP addresses are not reachable from the browser. We replace them with
        ICE_HOST (typically 'host.docker.internal' which Docker resolves to
        the host machine, or '127.0.0.1' for localhost access).
        """
        # Resolve ICE_HOST if it's a hostname
        try:
            resolved_ip = socket.gethostbyname(ICE_HOST)
            logger.debug(f"Resolved ICE_HOST {ICE_HOST} to {resolved_ip}")
        except socket.gaierror:
            resolved_ip = ICE_HOST
            logger.warning(f"Could not resolve ICE_HOST {ICE_HOST}, using as-is")

        # Pattern to match ICE candidate lines with IP addresses
        # Format: a=candidate:... <ip> <port> typ host ...
        candidate_pattern = re.compile(
            r'^(a=candidate:\S+\s+\d+\s+udp\s+\d+\s+)'  # prefix
            r'(\d+\.\d+\.\d+\.\d+|[0-9a-fA-F:]+)'       # IP (v4 or v6)
            r'(\s+\d+\s+typ\s+host.*)$',                # port and suffix
            re.MULTILINE
        )

        def replace_candidate(match):
            prefix, ip, suffix = match.groups()
            # Only replace private/Docker IPs, not public ones
            if ip.startswith(('172.', '10.', '192.168.', 'fd', 'fe80')):
                logger.debug(f"Rewriting ICE candidate IP: {ip} -> {resolved_ip}")
                return f"{prefix}{resolved_ip}{suffix}"
            return match.group(0)

        rewritten = candidate_pattern.sub(replace_candidate, sdp)

        # Also update c= line if present with internal IP
        c_pattern = re.compile(
            r'^(c=IN IP4\s+)(\d+\.\d+\.\d+\.\d+)(.*)$',
            re.MULTILINE
        )

        def replace_c_line(match):
            prefix, ip, suffix = match.groups()
            if ip.startswith(('172.', '10.', '192.168.')):
                return f"{prefix}{resolved_ip}{suffix}"
            return match.group(0)

        rewritten = c_pattern.sub(replace_c_line, rewritten)

        return rewritten

    async def handle_ice_candidate(self, connection_id: int, candidate_data: dict) -> bool:
        """
        Add an ICE candidate to a peer connection.

        Args:
            connection_id: The connection ID
            candidate_data: ICE candidate dictionary

        Returns:
            True if candidate was added successfully
        """
        pc = self._peer_connections.get(connection_id)
        if pc is None:
            logger.warning(f"No connection found for ID {connection_id}")
            return False

        try:
            from aiortc import RTCIceCandidate

            candidate = RTCIceCandidate(
                sdpMid=candidate_data.get("sdpMid"),
                sdpMLineIndex=candidate_data.get("sdpMLineIndex"),
                candidate=candidate_data.get("candidate"),
            )
            await pc.addIceCandidate(candidate)
            return True
        except Exception as e:
            logger.error(f"Error adding ICE candidate: {e}")
            return False

    async def _cleanup_connection(self, connection_id: int) -> None:
        """Clean up a closed connection."""
        # Stop video track
        track = self._video_tracks.pop(connection_id, None)
        if track:
            track.stop()

        # Close peer connection
        pc = self._peer_connections.pop(connection_id, None)
        if pc:
            await pc.close()

        logger.info(f"Cleaned up connection {connection_id}")

    async def close_all(self) -> None:
        """Close all peer connections."""
        for connection_id in list(self._peer_connections.keys()):
            await self._cleanup_connection(connection_id)
        logger.info("All WebRTC connections closed")

    @property
    def connection_count(self) -> int:
        """Number of active connections."""
        return len(self._peer_connections)

    def configure_all(self, **kwargs) -> None:
        """Configure all active video tracks with new physics parameters and reset simulation."""
        # Update the ball_config for new connections
        if "width" in kwargs:
            self.ball_config.width = int(kwargs["width"])
        if "height" in kwargs:
            self.ball_config.height = int(kwargs["height"])
        if "radius" in kwargs:
            self.ball_config.radius = int(kwargs["radius"])
        if "gravity" in kwargs:
            self.ball_config.gravity = float(kwargs["gravity"])
        if "elasticity" in kwargs:
            self.ball_config.elasticity = float(kwargs["elasticity"])

        # Update all active tracks and reset simulation
        for track in self._video_tracks.values():
            track.physics.configure(**kwargs)
            track.physics.reset()

        logger.info(f"Configured and reset {len(self._video_tracks)} video tracks: {kwargs}")

    def get_config(self) -> dict:
        """Get current ball physics configuration."""
        # Try to get from an active track, otherwise use ball_config
        if self._video_tracks:
            track = next(iter(self._video_tracks.values()))
            return track.physics.get_config()
        else:
            return {
                "width": self.ball_config.width,
                "height": self.ball_config.height,
                "radius": self.ball_config.radius,
                "speed": self.ball_config.initial_vx,
                "gravity": self.ball_config.gravity,
                "elasticity": self.ball_config.elasticity,
            }
