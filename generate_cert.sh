#!/bin/bash
#
# Generate self-signed certificate for WebTransport
#
# The script outputs a SHA-256 hash that must be pasted into the browser client for certificate pinning.

set -e

SERVER_IP=${1:-}

# Create certs directory
mkdir -p certs
cd certs

echo "Generating ECDSA P-256 private key..."
openssl ecparam -name prime256v1 -genkey -noout -out key.pem

# Build alt_names section for SubjectAltName
ALT_NAMES="DNS.1 = localhost
IP.1 = 127.0.0.1
IP.2 = ::1"

if [ -n "$SERVER_IP" ]; then
    ALT_NAMES="$ALT_NAMES
IP.3 = $SERVER_IP"
    echo "Adding server IP to certificate: $SERVER_IP"
fi

# Create OpenSSL configuration
cat > cert.conf << EOF
[req]
default_bits = 256
prompt = no
default_md = sha256
distinguished_name = dn
x509_extensions = v3_req

[dn]
C = US
ST = California
L = San Francisco
O = Ball Tracking Demo
CN = localhost

[v3_req]
basicConstraints = CA:FALSE
keyUsage = nonRepudiation, digitalSignature, keyEncipherment
subjectAltName = @alt_names

[alt_names]
$ALT_NAMES
EOF

echo "Generating self-signed certificate..."
openssl req -new -x509 -key key.pem -out cert.pem -days 14 -config cert.conf

# Calculate SHA-256 hash for browser certificate pinning
CERT_HASH=$(openssl x509 -in cert.pem -outform der | openssl dgst -sha256 -binary | base64)

echo ""
echo "Successfully generated certificates"
echo "- certs/key.pem  (private key)"
echo "- certs/cert.pem (certificate)"
echo ""
echo "Copy this hash to the browser client: "
echo "============================================="
echo "$CERT_HASH"
echo "============================================="
echo ""
echo "Allowed hosts: localhost, 127.0.0.1, ::1${SERVER_IP:+, $SERVER_IP}"

# Clean up config file
rm cert.conf
