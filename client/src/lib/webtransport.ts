/**
 * WebTransport Client
 *
 * Handles WebTransport connections for signaling and ground-truth streaming.
 */

import type { ConnectionState, GroundTruthData, BallConfig } from './types';

/**
 * Create WebTransport options with certificate hash for self-signed certs.
 */
function createTransportOptions(certHash: string): WebTransportOptions {
  const options: WebTransportOptions = {};
  if (certHash) {
    try {
      const binary = atob(certHash);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) {
        bytes[i] = binary.charCodeAt(i);
      }
      options.serverCertificateHashes = [{
        algorithm: 'sha-256',
        value: bytes.buffer
      }];
    } catch (e) {
      console.error('Invalid certificate hash:', e);
    }
  }
  return options;
}

export class WebTransportSignaling {
  private baseUrl: string;
  private certHash: string;
  private transport: WebTransport | null = null;
  public onStateChange: ((state: ConnectionState) => void) | null = null;

  constructor(baseUrl: string, certHash: string) {
    this.baseUrl = baseUrl;
    this.certHash = certHash;
  }

  async connect(): Promise<boolean> {
    const url = `${this.baseUrl}/signaling`;
    const options = createTransportOptions(this.certHash); // Needed for WebTransport to accept self-signed certificates which requires HTTPS/TLS (secure connection)

    try {
      this.transport = new WebTransport(url, options);
      this.onStateChange?.('connecting');

      await this.transport.ready;
      console.log('Signaling WebTransport ready');
      this.onStateChange?.('connected');

      this.transport.closed.then(() => {
        this.onStateChange?.('disconnected');
      }).catch(e => {
        console.error('Signaling transport closed with error:', e);
        this.onStateChange?.('error');
      });

      return true;
    } catch (e) {
      console.error('Signaling connection failed:', e);
      this.onStateChange?.('error');
      throw e;
    }
  }

  /**
   * Send SDP offer via bidirectional stream and receive answer.
   * Uses 4-byte length prefix framing.
   */
  async exchangeSdp(offer: string): Promise<string> {
    if (!this.transport) {
      throw new Error('Not connected');
    }

    console.log('Sending SDP offer via WebTransport stream, length:', offer.length);
    const stream = await this.transport.createBidirectionalStream();

    // Send offer
    const encoder = new TextEncoder();
    const offerBytes = encoder.encode(offer);
    const lengthPrefix = new Uint8Array(4);
    new DataView(lengthPrefix.buffer).setUint32(0, offerBytes.length, false);

    const writer = stream.writable.getWriter();
    await writer.write(lengthPrefix);
    await writer.write(offerBytes);
    writer.releaseLock();
    console.log('SDP offer sent, waiting for answer...');

    // Read answer
    const reader = stream.readable.getReader();

    // Read 4-byte length prefix
    let headerBytes = new Uint8Array(0);
    while (headerBytes.length < 4) {
      const { value, done } = await reader.read();
      if (done) throw new Error('Stream closed before answer length');
      const newHeader = new Uint8Array(headerBytes.length + value.length);
      newHeader.set(headerBytes);
      newHeader.set(value, headerBytes.length);
      headerBytes = newHeader;
    }
    const answerLength = new DataView(headerBytes.buffer).getUint32(0, false);

    // Read answer body
    let answerBytes = headerBytes.slice(4);
    while (answerBytes.length < answerLength) {
      const { value, done } = await reader.read();
      if (done) throw new Error('Stream closed before complete answer');
      const newAnswer = new Uint8Array(answerBytes.length + value.length);
      newAnswer.set(answerBytes);
      newAnswer.set(value, answerBytes.length);
      answerBytes = newAnswer;
    }
    reader.releaseLock();

    const decoder = new TextDecoder();
    const answer = decoder.decode(answerBytes.slice(0, answerLength));
    console.log('Received SDP answer via WebTransport, length:', answer.length);

    return answer;
  }

  close(): void {
    if (this.transport) {
      this.transport.close();
      this.transport = null;
    }
  }
}

