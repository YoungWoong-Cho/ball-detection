"""
WebTransport Server

Handles WebTransport connections for:
1. /signaling - WebRTC SDP exchange via datagrams
2. /ground-truth - Ground-truth coordinate streaming via datagrams
3. Static file serving over HTTP/3
"""

import logging
import mimetypes
from pathlib import Path
from typing import Optional

from aioquic.asyncio import QuicConnectionProtocol
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import (
    H3Event,
    HeadersReceived,
    DatagramReceived,
    WebTransportStreamDataReceived,
)
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import ProtocolNegotiated, QuicEvent

from .ground_truth import ground_truth_manager

logger = logging.getLogger(__name__)


class SignalingHandler:
    """
    Handles WebRTC signaling over WebTransport bidirectional streams.

    Messages are framed with a 4-byte big-endian length prefix.
    Client sends length-prefixed SDP offer, server responds with length-prefixed answer.
    """

    def __init__(
        self,
        session_id: int,
        http: H3Connection,
        protocol: "WebTransportProtocol",
        webrtc_handler,
    ):
        self._session_id = session_id
        self._http = http
        self._protocol = protocol
        self._webrtc_handler = webrtc_handler
        self._stream_data: dict[int, bytes] = {}  # Buffer for incomplete stream data
        self._expected_length: dict[int, int] = {}  # Expected message length per stream

    def handle_stream_data(self, stream_id: int, data: bytes, stream_ended: bool) -> None:
        """Handle incoming stream data (length-prefixed SDP offer)."""
        import asyncio
        import struct

        # Buffer the data
        if stream_id not in self._stream_data:
            self._stream_data[stream_id] = b""
        self._stream_data[stream_id] += data

        buffered = self._stream_data[stream_id]

        # Check if we have the length prefix (4 bytes)
        if stream_id not in self._expected_length and len(buffered) >= 4:
            self._expected_length[stream_id] = struct.unpack(">I", buffered[:4])[0]
            logger.debug(f"Stream {stream_id}: expecting {self._expected_length[stream_id]} bytes")

        # Check if we have the complete message
        if stream_id in self._expected_length:
            expected = self._expected_length[stream_id]
            if len(buffered) >= 4 + expected:
                # Extract the message (skip 4-byte header)
                message_data = buffered[4:4 + expected]
                # Clean up
                del self._stream_data[stream_id]
                del self._expected_length[stream_id]
                # Process the offer
                asyncio.create_task(self._process_offer(stream_id, message_data))

    async def _process_offer(self, stream_id: int, data: bytes) -> None:
        """Process complete SDP offer and send length-prefixed answer on the same stream."""
        import struct
        try:
            sdp_offer = data.decode("utf-8")
            logger.info(f"Received SDP offer ({len(sdp_offer)} bytes) via WebTransport stream {stream_id}")

            # Process offer and get answer from WebRTC handler
            sdp_answer = await self._webrtc_handler.handle_offer(sdp_offer)

            if sdp_answer:
                # Send length-prefixed answer on the same bidirectional stream
                # Use QUIC stream directly for WebTransport (not H3 DATA frames)
                answer_bytes = sdp_answer.encode("utf-8")
                length_prefix = struct.pack(">I", len(answer_bytes))
                self._protocol._quic.send_stream_data(stream_id, length_prefix + answer_bytes, end_stream=True)
                self._protocol.transmit()
                logger.info(f"Sent SDP answer ({len(answer_bytes)} bytes) via WebTransport stream {stream_id}")

        except Exception as e:
            logger.error(f"Error handling SDP offer: {e}")


