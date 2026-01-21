/**
 * Error Calculator
 *
 * Calculates the error between detected and ground-truth ball positions.
 */

import type { Position, ErrorMetrics } from './types';

export function calculateError(
  detected: Position | null,
  groundTruth: Position | null
): ErrorMetrics | null {
  if (!detected || !groundTruth) {
    return null;
  }

  const dx = detected.x - groundTruth.x;
  const dy = detected.y - groundTruth.y;
  const distance = Math.sqrt(dx * dx + dy * dy);

  return {
    x: Math.abs(dx),
    y: Math.abs(dy),
    distance,
    dx,
    dy
  };
}
