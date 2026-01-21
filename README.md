# WebRTC + WebTransport Ball Detection Web Application

A minimal client-server web application demonstrating WebRTC video streaming with WebTransport signaling. The server generates a synthetic video of a bouncing ball, streams it to the browser via WebRTC, and sends ground-truth coordinates via WebTransport. The client detects the ball using OpenCV.js and displays the error between detected and ground-truth positions.

## Requirements
- General
   - Implement a minimal client–server web application.
   - The server must serve the client web application.
   - Code must be readable, well-structured, and documented.
   - Tradeoffs and shortcuts must be explained in comments or README
- Frontend (Browser)
   - Create a WebRTC SDP offer and send it to the server via WebTransport.
   - Receive a WebRTC video track from the server and render it in the browser.
   - For each received frame, detect the center of the moving ball as (x, y) coordinates.
   - Receive ground-truth (timestamp, x, y) coordinate data from the server via WebTransport.
   - Display error values calculated from ground-truth versus detected in the frontend.
- Server
   - Serve the client web application.
   - Receive WebRTC SDP offers via WebTransport and respond with valid SDP answers.
   - Generate a synthetic video stream of a ball bouncing in a two-dimensional space.
   - Stream the generated video to the client using WebRTC.
   - Send ground-truth (timestamp, x, y) data via WebTransport.
   - Handle graceful shutdown on SIGINT and SIGTERM.
   - Provide testing certs or scripts to generate it for HTTP/3
- Testing
   - Provide unit tests for at least two non-trivial components.
- Documentation
   - Provide a README describing the high-level design.
   - Document the frontend-backend message flow.
   - Describe major design decisions and tradeoffs.
- Packaging
   - Provide a Dockerfile for the server.
   - The application must be runnable locally using the docker image with mounted certs.

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│  BROWSER CLIENT                                                         │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │  1. WebTransport /signaling -> SDP Offer                           │ │
│  │  2. Receive SDP Answer -> Establish WebRTC                         │ │
│  │  3. WebTransport /ground-truth -> Receive coordinates              │ │
│  │  4. Video -> Canvas -> OpenCV.js -> Detect ball center             │ │
│  │  5. Compare detected vs ground-truth -> Display error              │ │
│  └────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
                    │                              │
                    │ WebTransport                 │ WebTransport
                    │ (SDP Signaling)              │ (Ground-Truth)
                    ▼                              ▼