class ConfigHandler:
    """
    Handles ball physics configuration over WebTransport bidirectional streams.

    Receives JSON configuration and applies it to all active video tracks.
    Returns the current configuration as JSON response.
    """

    def __init__(
        self,
        session_id: int,
        http: H3Connection,
        protocol: "WebTransportProtocol",
        webrtc_handler,
    ):
        self._session_id = session_id
        self._http = http
        self._protocol = protocol
        self._webrtc_handler = webrtc_handler
        self._stream_data: dict[int, bytes] = {}
        self._expected_length: dict[int, int] = {}

    def handle_stream_data(self, stream_id: int, data: bytes, stream_ended: bool) -> None:
        """Handle incoming stream data (length-prefixed JSON config)."""
        import asyncio
        import struct

        # Buffer the data
        if stream_id not in self._stream_data:
            self._stream_data[stream_id] = b""
        self._stream_data[stream_id] += data

        buffered = self._stream_data[stream_id]

        # Check if we have the length prefix (4 bytes)
        if stream_id not in self._expected_length and len(buffered) >= 4:
            self._expected_length[stream_id] = struct.unpack(">I", buffered[:4])[0]

        # Check if we have the complete message
        if stream_id in self._expected_length:
            expected = self._expected_length[stream_id]
            if len(buffered) >= 4 + expected:
                message_data = buffered[4:4 + expected]
                del self._stream_data[stream_id]
                del self._expected_length[stream_id]
                asyncio.create_task(self._process_config(stream_id, message_data))

    async def _process_config(self, stream_id: int, data: bytes) -> None:
        """Process config request and send current config as response."""
        import json
        import struct

        try:
            config_request = json.loads(data.decode("utf-8"))
            logger.info(f"Received config request: {config_request}")

            # Apply configuration if provided
            if config_request:
                self._webrtc_handler.configure_all(**config_request)

            # Get current config and send as response
            current_config = self._webrtc_handler.get_config()
            response = json.dumps(current_config).encode("utf-8")
            length_prefix = struct.pack(">I", len(response))

            self._protocol._quic.send_stream_data(stream_id, length_prefix + response, end_stream=True)
            self._protocol.transmit()
            logger.info(f"Sent config response: {current_config}")

        except Exception as e:
            logger.error(f"Error handling config request: {e}")


class GroundTruthHandler:
    """
    Handles ground-truth coordinate streaming over WebTransport datagrams.

    Once connected, the client receives (timestamp, x, y) coordinates
    for each video frame via datagrams.
    """

    def __init__(
        self,
        session_id: int,
        http: H3Connection,
        protocol: "WebTransportProtocol",
    ):
        self._session_id = session_id
        self._http = http
        self._protocol = protocol

    def send_datagram(self, data: bytes) -> None:
        """Send ground-truth data as datagram."""
        self._http.send_datagram(self._session_id, data)
        self._protocol.transmit()


