import React, { useEffect, useRef } from 'react';
import { Camera, CameraOff, AlertCircle, Eye, Activity, Clock, ShieldAlert } from 'lucide-react';
import { BlinkTelemetry } from '../types';

interface WebcamFeedProps {
  isCameraActive: boolean;
  cameraError: string | null;
  telemetry: BlinkTelemetry;
  mediaStream: MediaStream | null;
  onStartCamera: () => void;
  onStopCamera: () => void;
  earThreshold: number;
  isStandby?: boolean;
}

export const WebcamFeed: React.FC<WebcamFeedProps> = ({
  isCameraActive,
  cameraError,
  telemetry,
  mediaStream,
  onStartCamera,
  onStopCamera,
  earThreshold,
  isStandby = false
}) => {
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);

  // Attach shared live MediaStream to preview video whenever tab/camera updates
  useEffect(() => {
    const vid = previewVideoRef.current;
    if (!vid) return;
    if (isCameraActive && mediaStream) {
      if (vid.srcObject !== mediaStream) {
        vid.srcObject = mediaStream;
      }
      vid.play().catch(() => {});
    } else {
      vid.srcObject = null;
    }
  }, [isCameraActive, mediaStream]);

  // Draw connected eye-contour polygons and landmark points on top of webcam feed
  useEffect(() => {
    const canvas = overlayCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (telemetry.landmarks_preview && telemetry.landmarks_preview.length >= 12) {
      const leftEye = telemetry.landmarks_preview.slice(0, 6);
      const rightEye = telemetry.landmarks_preview.slice(6, 12);

      [leftEye, rightEye].forEach(eye => {
        ctx.beginPath();
        eye.forEach(([x, y], i) => {
          const px = x * canvas.width;
          const py = y * canvas.height;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.fillStyle = 'rgba(14, 165, 233, 0.25)';
        ctx.fill();
        ctx.strokeStyle = '#38bdf8';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        ctx.fillStyle = '#0ea5e9';
        eye.forEach(([x, y]) => {
          ctx.beginPath();
          ctx.arc(x * canvas.width, y * canvas.height, 2, 0, 2 * Math.PI);
          ctx.fill();
        });
      });
    } else if (telemetry.landmarks_preview && telemetry.landmarks_preview.length > 0) {
      ctx.fillStyle = '#0ea5e9';
      telemetry.landmarks_preview.forEach(([x, y]) => {
        ctx.beginPath();
        ctx.arc(x * canvas.width, y * canvas.height, 2, 0, 2 * Math.PI);
        ctx.fill();
      });
    }
  }, [telemetry.landmarks_preview]);

  const activeThreshold = telemetry.adaptive_threshold ?? earThreshold;
  const earPercent = Math.min(100, Math.max(0, (telemetry.avg_ear / 0.40) * 100));
  const thresholdPercent = Math.min(100, Math.max(0, (activeThreshold / 0.40) * 100));
  const closureMs = telemetry.current_closure_ms || 0;
  const maxGaugeMs = 3200;
  const closurePercent = Math.min(100, Math.max(0, (closureMs / maxGaugeMs) * 100));
  const confidencePct = Math.round((telemetry.blink_confidence ?? 0) * 100);
  const earBaseline = telemetry.ear_baseline ?? 0.30;

  const motionLevel = Math.min(100, Math.max(0, telemetry.motion_level || 0));
  const motionStatus = telemetry.motion_status || 'Calm';
  const isCriticalMotion = motionStatus === 'UNCONSCIOUS MOVEMENT' || telemetry.unconscious_movement_alert;

  let eyeStatusColor = 'bg-slate-100 text-slate-700';
  if (telemetry.eye_status === 'Eyes Open') {
    eyeStatusColor = 'bg-emerald-100 text-emerald-800 border-emerald-300';
  } else if (telemetry.eye_status === 'Eyes Closed') {
    eyeStatusColor = 'bg-amber-100 text-amber-800 border-amber-300 animate-pulse';
  } else if (telemetry.eye_status === 'Blink Detected') {
    eyeStatusColor = 'bg-brand-100 text-brand-800 border-brand-300 font-bold';
  }

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-3.5 flex flex-col space-y-2.5">
      {/* Header Bar */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center space-x-2 min-w-0">
          <Camera className="w-4 h-4 text-slate-700 flex-shrink-0" />
          <h2 className="font-bold text-xs text-slate-800 truncate">Webcam Eye & Motion Monitor</h2>
        </div>
        <div className="flex items-center space-x-1.5 flex-shrink-0">
          <span className={`text-[11px] px-2 py-0.5 rounded-full font-semibold border ${eyeStatusColor}`}>
            {telemetry.eye_status}
          </span>
          <button
            onClick={isCameraActive ? onStopCamera : onStartCamera}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold flex items-center space-x-1 transition shadow-sm ${
              isCameraActive
                ? 'bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100'
                : 'bg-brand-600 text-white hover:bg-brand-700'
            }`}
          >
            {isCameraActive ? (
              <>
                <CameraOff className="w-3 h-3 mr-0.5" />
                <span>Stop</span>
              </>
            ) : (
              <>
                <Camera className="w-3 h-3 mr-0.5" />
                <span>Start</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Video Viewport Area */}
      <div className="relative h-44 bg-slate-900 rounded-xl overflow-hidden flex items-center justify-center border border-slate-800 shadow-inner">
        <video
          ref={previewVideoRef}
          playsInline
          muted
          className={`w-full h-full object-cover transform -scale-x-100 ${isCameraActive ? 'block' : 'hidden'}`}
        />

        {isCameraActive && (
          <canvas
            ref={overlayCanvasRef}
            width={320}
            height={240}
            className="absolute inset-0 w-full h-full pointer-events-none transform -scale-x-100"
          />
        )}

        {!isCameraActive && (
          <div className="text-center p-6 space-y-2">
            <div className="w-12 h-12 rounded-full bg-slate-800 flex items-center justify-center mx-auto text-slate-400">
              <CameraOff className="w-6 h-6" />
            </div>
            <p className="text-sm font-medium text-slate-300">Webcam Inactive</p>
            <p className="text-xs text-slate-400 max-w-xs">
              Click &quot;Start&quot; to begin eye-blink & involuntary movement detection, or use Manual Simulation below.
            </p>
          </div>
        )}

        {/* Standby Overlay Indicator */}
        {isCameraActive && (isStandby || telemetry.standby_mode) && (
          <div className="absolute top-2 left-2 bg-amber-500/90 text-white text-[10px] font-extrabold px-2.5 py-1 rounded-md shadow flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-white animate-ping" />
            <span>STANDBY: DOUBLE-BLINK TO START</span>
          </div>
        )}

        {/* Diagnostic Badge */}
        {isCameraActive && (
          <div className="absolute bottom-2 left-2 bg-slate-950/75 backdrop-blur-sm text-[11px] text-white px-2.5 py-1 rounded-md border border-slate-700/60 font-mono space-x-2">
            <span>Face: {telemetry.face_detected ? 'Locked' : 'Searching...'}</span>
            <span>•</span>
            <span>EAR: {telemetry.avg_ear.toFixed(3)}</span>
          </div>
        )}

        {/* Blink Counter */}
        {isCameraActive && (
          <div className="absolute top-2 right-2 bg-slate-950/75 backdrop-blur-sm text-xs text-white px-2.5 py-1 rounded-md border border-slate-700/60 font-semibold flex items-center space-x-1">
            <Eye className="w-3.5 h-3.5 text-brand-400" />
            <span>Blinks: {telemetry.blink_count}</span>
          </div>
        )}
      </div>

      {/* Camera Error Message */}
      {cameraError && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-start space-x-2 text-xs text-amber-800">
          <AlertCircle className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-semibold">Camera Access Notice</p>
            <p>{cameraError}</p>
          </div>
        </div>
      )}

      {/* EAR Live Meter */}
      <div className="space-y-1.5 pt-1">
        <div className="flex justify-between items-center text-xs">
          <span className="font-semibold text-slate-700 flex items-center gap-1">
            <Activity className="w-3.5 h-3.5 text-brand-600" />
            3D Modified EAR &amp; Adaptive Baseline
          </span>
          <span className="font-mono text-slate-600">
            {telemetry.avg_ear.toFixed(3)} <span className="text-slate-400">(Adap: {activeThreshold.toFixed(2)})</span>
          </span>
        </div>

        <div className="relative w-full h-2.5 bg-slate-200 rounded-full overflow-hidden">
          <div
            className={`h-full transition-all duration-75 ${
              telemetry.avg_ear < activeThreshold ? 'bg-amber-500' : 'bg-emerald-500'
            }`}
            style={{ width: `${earPercent}%` }}
          />
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-red-600 z-10"
            style={{ left: `${thresholdPercent}%` }}
            title={`Adaptive Threshold: ${activeThreshold}`}
          />
        </div>

        <div className="flex justify-between items-center text-[10px] text-slate-500 font-mono">
          <span>Open Baseline: {earBaseline.toFixed(2)}</span>
          <span className="text-brand-700 font-semibold">1€ Filtered • Closure Conf: {confidencePct}%</span>
        </div>
      </div>

      {/* Eye Closure Hold Timer (Short / Medium / Long 3s) */}
      <div className="space-y-1.5 pt-2 border-t border-slate-100">
        <div className="flex justify-between items-center text-xs">
          <span className="font-semibold text-slate-700 flex items-center gap-1">
            <Clock className="w-3.5 h-3.5 text-brand-600" />
            Eye Closure Hold Timer
          </span>
          <span className="font-mono text-xs font-bold text-slate-700">
            {closureMs.toFixed(0)} ms
            {closureMs >= 150 && closureMs <= 650 && (
              <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-sky-100 text-sky-800 font-semibold">SHORT → NEXT</span>
            )}
            {closureMs > 650 && closureMs <= 2200 && (
              <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold">MEDIUM → SELECT</span>
            )}
            {closureMs >= 3000 && (
              <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 font-semibold">LONG (3s) → CANCEL</span>
            )}
          </span>
        </div>

        <div className="relative w-full h-3 bg-slate-100 rounded-full overflow-hidden border border-slate-200">
          <div className="absolute inset-0 flex pointer-events-none opacity-45">
            <div style={{ width: `${(150 / maxGaugeMs) * 100}%` }} className="bg-slate-200" />
            <div style={{ width: `${((650 - 150) / maxGaugeMs) * 100}%` }} className="bg-sky-200" title="Short Blink: Next Item (150-650ms)" />
            <div style={{ width: `${((2200 - 650) / maxGaugeMs) * 100}%` }} className="bg-emerald-200" title="Medium Blink: Select (650-2200ms)" />
            <div style={{ width: `${((3000 - 2200) / maxGaugeMs) * 100}%` }} className="bg-slate-200" title="Buffer before 3s Cancel" />
            <div style={{ width: `${((maxGaugeMs - 3000) / maxGaugeMs) * 100}%` }} className="bg-rose-200" title="Long Blink (3s): Go Back / Cancel" />
          </div>

          <div
            className={`h-full transition-all duration-75 relative z-10 ${
              closureMs < 150
                ? 'bg-slate-400'
                : closureMs <= 650
                ? 'bg-sky-500'
                : closureMs <= 2200
                ? 'bg-emerald-500'
                : closureMs < 3000
                ? 'bg-amber-500'
                : 'bg-rose-500'
            }`}
            style={{ width: `${closurePercent}%` }}
          />
        </div>

        <div className="grid grid-cols-3 text-[9px] text-slate-500 font-mono text-center">
          <span className="text-sky-700 font-semibold">Short: Next</span>
          <span className="text-emerald-700 font-semibold">Medium: Select</span>
          <span className="text-rose-700 font-semibold">Long (3s): Cancel</span>
        </div>
      </div>

      {/* Patient Involuntary / Unconscious Movement Safety Monitor */}
      <div className={`space-y-1.5 pt-2 border-t border-slate-100 rounded-xl p-2.5 ${
        isCriticalMotion ? 'bg-red-50 border border-red-300 animate-pulse' : 'bg-slate-50'
      }`}>
        <div className="flex justify-between items-center text-xs">
          <span className="font-semibold text-slate-700 flex items-center gap-1.5">
            <ShieldAlert className={`w-3.5 h-3.5 ${isCriticalMotion ? 'text-red-600' : 'text-emerald-600'}`} />
            Unconscious Motion Monitor
          </span>
          <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase ${
            isCriticalMotion
              ? 'bg-red-600 text-white'
              : motionStatus === 'Active Movement'
              ? 'bg-amber-100 text-amber-800'
              : 'bg-emerald-100 text-emerald-700'
          }`}>
            {motionStatus}
          </span>
        </div>
        <div className="relative w-full h-2 bg-slate-200 rounded-full overflow-hidden">
          <div
            className={`h-full transition-all duration-150 ${
              isCriticalMotion ? 'bg-red-600' : motionLevel >= 24 ? 'bg-amber-500' : 'bg-emerald-500'
            }`}
            style={{ width: `${motionLevel}%` }}
          />
        </div>
        <div className="flex justify-between text-[10px] text-slate-400">
          <span>Motion Level: {motionLevel.toFixed(0)}%</span>
          <span>Auto Caregiver Alert on Sustained Agitation</span>
        </div>
      </div>
    </div>
  );
};
