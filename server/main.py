#!/usr/bin/env python3
"""
WebRTC + WebTransport Ball Tracking Demo

Main entry point for the server. Handles:
- HTTPS server for static file serving (TCP)
- WebTransport connections for signaling and ground-truth (QUIC/UDP)
- WebRTC video streaming with synthetic ball video
- Graceful shutdown on SIGINT/SIGTERM
"""

import argparse
import asyncio
import logging
import signal
import ssl
import sys
from functools import partial
from pathlib import Path

from aiohttp import web
from aioquic.asyncio import serve

from .ball_physics import BallConfig
from .webrtc_handler import WebRTCHandler
from .webtransport_server import WebTransportProtocol, create_webtransport_configuration

logger = logging.getLogger(__name__)


class Server:
    """
    Main server class that manages all components.

    Runs two servers:
    - HTTPS server on TCP for static file serving (browsers access this first)
    - WebTransport server on QUIC/UDP for signaling and data streaming
    """

    def __init__(
        self,
        host: str,
        port: int,
        cert_path: str,
        key_path: str,
        static_dir: str,
        ball_config: BallConfig,
    ):
        self.host = host
        self.port = port
        self.cert_path = cert_path
        self.key_path = key_path
        self.static_dir = Path(static_dir)
        self.ball_config = ball_config

        self._webrtc_handler = WebRTCHandler(ball_config)
        self._quic_server = None
        self._http_runner = None
        self._shutdown_event = asyncio.Event()

    async def start(self) -> None:
        """Start both HTTPS and WebTransport servers."""
        # Validate paths
        if not Path(self.cert_path).exists():
            raise FileNotFoundError(f"Certificate not found: {self.cert_path}")
        if not Path(self.key_path).exists():
            raise FileNotFoundError(f"Private key not found: {self.key_path}")

        # Always start HTTPS server (needed for Alt-Svc header to discover HTTP/3)
        await self._start_https_server()

        # Start WebTransport server (QUIC/UDP)
        await self._start_webtransport_server()

        logger.info(f"Ball config: {self.ball_config.width}x{self.ball_config.height}, "
                   f"radius={self.ball_config.radius}, gravity={self.ball_config.gravity}, "
                   f"elasticity={self.ball_config.elasticity}")
        logger.info("Server started. Press Ctrl+C to stop.")

    async def _start_https_server(self) -> None:
        """Start HTTPS server for static file serving."""
        app = web.Application()

        if self.static_dir.exists():
            # Serve index.html for root path
            async def index_handler(request):
                return web.FileResponse(self.static_dir / 'index.html')

            app.router.add_get('/', index_handler)

            # Serve other static files
            app.router.add_static('/', self.static_dir)
        else:
            logger.warning(f"Static directory not found: {self.static_dir}")
            logger.warning("Static file serving disabled. Use Vite dev server for frontend.")

        # Create SSL context
        ssl_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ssl_context.load_cert_chain(self.cert_path, self.key_path)

        # Start server
        self._http_runner = web.AppRunner(app)
        await self._http_runner.setup()

        # Bind to 0.0.0.0 if host is ::
        http_host = "0.0.0.0" if self.host == "::" else self.host
        site = web.TCPSite(self._http_runner, http_host, self.port, ssl_context=ssl_context)
        await site.start()

        logger.info(f"HTTPS server (static files) running on https://{http_host}:{self.port}")

    async def _start_webtransport_server(self) -> None:
        """Start WebTransport server for signaling and ground-truth."""
        configuration = create_webtransport_configuration(self.cert_path, self.key_path)

        def create_protocol(*args, **kwargs):
            return WebTransportProtocol(
                *args,
                webrtc_handler=self._webrtc_handler,
                static_dir=self.static_dir,
                **kwargs,
            )

        self._quic_server = await serve(
            self.host,
            self.port,
            configuration=configuration,
            create_protocol=create_protocol,
        )

        logger.info(f"WebTransport server (QUIC/UDP) running on port {self.port}")

    async def stop(self) -> None:
        """Stop the server gracefully."""
        logger.info("Shutting down server...")

        # Close all WebRTC connections
        await self._webrtc_handler.close_all()

        # Close HTTP server
        if self._http_runner:
            await self._http_runner.cleanup()

        # Close QUIC server
        if self._quic_server:
            self._quic_server.close()

        logger.info("Server stopped.")
        self._shutdown_event.set()

    async def wait_for_shutdown(self) -> None:
        """Wait until shutdown is triggered."""
        await self._shutdown_event.wait()


def setup_signal_handlers(server: Server, loop: asyncio.AbstractEventLoop) -> None:
    """Set up signal handlers for graceful shutdown."""

    def signal_handler(sig: signal.Signals) -> None:
        logger.info(f"Received signal {sig.name}, initiating shutdown...")
        loop.create_task(server.stop())

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, partial(signal_handler, sig))


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="WebRTC + WebTransport Ball Tracking Demo",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )

    # Server options
    parser.add_argument("--host", type=str, default="::", help="Bind address")
    parser.add_argument("--port", type=int, default=4433, help="Bind port")
    parser.add_argument(
        "--certificate", type=str, default="certs/cert.pem", help="TLS certificate path"
    )
    parser.add_argument(
        "--private-key", type=str, default="certs/key.pem", help="TLS private key path"
    )
    parser.add_argument(
        "--static-dir", type=str, default="client/dist", help="Static files directory"
    )

    # Ball physics options
    parser.add_argument("--width", type=int, default=1280, help="Video width")
    parser.add_argument("--height", type=int, default=720, help="Video height")
    parser.add_argument("--radius", type=int, default=30, help="Ball radius")
    parser.add_argument("--speed", type=float, default=300.0, help="Initial ball speed (px/s)")
    parser.add_argument("--gravity", type=float, default=0.0, help="Gravity (px/s^2)")
    parser.add_argument("--elasticity", type=float, default=1.0, help="Bounce elasticity (0-1)")

    # Logging
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")

    return parser.parse_args()


async def main() -> None:
    """Main entry point."""
    args = parse_args()

    # Configure logging
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    # Create ball configuration
    ball_config = BallConfig(
        width=args.width,
        height=args.height,
        radius=args.radius,
        initial_vx=args.speed,
        initial_vy=args.speed * 0.7,  # Slight angle
        gravity=args.gravity,
        elasticity=args.elasticity,
    )

    # Create server
    server = Server(
        host=args.host,
        port=args.port,
        cert_path=args.certificate,
        key_path=args.private_key,
        static_dir=args.static_dir,
        ball_config=ball_config,
    )

    # Set up signal handlers
    loop = asyncio.get_running_loop()
    setup_signal_handlers(server, loop)

    try:
        await server.start()
        await server.wait_for_shutdown()
    except FileNotFoundError as e:
        logger.error(str(e))
        logger.error("Please run generate_cert.sh to create certificates.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Server error: {e}")
        sys.exit(1)


def run() -> None:
    """Entry point for the package."""
    asyncio.run(main())


if __name__ == "__main__":
    run()
