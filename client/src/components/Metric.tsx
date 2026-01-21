interface MetricProps {
  label: string;
  value: string;
  description?: string;
}

export function Metric({ label, value, description }: MetricProps) {
  return (
    <div className="flex items-center justify-between py-2 border-b border-border last:border-0">
      <span className="text-sm text-card-foreground flex items-center gap-1.5">
        {label}
        {description && (
          <span className="relative group">
            <span className="inline-flex items-center justify-center w-4 h-4 rounded-full bg-secondary text-card-foreground text-xs cursor-help">
              ?
            </span>
            <span className="absolute left-1/2 -translate-x-1/2 bottom-full mb-2 px-2 py-1 text-xs bg-card text-foreground rounded shadow-lg whitespace-nowrap opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-10">
              {description}
            </span>
          </span>
        )}
      </span>
      <span className="text-sm">{value}</span>
    </div>
  );
}
