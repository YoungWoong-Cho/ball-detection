import { useState, useRef, useCallback, useEffect } from 'react';
import type { ConnectionState, Position, Detection, ErrorMetrics, BallConfig } from '@/lib/types';
import { WebTransportSignaling, WebTransportGroundTruth, WebTransportConfig } from '@/lib/webtransport';
import { WebRTCClient } from '@/lib/webrtc';
import { BallDetector } from '@/lib/ball-detector';
import { calculateError } from '@/lib/error-calculator';

const MAX_HISTORY = 200;

interface BallTrackingState {
  signalingState: ConnectionState;
  webrtcState: ConnectionState;
  groundTruthState: ConnectionState;
  detected: Detection | null;
  groundTruth: Position | null;
  currentError: ErrorMetrics | null;
  errorHistory: ErrorMetrics[];
  avgError: number;
  detectionRate: number;
  isConnected: boolean;
}

export function useBallTracking() {
  const [state, setState] = useState<BallTrackingState>({
    signalingState: 'disconnected',
    webrtcState: 'disconnected',
    groundTruthState: 'disconnected',
    detected: null,
    groundTruth: null,
    currentError: null,
    errorHistory: [],
    avgError: 0,
    detectionRate: 0,
    isConnected: false,
  });

  const signalingRef = useRef<WebTransportSignaling | null>(null);
  const groundTruthRef = useRef<WebTransportGroundTruth | null>(null);
  const webrtcRef = useRef<WebRTCClient | null>(null);
  const detectorRef = useRef<BallDetector | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);

  const baseUrlRef = useRef<string>('');
  const certHashRef = useRef<string>('');

  const errorSumRef = useRef(0);
  const sampleCountRef = useRef(0);

  // Rate update interval
  useEffect(() => {
    if (!state.isConnected) return;

    const interval = setInterval(() => {
      if (detectorRef.current) {
        setState(prev => ({
          ...prev,
          detectionRate: detectorRef.current?.getDetectionRate() ?? 0
        }));
      }
    }, 500);

    return () => clearInterval(interval);
  }, [state.isConnected]);

  const connect = useCallback(async (certHash: string) => {
    if (!videoRef.current || !overlayRef.current) {
      throw new Error('Video elements not ready');
    }

    // Always connect to port 4433 (Python server) regardless of where frontend is served from
    const port = import.meta.env.DEV ? 4433 : (location.port || 4433);
    const baseUrl = `https://${location.hostname}:${port}`;

    // Store for later use (e.g., config requests)
    baseUrlRef.current = baseUrl;
    certHashRef.current = certHash;

    // Initialize components
    const signaling = new WebTransportSignaling(baseUrl, certHash);
    const groundTruth = new WebTransportGroundTruth(baseUrl, certHash);
    const webrtc = new WebRTCClient();
    const detector = new BallDetector(videoRef.current, overlayRef.current);

    signalingRef.current = signaling;
    groundTruthRef.current = groundTruth;
    webrtcRef.current = webrtc;
    detectorRef.current = detector;

    // Set up state change handlers
    signaling.onStateChange = (s) => setState(prev => ({ ...prev, signalingState: s }));
    groundTruth.onStateChange = (s) => setState(prev => ({ ...prev, groundTruthState: s }));
    webrtc.onStateChange = (s) => setState(prev => ({ ...prev, webrtcState: s }));

    // Set up data handlers
    groundTruth.onData = (data) => {
      setState(prev => {
        const newGroundTruth = { x: data.x, y: data.y };
        const newError = calculateError(prev.detected, newGroundTruth);

        if (newError) {
          errorSumRef.current += newError.distance;
          sampleCountRef.current++;

          const newHistory = [...prev.errorHistory, newError].slice(-MAX_HISTORY);
          const avgError = errorSumRef.current / sampleCountRef.current;

          return {
            ...prev,
            groundTruth: newGroundTruth,
            currentError: newError,
            errorHistory: newHistory,
            avgError,
          };
        }

        return { ...prev, groundTruth: newGroundTruth };
      });
    };

    detector.onDetection = (detected) => {
      setState(prev => {
        const newError = calculateError(detected, prev.groundTruth);

        if (newError && detected) {
          errorSumRef.current += newError.distance;
          sampleCountRef.current++;

          const newHistory = [...prev.errorHistory, newError].slice(-MAX_HISTORY);
          const avgError = errorSumRef.current / sampleCountRef.current;

          return {
            ...prev,
            detected,
            currentError: newError,
            errorHistory: newHistory,
            avgError,
          };
        }

        return { ...prev, detected };
      });
    };

    // Connect
    await signaling.connect();
    await webrtc.connect(videoRef.current!, signaling);
    await groundTruth.connect();

    // Start detection when video is ready
    const video = videoRef.current!;
    const startDetection = () => {
      console.log('Video loaded, starting detection');
      detector.start();
    };

    video.onloadeddata = startDetection;
    if (video.readyState >= 2) {
      startDetection();
    }

    setState(prev => ({ ...prev, isConnected: true }));
  }, []);

  const disconnect = useCallback(() => {
    detectorRef.current?.stop();
    webrtcRef.current?.close();
    groundTruthRef.current?.close();
    signalingRef.current?.close();

    signalingRef.current = null;
    groundTruthRef.current = null;
    webrtcRef.current = null;
    detectorRef.current = null;

    errorSumRef.current = 0;
    sampleCountRef.current = 0;

    setState({
      signalingState: 'disconnected',
      webrtcState: 'disconnected',
      groundTruthState: 'disconnected',
      detected: null,
      groundTruth: null,
      currentError: null,
      errorHistory: [],
      avgError: 0,
      detectionRate: 0,
      isConnected: false,
    });
  }, []);

  const setVideoRef = useCallback((el: HTMLVideoElement | null) => {
    videoRef.current = el;
  }, []);

  const setOverlayRef = useCallback((el: HTMLCanvasElement | null) => {
    overlayRef.current = el;
  }, []);

  const sendConfig = useCallback(async (config: Partial<BallConfig>): Promise<BallConfig | null> => {
    if (!baseUrlRef.current || !certHashRef.current) {
      console.error('Not connected');
      return null;
    }

    const configClient = new WebTransportConfig(baseUrlRef.current, certHashRef.current);
    try {
      return await configClient.sendConfig(config);
    } catch (e) {
      console.error('Failed to send config:', e);
      return null;
    }
  }, []);

  return {
    ...state,
    connect,
    disconnect,
    sendConfig,
    setVideoRef,
    setOverlayRef,
  };
}
