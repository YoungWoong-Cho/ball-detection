export type ConnectionState = 'disconnected' | 'connecting' | 'connected' | 'error';

export interface Position {
  x: number;
  y: number;
}

export interface Detection extends Position {
  radius: number;
}

export interface GroundTruthData extends Position {
  t: number;
}

export interface ErrorMetrics {
  x: number;
  y: number;
  distance: number;
  dx: number;
  dy: number;
}

export interface BallConfig {
  width: number;
  height: number;
  radius: number;
  speed: number;
  gravity: number;
  elasticity: number;
}