export class WebTransportGroundTruth {
  private baseUrl: string;
  private certHash: string;
  private transport: WebTransport | null = null;
  private reading = false;
  public onData: ((data: GroundTruthData) => void) | null = null;
  public onStateChange: ((state: ConnectionState) => void) | null = null;

  constructor(baseUrl: string, certHash: string) {
    this.baseUrl = baseUrl;
    this.certHash = certHash;
  }

  async connect(): Promise<boolean> {
    const url = `${this.baseUrl}/ground-truth`;
    const options = createTransportOptions(this.certHash);

    try {
      this.transport = new WebTransport(url, options);
      this.onStateChange?.('connecting');

      await this.transport.ready;
      this.onStateChange?.('connected');

      this.startReading();

      this.transport.closed.then(() => {
        this.onStateChange?.('disconnected');
      }).catch(e => {
        console.error('Ground-truth transport closed with error:', e);
        this.onStateChange?.('error');
      });

      return true;
    } catch (e) {
      console.error('Ground-truth connection failed:', e);
      this.onStateChange?.('error');
      throw e;
    }
  }

  private async startReading(): Promise<void> {
    if (!this.transport || this.reading) return;

    this.reading = true;
    const reader = this.transport.datagrams.readable.getReader();
    const decoder = new TextDecoder();

    try {
      while (this.reading) {
        const { value, done } = await reader.read();
        if (done) break;

        const message = decoder.decode(value);
        try {
          const data = JSON.parse(message) as GroundTruthData;
          this.onData?.(data);
        } catch (e) {
          console.error('Failed to parse ground-truth data:', e);
        }
      }
    } catch (e) {
      if (this.reading) {
        console.error('Ground-truth read error:', e);
      }
    } finally {
      reader.releaseLock();
      this.reading = false;
    }
  }

  close(): void {
    this.reading = false;
    if (this.transport) {
      this.transport.close();
      this.transport = null;
    }
  }
}

export class WebTransportConfig {
  private baseUrl: string;
  private certHash: string;
  private transport: WebTransport | null = null;

  constructor(baseUrl: string, certHash: string) {
    this.baseUrl = baseUrl;
    this.certHash = certHash;
  }

  /**
   * Send configuration to server and get current config back.
   */
  async sendConfig(config: Partial<BallConfig>): Promise<BallConfig> {
    const url = `${this.baseUrl}/config`;
    const options = createTransportOptions(this.certHash);

    try {
      this.transport = new WebTransport(url, options);
      await this.transport.ready;

      const stream = await this.transport.createBidirectionalStream();

      // Send config with 4-byte length prefix
      const encoder = new TextEncoder();
      const configBytes = encoder.encode(JSON.stringify(config));
      const lengthPrefix = new Uint8Array(4);
      new DataView(lengthPrefix.buffer).setUint32(0, configBytes.length, false);

      const writer = stream.writable.getWriter();
      await writer.write(lengthPrefix);
      await writer.write(configBytes);
      writer.releaseLock();

      // Read response (also length-prefixed)
      const reader = stream.readable.getReader();

      // Read 4-byte length prefix
      let headerBytes = new Uint8Array(0);
      while (headerBytes.length < 4) {
        const { value, done } = await reader.read();
        if (done) throw new Error('Stream closed before response length');
        const newHeader = new Uint8Array(headerBytes.length + value.length);
        newHeader.set(headerBytes);
        newHeader.set(value, headerBytes.length);
        headerBytes = newHeader;
      }
      const responseLength = new DataView(headerBytes.buffer).getUint32(0, false);

      // Read response body
      let responseBytes = headerBytes.slice(4);
      while (responseBytes.length < responseLength) {
        const { value, done } = await reader.read();
        if (done) throw new Error('Stream closed before complete response');
        const newResponse = new Uint8Array(responseBytes.length + value.length);
        newResponse.set(responseBytes);
        newResponse.set(value, responseBytes.length);
        responseBytes = newResponse;
      }
      reader.releaseLock();

      const decoder = new TextDecoder();
      const response = decoder.decode(responseBytes.slice(0, responseLength));
      return JSON.parse(response) as BallConfig;
    } finally {
      this.close();
    }
  }

  close(): void {
    if (this.transport) {
      this.transport.close();
      this.transport = null;
    }
  }
}
