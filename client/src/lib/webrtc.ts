/**
 * WebRTC Client
 *
 * Handles WebRTC peer connection for receiving video stream.
 */

import type { ConnectionState } from './types';
import { WebTransportSignaling } from './webtransport';

export class WebRTCClient {
  private peerConnection: RTCPeerConnection | null = null;
  private videoElement: HTMLVideoElement | null = null;
  public onStateChange: ((state: ConnectionState) => void) | null = null;
  public onTrack: ((track: MediaStreamTrack) => void) | null = null;

  async connect(
    videoElement: HTMLVideoElement,
    signaling: WebTransportSignaling
  ): Promise<boolean> {
    this.videoElement = videoElement;
    this.onStateChange?.('connecting');

    try {
      const config: RTCConfiguration = {
        iceServers: [{ urls: 'stun:stun.l.google.com:19302' }]
      };
      this.peerConnection = new RTCPeerConnection(config);

      this.setupEventHandlers();

      // Add transceiver for receiving video
      this.peerConnection.addTransceiver('video', { direction: 'recvonly' });

      // Create offer
      const offer = await this.peerConnection.createOffer();
      await this.peerConnection.setLocalDescription(offer);

      // Exchange SDP via WebTransport
      const answerSdp = await signaling.exchangeSdp(offer.sdp!);

      if (!answerSdp) {
        throw new Error('No SDP answer received');
      }

      // Set remote description
      const answer = new RTCSessionDescription({
        type: 'answer',
        sdp: answerSdp
      });
      await this.peerConnection.setRemoteDescription(answer);

      return true;
    } catch (e) {
      console.error('WebRTC connection failed:', e);
      this.onStateChange?.('error');
      throw e;
    }
  }

  private setupEventHandlers(): void {
    if (!this.peerConnection) return;

    this.peerConnection.ontrack = (event) => {
      console.log('Received track:', event.track.kind);
      if (event.track.kind === 'video' && this.videoElement) {
        this.videoElement.srcObject = event.streams[0];
        this.onStateChange?.('connected');
        this.onTrack?.(event.track);
      }
    };

    this.peerConnection.onconnectionstatechange = () => {
      const state = this.peerConnection?.connectionState;
      console.log('WebRTC connection state:', state);

      switch (state) {
        case 'connected':
          this.onStateChange?.('connected');
          break;
        case 'disconnected':
        case 'failed':
        case 'closed':
          this.onStateChange?.('disconnected');
          break;
      }
    };

    this.peerConnection.oniceconnectionstatechange = () => {
      console.log('ICE connection state:', this.peerConnection?.iceConnectionState);
    };

    this.peerConnection.onicecandidate = (event) => {
      if (event.candidate) {
        console.log('ICE candidate:', event.candidate.candidate.substring(0, 50) + '...');
      }
    };
  }

  close(): void {
    if (this.peerConnection) {
      this.peerConnection.close();
      this.peerConnection = null;
    }
    if (this.videoElement) {
      this.videoElement.srcObject = null;
    }
    this.onStateChange?.('disconnected');
  }
}
