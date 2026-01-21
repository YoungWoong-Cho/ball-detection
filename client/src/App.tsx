import { useState } from 'react';
import { useBallTracking } from '@/hooks/useBallTracking';
import type { BallConfig } from '@/lib/types';
import { StatusDot } from '@/components/StatusDot';
import { Metric } from '@/components/Metric';
import { ErrorChart, ChartLegend } from '@/components/ErrorChart';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

const DEFAULT_CONFIG = {
  width: '1280',
  height: '720',
  radius: '30',
  speed: '360',
  gravity: '0',
  elasticity: '1',
};

function App() {
  const [certHash, setCertHash] = useState('');
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [configForm, setConfigForm] = useState(DEFAULT_CONFIG);
  const [configSending, setConfigSending] = useState(false);

  const {
    signalingState,
    webrtcState,
    groundTruthState,
    detected,
    groundTruth,
    currentError,
    errorHistory,
    avgError,
    detectionRate,
    isConnected,
    connect,
    disconnect,
    sendConfig,
    setVideoRef,
    setOverlayRef,
  } = useBallTracking();

  const handleConnect = async () => {
    if (!certHash.trim()) {
      setError('Please enter the certificate hash');
      return;
    }

    setConnecting(true);
    setError(null);

    try {
      await connect(certHash);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Connection failed');
      disconnect();
    } finally {
      setConnecting(false);
    }
  };

  const formatPos = (pos: { x: number; y: number } | null) => {
    if (!pos) return '-';
    return `(${Math.round(pos.x)}, ${Math.round(pos.y)})`;
  };

  const handleConfigChange = (key: keyof typeof configForm, value: string) => {
    setConfigForm(prev => ({ ...prev, [key]: value }));
  };

  const handleApplyConfig = async () => {
    const config: Partial<BallConfig> = {};
    const width = parseFloat(configForm.width);
    const height = parseFloat(configForm.height);
    const radius = parseFloat(configForm.radius);
    const speed = parseFloat(configForm.speed);
    const gravity = parseFloat(configForm.gravity);
    const elasticity = parseFloat(configForm.elasticity);

    if (!isNaN(width)) config.width = width;
    if (!isNaN(height)) config.height = height;
    if (!isNaN(radius)) config.radius = radius;
    if (!isNaN(speed)) config.speed = speed;
    if (!isNaN(gravity)) config.gravity = gravity;
    if (!isNaN(elasticity)) config.elasticity = elasticity;

    setConfigSending(true);
    try {
      const result = await sendConfig(config);
      if (result) {
        setConfigForm({
          width: String(result.width),
          height: String(result.height),
          radius: String(result.radius),
          speed: String(result.speed),
          gravity: String(result.gravity),
          elasticity: String(result.elasticity),
        });
      }
    } finally {
      setConfigSending(false);
    }
  };

  return (
    <div className="min-h-screen bg-background p-4 flex justify-center">
      <div className="w-full max-w-4xl space-y-6">
        {/* Connection */}
        <div className="flex items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-4">
            <span className="text-sm font-medium text-foreground">Connection</span>
            {!isConnected ? (
              <>
                <Input
                  type="text"
                  value={certHash}
                  onChange={(e) => setCertHash(e.target.value)}
                  placeholder="Certificate hash"
                  className="w-[300px]"
                />
                {error && <span className="text-sm text-red-400">{error}</span>}
              </>
            ) : (
              <>
                <span className="text-sm text-card-foreground font-mono truncate max-w-[200px]" title={certHash}>
                  {certHash}
                </span>
                <StatusDot state={signalingState} label="Signaling" />
                <StatusDot state={webrtcState} label="Video" />
                <StatusDot state={groundTruthState} label="Ground Truth" />
              </>
            )}
          </div>
          {!isConnected ? (
            <Button onClick={handleConnect} disabled={connecting}>
              {connecting ? 'Connecting...' : 'Connect'}
            </Button>
          ) : (
            <Button variant="secondary" onClick={disconnect}>
              Disconnect
            </Button>
          )}
        </div>

        {/* Dashboard */}
        <div className="w-full space-y-2">
          <h2 className="text-lg font-semibold text-foreground">Dashboard</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Detection Status */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Detection Status</CardTitle>
              </CardHeader>
              <CardContent>
                {isConnected ? (
                  <>
                    <Metric
                      label="Detected Position"
                      value={detected ? formatPos(detected) : 'Not detected'}
                    />
                    <Metric
                      label="Ground Truth"
                      value={formatPos(groundTruth)}
                    />
                    <Metric
                      label="Detection Rate"
                      value={`${detectionRate.toFixed(1)}%`}
                    />
                  </>
                ) : (
                  <p className="text-sm text-card-foreground text-center py-8">
                    Connect to view detection status
                  </p>
                )}
              </CardContent>
            </Card>

            {/* Error Analysis */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>Error Analysis</CardTitle>
              </CardHeader>
              <CardContent>
                {isConnected ? (
                  <>
                    <Metric
                      label="Current Error"
                      value={currentError ? `${currentError.distance.toFixed(3)} px` : '-'}
                      description="Euclidean distance between detected and ground-truth position"
                    />
                    <Metric
                      label="Average Error"
                      value={avgError > 0 ? `${avgError.toFixed(3)} px` : '-'}
                      description="Mean error across all measurements since connection"
                    />
                    <ErrorChart history={errorHistory} maxLength={200} />
                    <ChartLegend />
                  </>
                ) : (
                  <p className="text-sm text-card-foreground text-center py-8">
                    Connect to view error analysis
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        </div>

        {/* Configure */}
        <div className="w-full space-y-2">
          <h2 className="text-lg font-semibold text-foreground">Configure</h2>
          <Card>
            <CardContent>
              {isConnected ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Width (px)</label>
                      <Input
                        type="text"
                        inputMode="numeric"
                        value={configForm.width}
                        onChange={(e) => handleConfigChange('width', e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Height (px)</label>
                      <Input
                        type="text"
                        inputMode="numeric"
                        value={configForm.height}
                        onChange={(e) => handleConfigChange('height', e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Radius (px)</label>
                      <Input
                        type="text"
                        inputMode="numeric"
                        value={configForm.radius}
                        onChange={(e) => handleConfigChange('radius', e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Speed (px/s)</label>
                      <Input
                        type="text"
                        inputMode="numeric"
                        value={configForm.speed}
                        onChange={(e) => handleConfigChange('speed', e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Gravity (px/s²)</label>
                      <Input
                        type="text"
                        inputMode="numeric"
                        value={configForm.gravity}
                        onChange={(e) => handleConfigChange('gravity', e.target.value)}
                      />
                    </div>
                    <div className="space-y-1">
                      <label className="text-sm text-card-foreground">Elasticity (0-1)</label>
                      <Input
                        type="text"
                        inputMode="decimal"
                        value={configForm.elasticity}
                        onChange={(e) => handleConfigChange('elasticity', e.target.value)}
                      />
                    </div>
                  </div>
                  <Button onClick={handleApplyConfig} disabled={configSending}>
                    {configSending ? 'Applying...' : 'Apply'}
                  </Button>
                </div>
              ) : (
                <p className="text-sm text-card-foreground text-center py-8">
                  Connect to configure ball physics
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <div className="w-full max-w-4xl space-y-2">
          <h2 className="text-lg font-semibold text-foreground">Preview</h2>
          <div className="relative w-full aspect-video bg-black rounded-lg overflow-hidden border border-border">
            <video ref={setVideoRef} autoPlay playsInline muted className="absolute inset-0 w-full h-full object-contain" />
            <canvas ref={setOverlayRef} className="absolute inset-0 w-full h-full" />
          </div>
        </div>

        <div className="w-full space-y-2">
          <h2 className="text-lg font-semibold text-foreground">How does the detection work?</h2>
          <p className="text-sm text-card-foreground">
            Ball detection uses OpenCV.js Hough Circle Transform.
          </p>
          <p className="text-sm text-card-foreground">
            Error is calculated as the Euclidean distance between detected and ground-truth coordinates.
          </p>
        </div>
      </div>
    </div>
  );
}

export default App;
