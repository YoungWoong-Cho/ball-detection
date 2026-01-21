/**
 * Ball Detector
 *
 * Detects the center of a ball in video frames using OpenCV.js.
 */

import type { Detection } from './types';

// OpenCV types
declare const cv: any;

export class BallDetector {
  private videoElement: HTMLVideoElement;
  private overlayCanvas: HTMLCanvasElement;
  private overlayCtx: CanvasRenderingContext2D;
  private captureCanvas: HTMLCanvasElement;
  private captureCtx: CanvasRenderingContext2D;

  private running = false;
  public onDetection: ((detected: Detection | null) => void) | null = null;

  // Statistics
  private detectionCount = 0;
  private frameCount = 0;

  // OpenCV matrices
  private src: any = null;
  private gray: any = null;
  private circles: any = null;
  private ksize: any = null;

  constructor(videoElement: HTMLVideoElement, overlayCanvas: HTMLCanvasElement) {
    this.videoElement = videoElement;
    this.overlayCanvas = overlayCanvas;
    this.overlayCtx = overlayCanvas.getContext('2d')!;

    this.captureCanvas = document.createElement('canvas');
    this.captureCtx = this.captureCanvas.getContext('2d', { willReadFrequently: true })!;
  }

  start(): void {
    if (typeof cv === 'undefined' || !cv.Mat) {
      console.warn('OpenCV.js not ready yet, waiting...');
      setTimeout(() => this.start(), 100);
      return;
    }

    this.running = true;
    this.initOpenCvMats();
    this.detectLoop();
  }

  stop(): void {
    this.running = false;
    this.releaseOpenCvMats();
  }

  private initOpenCvMats(): void {
    this.src = null;
    this.gray = null;
    this.circles = new cv.Mat();
    this.ksize = new cv.Size(9, 9);
  }

  private releaseOpenCvMats(): void {
    if (this.src) this.src.delete();
    if (this.gray) this.gray.delete();
    if (this.circles) this.circles.delete();
    this.src = null;
    this.gray = null;
    this.circles = null;
    this.ksize = null;
  }

  private detectLoop(): void {
    if (!this.running) return;

    if (this.videoElement.readyState >= 2 && !this.videoElement.paused) {
      this.processFrame();
    }

    requestAnimationFrame(() => this.detectLoop());
  }

  private processFrame(): void {
    const video = this.videoElement;
    const width = video.videoWidth;
    const height = video.videoHeight;

    if (width === 0 || height === 0) return;

    // Update canvas sizes if needed
    if (this.captureCanvas.width !== width || this.captureCanvas.height !== height) {
      this.captureCanvas.width = width;
      this.captureCanvas.height = height;
      this.overlayCanvas.width = width;
      this.overlayCanvas.height = height;

      this.releaseOpenCvMats();
      this.src = new cv.Mat(height, width, cv.CV_8UC4);
      this.gray = new cv.Mat(height, width, cv.CV_8UC1);
      this.circles = new cv.Mat();
      this.ksize = new cv.Size(9, 9);
    }

    // Capture frame
    this.captureCtx.drawImage(video, 0, 0);
    const imageData = this.captureCtx.getImageData(0, 0, width, height);

    // Convert to OpenCV format
    this.src.data.set(imageData.data);

    // Detect ball
    const detected = this.detectBall();

    this.frameCount++;

    // Draw overlay and notify
    this.drawOverlay(detected);
    this.onDetection?.(detected);
  }

  private detectBall(): Detection | null {
    try {
      cv.cvtColor(this.src, this.gray, cv.COLOR_RGBA2GRAY);
      cv.GaussianBlur(this.gray, this.gray, this.ksize, 2);

      cv.HoughCircles(
        this.gray,
        this.circles,
        cv.HOUGH_GRADIENT,
        1,    // dp
        50,   // minDist
        100,  // param1
        30,   // param2
        15,   // minRadius
        60    // maxRadius
      );

      if (this.circles.cols > 0) {
        const x = this.circles.data32F[0];
        const y = this.circles.data32F[1];
        const radius = this.circles.data32F[2];

        this.detectionCount++;
        return { x, y, radius };
      }

      return null;
    } catch (e) {
      console.error('Detection error:', e);
      return null;
    }
  }

  private drawOverlay(detected: Detection | null): void {
    const ctx = this.overlayCtx;
    const width = this.overlayCanvas.width;
    const height = this.overlayCanvas.height;

    ctx.clearRect(0, 0, width, height);

    if (detected) {
      // Draw detected circle
      ctx.beginPath();
      ctx.arc(detected.x, detected.y, detected.radius, 0, 2 * Math.PI);
      ctx.strokeStyle = '#00ff88';
      ctx.lineWidth = 2;
      ctx.stroke();

      // Draw center crosshair
      ctx.beginPath();
      ctx.moveTo(detected.x - 10, detected.y);
      ctx.lineTo(detected.x + 10, detected.y);
      ctx.moveTo(detected.x, detected.y - 10);
      ctx.lineTo(detected.x, detected.y + 10);
      ctx.strokeStyle = '#00ff88';
      ctx.lineWidth = 1;
      ctx.stroke();

      // Draw coordinates
      ctx.font = '12px monospace';
      ctx.fillStyle = '#00ff88';
      ctx.fillText(
        `(${Math.round(detected.x)}, ${Math.round(detected.y)})`,
        detected.x + detected.radius + 5,
        detected.y
      );
    }
  }

  getDetectionRate(): number {
    if (this.frameCount === 0) return 0;
    return (this.detectionCount / this.frameCount) * 100;
  }

  resetStats(): void {
    this.detectionCount = 0;
    this.frameCount = 0;
  }
}