class WebTransportProtocol(QuicConnectionProtocol):
    """
    Main protocol handler for WebTransport connections.

    Routes requests to appropriate handlers based on path:
    - /signaling -> SignalingHandler
    - /ground-truth -> GroundTruthHandler
    - Other paths -> Static file server
    """

    def __init__(self, *args, webrtc_handler=None, static_dir=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._http: Optional[H3Connection] = None
        self._webrtc_handler = webrtc_handler
        self._static_dir = Path(static_dir) if static_dir else None

        # Each QUIC connection has at most one WebTransport session
        # (each URL like /signaling or /ground-truth creates a new connection)
        self._signaling_handler: Optional[SignalingHandler] = None
        self._ground_truth_handler: Optional[GroundTruthHandler] = None
        self._config_handler: Optional[ConfigHandler] = None

    def quic_event_received(self, event: QuicEvent) -> None:
        """Handle QUIC-level events."""
        if isinstance(event, ProtocolNegotiated):
            self._http = H3Connection(self._quic, enable_webtransport=True)

        if self._http is not None:
            for h3_event in self._http.handle_event(event):
                logger.debug(f"H3 event: {type(h3_event).__name__}")
                self._h3_event_received(h3_event)

    def _h3_event_received(self, event: H3Event) -> None:
        """Handle HTTP/3-level events."""
        if isinstance(event, HeadersReceived):
            headers = dict(event.headers)
            method = headers.get(b":method", b"").decode()
            path = headers.get(b":path", b"").decode()
            protocol = headers.get(b":protocol", b"").decode()

            if method == "CONNECT" and protocol == "webtransport":
                self._handle_webtransport_connect(event.stream_id, path)
            elif method == "GET":
                self._handle_static_file(event.stream_id, path)
            else:
                self._send_response(event.stream_id, 405, end_stream=True)

        elif isinstance(event, WebTransportStreamDataReceived):
            # Route stream data to appropriate handler
            if self._signaling_handler:
                self._signaling_handler.handle_stream_data(
                    event.stream_id, event.data, event.stream_ended
                )
            elif self._config_handler:
                self._config_handler.handle_stream_data(
                    event.stream_id, event.data, event.stream_ended
                )

        elif isinstance(event, DatagramReceived):
            self._handle_datagram(event)

    def _handle_webtransport_connect(self, stream_id: int, path: str) -> None:
        """Handle WebTransport CONNECT request."""
        if path == "/signaling" or path.startswith("/signaling?"):
            if self._webrtc_handler is None:
                logger.error("WebRTC handler not configured")
                self._send_response(stream_id, 503, end_stream=True)
                return

            self._signaling_handler = SignalingHandler(stream_id, self._http, self, self._webrtc_handler)
            self._send_response(stream_id, 200)
            logger.info(f"Signaling WebTransport session established: {stream_id}")

        elif path == "/ground-truth" or path.startswith("/ground-truth?"):
            self._ground_truth_handler = GroundTruthHandler(stream_id, self._http, self)
            ground_truth_manager.add_handler(self._ground_truth_handler)
            self._send_response(stream_id, 200)
            logger.info(f"Ground-truth WebTransport session established: {stream_id}")

        elif path == "/config" or path.startswith("/config?"):
            if self._webrtc_handler is None:
                logger.error("WebRTC handler not configured")
                self._send_response(stream_id, 503, end_stream=True)
                return

            self._config_handler = ConfigHandler(stream_id, self._http, self, self._webrtc_handler)
            self._send_response(stream_id, 200)
            logger.info(f"Config WebTransport session established: {stream_id}")

        else:
            self._send_response(stream_id, 404, end_stream=True)

    def _handle_datagram(self, event: DatagramReceived) -> None:
        """Route datagram to signaling handler."""
        import asyncio

        logger.info(f"Received datagram: {len(event.data)} bytes")

        # Each connection has at most one signaling handler
        # Datagrams only come from signaling (ground-truth is server->client only)
        if self._signaling_handler:
            logger.info("Routing to signaling handler")
            asyncio.create_task(self._signaling_handler.handle_datagram(event.data))
        else:
            logger.warning(f"Received datagram but no signaling handler")

    def _handle_static_file(self, stream_id: int, path: str) -> None:
        """Serve static files over HTTP/3."""
        if self._static_dir is None:
            self._send_response(stream_id, 404, end_stream=True)
            return

        # Normalize path
        if path == "/" or path == "":
            path = "/index.html"

        # Security: prevent path traversal
        try:
            file_path = (self._static_dir / path.lstrip("/")).resolve()
            if not str(file_path).startswith(str(self._static_dir.resolve())):
                self._send_response(stream_id, 403, end_stream=True)
                return
        except Exception:
            self._send_response(stream_id, 400, end_stream=True)
            return

        if not file_path.is_file():
            self._send_response(stream_id, 404, end_stream=True)
            return

        # Determine content type
        content_type, _ = mimetypes.guess_type(str(file_path))
        if content_type is None:
            content_type = "application/octet-stream"

        # Read and send file
        try:
            content = file_path.read_bytes()
            headers = [
                (b":status", b"200"),
                (b"content-type", content_type.encode()),
                (b"content-length", str(len(content)).encode()),
            ]
            self._http.send_headers(stream_id, headers)
            self._http.send_data(stream_id, content, end_stream=True)
            self.transmit()
            logger.debug(f"Served static file: {path}")
        except Exception as e:
            logger.error(f"Error serving file {path}: {e}")
            self._send_response(stream_id, 500, end_stream=True)

    def _send_response(self, stream_id: int, status_code: int, end_stream: bool = False) -> None:
        """Send HTTP/3 response headers."""
        headers = [(b":status", str(status_code).encode())]
        if status_code == 200:
            headers.append((b"sec-webtransport-http3-draft", b"draft02"))
        self._http.send_headers(stream_id=stream_id, headers=headers, end_stream=end_stream)
        self.transmit()

    def connection_lost(self, exc) -> None:
        """Clean up handlers when connection is lost."""
        # Remove ground-truth handler
        if self._ground_truth_handler:
            ground_truth_manager.remove_handler(self._ground_truth_handler)
            self._ground_truth_handler = None

        # Clean up signaling handler
        self._signaling_handler = None

        logger.info("Connection lost")
        super().connection_lost(exc)


def create_webtransport_configuration(cert_path: str, key_path: str) -> QuicConfiguration:
    """Create QUIC configuration for WebTransport server."""
    configuration = QuicConfiguration(
        alpn_protocols=H3_ALPN,
        is_client=False,
        max_datagram_frame_size=65536,
    )
    configuration.load_cert_chain(cert_path, key_path)
    return configuration
