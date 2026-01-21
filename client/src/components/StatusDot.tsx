import type { ConnectionState } from '@/lib/types';
import { cn } from '@/lib/utils';

interface StatusDotProps {
  state: ConnectionState;
  label: string;
}

const stateColors: Record<ConnectionState, string> = {
  disconnected: 'bg-muted-foreground',
  connecting: 'bg-yellow-400',
  connected: 'bg-green-400',
  error: 'bg-red-400',
};

export function StatusDot({ state, label }: StatusDotProps) {
  return (
    <div className="flex items-center gap-2 py-1">
      <span
        className={cn(
          'h-2.5 w-2.5 rounded-full',
          stateColors[state]
        )}
      />
      <span className="text-sm text-muted-foreground">{label}</span>
    </div>
  );
}
