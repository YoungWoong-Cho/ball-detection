# Stage 1: Build React client
FROM node:20-slim AS client-builder

WORKDIR /app/client
COPY client/package*.json ./
RUN npm ci
COPY client/ ./
RUN npm run build

# Stage 2: Python server
FROM python:3.12-slim

# Install system dependencies for aiortc (WebRTC)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libavcodec-dev \
    libavformat-dev \
    libavutil-dev \
    libswscale-dev \
    libsrtp2-dev \
    libvpx-dev \
    libopus-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY server/ server/

# Copy built client from builder stage
COPY --from=client-builder /app/client/dist client/dist

# Create certs directory (will be mounted at runtime)
RUN mkdir -p certs

# Expose WebTransport port (QUIC signaling)
EXPOSE 4433/udp
EXPOSE 4433/tcp

# Expose WebRTC media ports (ICE candidates use this range)
EXPOSE 49152-49162/udp

# Environment variables for Docker WebRTC compatibility
# ICE_HOST: IP that browser can reach (127.0.0.1 via Docker port forwarding)
# ICE_PORTS: UDP port range for WebRTC media (must match exposed ports)
ENV ICE_HOST=127.0.0.1
ENV ICE_PORTS=49152-49162

# Health check - verify the server process is running
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import socket; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('127.0.0.1', 4433)); s.close()" || exit 1

# Default command
# Note: Certificates must be mounted at /app/certs
ENTRYPOINT ["python", "-m", "server.main"]

# Default arguments (can be overridden)
CMD ["--host", "::", "--port", "4433", "--certificate", "certs/cert.pem", "--private-key", "certs/key.pem", "--static-dir", "client/dist"]