┌─────────────────────────────────────────────────────────────────────────┐
│   PYTHON SERVER                                                         │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │  WebTransport Server (aioquic)                                     │ │
│  │  ├─ /signaling     -> SDP offer/answer exchange                    │ │
│  │  ├─ /ground-truth  -> Coordinate datagrams (30 Hz)                 │ │
│  │  └─ /*             -> Static file serving                          │ │
│  ├────────────────────────────────────────────────────────────────────┤ │
│  │  WebRTC Handler (aiortc)                                           │ │
│  │  └─ BallVideoTrack -> Synthetic video                              │ │
│  ├────────────────────────────────────────────────────────────────────┤ │
│  │  Ball Physics Engine                                               │ │
│  │  └─ Configurable bouncing simulation with gravity/elasticity       │ │
│  └────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

## Message Flow

1. Client loads page from server (HTTP/3 static file serving)

2. User clicks "Connect" with certificate hash  
-> Client creates WebTransport to `/signaling`  
-> Server accepts WebTransport session

3. Client creates RTCPeerConnection  
-> Client generates SDP offer  
-> Client sends offer via WebTransport bidirectional stream  
-> Server receives offer  
-> Server creates RTCPeerConnection with BallVideoTrack  
-> Server generates SDP answer  
-> Server sends answer via WebTransport stream

4. Client receives SDP answer  
-> Client sets [remote description](https://developer.mozilla.org/en-US/docs/Web/API/RTCPeerConnection/setRemoteDescription) to store server's answer  
-> WebRTC connection established  
-> Video starts streaming via SRTP

5. Client creates second WebTransport to `/ground-truth`  
-> Server starts sending coordinate datagrams

6. Per video frame,
- Server: BallVideoTrack renders frame with ball at `(x, y)`
- Server: Broadcasts ground-truth `{t, x, y}` via datagram
- Client: Receives video frame via WebRTC
- Client: Draws frame to canvas, runs OpenCV.js HoughCircles
- Client: Receives ground-truth via WebTransport datagram
- Client: Calculates error = `|detected - ground_truth|`

## Quick Start

### Testing environment

This project is tested with the following environment:
- Mac OS, Apple M4
- Python 3.12.11
- Node.js v22.18.0
- Chrome Version 143.0.7499.194 (Official Build) (arm64)

### Local Development

1. Prepare backend environment:
   ```bash
   python3 -m venv venv
   source ./venv/bin/activate
   pip install -r requirements.txt
   ```

2. Prepare frontend client:
   ```bash
   cd client
   npm install
   npm run build
   ```

3. Generate TLS certificates:
   ```bash
   ./generate_cert.sh
   ```
   Copy the certificate hash that's printed.

4. Start the server:
   ```bash
   python3 -m server.main
   ```

5. Open in browser:
   - Navigate to `https://localhost:4433` (Note that we use `https`, not `http`)
   - Paste the certificate hash
   - Click "Connect"

### Client Development

For hot-reload during client development:
```bash
cd client
npm run dev
```
This starts Vite's dev server. Note: You'll still need the Python server running for WebTransport/WebRTC.

### Docker

1. Generate certificates:
   ```bash
   ./generate_cert.sh
   ```

2. Build and run:
   ```bash
   docker build -t ball-detection .
   docker run -p 4433:4433/udp -p 4433:4433/tcp -p 49152-49162:49152-49162/udp \
     -e ICE_HOST=127.0.0.1 -e ICE_PORTS=49152-49162 \
     -v $(pwd)/certs:/app/certs:ro ball-detection
   ```

   The container uses environment variables to configure WebRTC for Docker's NAT:
   - `ICE_HOST`: IP address to advertise in SDP (use `127.0.0.1` for localhost access)
   - `ICE_PORTS`: UDP port range for WebRTC media (must match exposed ports)

3. Open in browser with the certificate hash from step 1.

## Configuration

### Server Options

```
python -m server.main [OPTIONS]

Options:
  --host TEXT: Bind address (default: ::)
  --port INTEGER: Bind port (default: 4433)
  --certificate: TLS certificate path (default: certs/cert.pem)
  --private-key: TLS private key path (default: certs/key.pem)
  --static-dir: Static files directory (default: client/dist)

Ball Physics:
  --width INTEGER: Video width (default: 1280)
  --height INTEGER: Video height (default: 720)
  --radius INTEGER: Ball radius in pixels (default: 30)
  --speed FLOAT: Initial ball speed in px/s (default: 300)
  --gravity FLOAT: Gravity in px/s^2 (default: 0, no gravity)
  --elasticity FLOAT: Bounce elasticity 0-1 (default: 1.0, perfect bounce)

Misc:
  -v, --verbose Enable debug logging
```

## Project Structure

```
ball-detection/
├── server/                     # Python server
│   ├── main.py                 # Entry point, CLI, signal handling
│   ├── ball_physics.py         # Bouncing ball simulation
│   ├── video_track.py          # aiortc MediaStreamTrack
│   ├── ground_truth.py         # Coordinate broadcasting
│   ├── webrtc_handler.py       # RTCPeerConnection management
│   └── webtransport_server.py  # WebTransport + static serving
├── client/                     # React + TypeScript client (Vite + shadcn/ui)
│   ├── src/
│   │   ├── App.tsx             # Main React component
│   │   ├── index.css           # Tailwind CSS with shadcn theme
│   │   ├── components/         # React components
│   │   │   ├── ui/             # shadcn/ui components
│   │   │   │   ├── button.tsx  # Button component
│   │   │   │   ├── card.tsx    # Card component
│   │   │   │   └── input.tsx   # Input component
│   │   │   ├── StatusDot.tsx   # Connection status indicator
│   │   │   ├── Metric.tsx      # Metric display component
│   │   │   └── ErrorChart.tsx  # Error visualization chart
│   │   ├── hooks/
│   │   │   └── useBallTracking.ts # Main application hook
│   │   └── lib/                # Utility modules
│   │       ├── utils.ts        # Tailwind class merge utility
│   │       ├── types.ts        # TypeScript type definitions
│   │       ├── webtransport.ts # WebTransport client classes
│   │       ├── webrtc.ts       # WebRTC client class
│   │       ├── ball-detector.ts # OpenCV.js detection
│   │       └── error-calculator.ts # Error calculations
│   ├── index.html              # Entry HTML (loads OpenCV.js)
│   ├── package.json            # Node.js dependencies
│   ├── vite.config.ts          # Vite configuration (Tailwind plugin)
│   └── tsconfig.json           # TypeScript configuration
├── tests/
│   ├── test_ball_physics.py    # Physics engine tests
│   ├── test_ground_truth.py    # Ground-truth manager tests
│   ├── test_error_calc.py      # Error calculation tests
│   └── test_ball_detector.py   # Detection algorithm tests
├── certs/                      # Generated certificates
├── generate_cert.sh            # Certificate generation script
├── Dockerfile                  # Multi-stage container build
├── requirements.txt            # Python dependencies
└── README.md
```

## Design Decisions and Tradeoffs

### Why Separate WebTransport Connections?

**Decision**: Use two WebTransport connections (/signaling and /ground-truth).

**Rationale**:
- Clear separation of concerns
- Signaling uses reliable streams (ordered, guaranteed delivery)
- Ground-truth uses datagrams (low latency, acceptable loss)
- Easier to reason about lifecycle

**Tradeoff**: Two connections means two QUIC handshakes. Could be optimized to use a single connection with multiplexed streams/datagrams.

### Why Bidirectional Streams for SDP Signaling?

**Decision**: Use WebTransport bidirectional streams for SDP offer/answer exchange.

**Rationale**:
- SDP exchange is request-response: client sends offer, server responds with answer
- Bidirectional streams provide a single logical channel for both directions
- Ensures the answer arrives on the same stream as the offer was sent
- Simpler than coordinating separate send/receive streams

**Alternative**: Could use two unidirectional streams, but adds complexity for no benefit in this use case.

### Why Certificate Hash for WebTransport?

**Decision**: Require users to paste the certificate's SHA-256 hash to connect.

**Rationale**:
- WebTransport over HTTP/3 requires TLS, but browsers reject self-signed certificates by default
- The `serverCertificateHashes` option allows bypassing CA validation for development

**Location**: The hash is passed to `new WebTransport(url, { serverCertificateHashes: [...] })` in `client/src/lib/webtransport.ts`.

### Why SRTP for Video Streaming?

**Decision**: Use WebRTC's built-in SRTP for video transport.

**Rationale**:
- RTP (Real-time Transport Protocol) handles media packetization, timing, and sequencing
- SRTP (Secure RTP) encrypts RTP packets to prevent eavesdropping
- DTLS (Datagram TLS) establishes the encryption keys between peers
- WebRTC mandates DTLS-SRTP—browsers won't accept unencrypted media

**Flow**: DTLS handshake -> derive SRTP keys -> encrypt/decrypt RTP packets with SRTP.

### Why use streams for signaling and datagrams for ground-truth?

Streams are reliable and ordered, whereas datagrams are unreliable, unordered, but doesn't have HOL blocking and has lower latency.

### Why aiortc for Video Generation?

**Decision**: Use aiortc's MediaStreamTrack for synthetic video.

**Rationale**:
- Pure Python implementation
- Integrates well with QUIC event loop

**Tradeoff**: Higher CPU usage than hardware-accelerated encoding. Acceptable for demo purposes.

### Why OpenCV.js HoughCircles?

**Decision**: Use Hough Circle Transform for ball detection.

**Rationale**:
- Robust and well-tuned
- Runs in browser without server roundtrip
- Single detection call per frame

**Tradeoff**: Requires loading 8MB OpenCV.js library. Could use simpler color-based centroid detection for known ball color.

### Docker and WebRTC Networking

**Decision**: Use fixed port range and SDP rewriting for Docker compatibility.

**Rationale**:
- WebRTC uses dynamic UDP ports for media (separate from signaling port 4433)
- Docker NAT only forwards explicitly exposed ports
- Solution: Patch aioice to use fixed port range (49152-49162), expose those ports, and rewrite SDP ICE candidates to use the host's address

**Tradeoff**: Requires exposing additional UDP ports and setting environment variables. On Linux, `--network=host` is simpler but not portable. On macOS/Windows with Docker Desktop, UDP port forwarding through the VM layer can be unreliable for WebRTC.

## Testing

Run the test suite:
```bash
pytest tests/ -v
```

Tests cover:
- Ball Physics: Position updates, wall collisions, elasticity, gravity
- Ground Truth: Serialization, handler management, broadcasting
- Error Calculation: Distance computation, edge cases, statistics
- Ball Detection: Frame rendering, mock detection algorithm
