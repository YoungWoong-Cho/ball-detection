import { useRef, useEffect } from 'react';
import type { ErrorMetrics } from '@/lib/types';

interface ErrorChartProps {
  history: ErrorMetrics[];
  maxLength: number;
}

export function ErrorChart({ history, maxLength }: ErrorChartProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Resize canvas to container
    const container = canvas.parentElement;
    if (container) {
      canvas.width = container.clientWidth;
      canvas.height = container.clientHeight;
    }

    const width = canvas.width;
    const height = canvas.height;

    // Clear with background color
    ctx.fillStyle = 'hsl(222.2 84% 4.9%)';
    ctx.fillRect(0, 0, width, height);

    if (history.length < 2) return;

    // Find max for scaling (minimum 20px)
    const maxVal = Math.max(20, ...history.map(e => e.distance));

    // Draw grid lines
    ctx.strokeStyle = 'hsl(217.2 32.6% 17.5%)';
    ctx.lineWidth = 1;
    for (let i = 1; i < 4; i++) {
      const y = (height / 4) * i;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }

    // Calculate x step
    const step = width / (maxLength - 1);
    const startX = width - (history.length - 1) * step;

    // Draw lines
    const drawLine = (values: number[], color: string) => {
      ctx.beginPath();
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.5;

      values.forEach((val, i) => {
        const x = startX + i * step;
        const y = height - (val / maxVal) * (height - 10) - 5;

        if (i === 0) {
          ctx.moveTo(x, y);
        } else {
          ctx.lineTo(x, y);
        }
      });

      ctx.stroke();
    };

    drawLine(history.map(e => e.x), '#22c55e');      // X error - green
    drawLine(history.map(e => e.y), '#ef4444');      // Y error - red
    drawLine(history.map(e => e.distance), '#3b82f6'); // Distance - blue
  }, [history, maxLength]);

  return (
    <div className="relative h-32 w-full mt-4 rounded-md overflow-hidden border border-border">
      <canvas ref={canvasRef} className="absolute inset-0 w-full h-full" />
    </div>
  );
}

export function ChartLegend() {
  return (
    <div className="flex items-center justify-center gap-4 mt-2 text-xs text-muted-foreground">
      <div className="flex items-center gap-1.5">
        <div className="w-3 h-0.5 bg-green-500 rounded" />
        <span>X Error</span>
      </div>
      <div className="flex items-center gap-1.5">
        <div className="w-3 h-0.5 bg-red-500 rounded" />
        <span>Y Error</span>
      </div>
      <div className="flex items-center gap-1.5">
        <div className="w-3 h-0.5 bg-blue-500 rounded" />
        <span>Distance</span>
      </div>
    </div>
  );
}
