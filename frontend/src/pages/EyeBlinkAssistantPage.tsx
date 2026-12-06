import React, { useEffect, useState } from 'react';
import {
  Droplets,
  Utensils,
  AlertCircle,
  Bath,
  HelpCircle,
  AlertTriangle,
  Sliders,
  Sparkles,
  Keyboard,
  Power,
  ShieldAlert,
  BellRing,
  Moon
} from 'lucide-react';
import { MenuState, BlinkTelemetry } from '../types';
import { WebcamFeed } from '../components/WebcamFeed';
import { CalibrationModal } from '../components/CalibrationModal';
import { api } from '../services/api';

interface EyeBlinkAssistantPageProps {
  telemetry: BlinkTelemetry;
  isCameraActive: boolean;
  cameraError: string | null;
  mediaStream: MediaStream | null;
  isStandby: boolean;
  onStartCamera: (standby?: boolean) => void;
  onStopCamera: () => void;
  onSetStandbyMode: (standby: boolean) => void;
  onSimulateGesture: (gesture: string) => void;
  menuState: MenuState | null;
  onMenuStateChange: (state: MenuState) => void;
  earThreshold: number;
  onEarThresholdChange: (newThreshold: number) => void;
  unconsciousAlertVisible: boolean;
  onDismissUnconsciousAlert: () => void;
  onNavigateTab: (tab: string) => void;
}

const ICON_MAP: Record<string, any> = {
  water: Droplets,
  food: Utensils,
  pain: AlertCircle,
  washroom: Bath,
  help: HelpCircle,
  emergency: AlertTriangle,
};

const CATEGORY_BADGE: Record<string, string> = {
  NEEDS: 'bg-sky-50 text-sky-700 border-sky-200',
  EMERGENCY: 'bg-red-100 text-red-700 border-red-200',
};

export const EyeBlinkAssistantPage: React.FC<EyeBlinkAssistantPageProps> = ({
  telemetry,
  isCameraActive,
  cameraError,
  mediaStream,
  isStandby,
  onStartCamera,
  onStopCamera,
  onSetStandbyMode,
  onSimulateGesture,
  menuState,
  onMenuStateChange,
  earThreshold,
  onEarThresholdChange,
  unconsciousAlertVisible,
  onDismissUnconsciousAlert,
  onNavigateTab,
}) => {
  const [isCalibrationOpen, setIsCalibrationOpen] = useState(false);

  useEffect(() => {
    if (!menuState) {
      api.getMenu().then(onMenuStateChange).catch(console.error);
    }
  }, [menuState, onMenuStateChange]);

  const activeIdx = menuState?.active_index ?? 0;
  const flatItems = menuState?.flat_items || [];

  // Keyboard shortcuts matching the 3 blink actions (Space/ArrowRight = Next, Enter = Select, Esc = Cancel 3s, W = Double-Blink Start)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

      if (e.key === 'ArrowRight' || e.key === ' ') {
        e.preventDefault();
        onSimulateGesture('NEXT');
      } else if (e.key === 'Enter') {
        e.preventDefault();
        onSimulateGesture('SELECT');
      } else if (e.key === 'Escape' || e.key === 'Backspace') {
        e.preventDefault();
        onSimulateGesture('CANCEL');
      } else if (e.key.toLowerCase() === 'w') {
        e.preventDefault();
        onSimulateGesture('START_ASSISTANT');
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onSimulateGesture]);

  const currentItem = menuState?.current_item;
  const pendingConfirm = menuState?.pending_confirmation;

  return (
    <div className="p-4 max-w-[1440px] mx-auto space-y-3">
      {/* Compact Top Control Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-white px-4 py-2.5 rounded-2xl border border-slate-200 shadow-sm">
        <div className="flex items-center gap-2.5 flex-wrap">
          <h1 className="text-base font-bold text-slate-800">
            Patient Eye-Blink Control Menu
          </h1>
          <span className={`text-[11px] px-2.5 py-0.5 rounded-full font-semibold border ${
            isStandby
              ? 'bg-amber-50 text-amber-700 border-amber-200'
              : 'bg-emerald-50 text-emerald-700 border-emerald-200'
          }`}>
            {isStandby ? 'Standby (Double-Blink to Start)' : 'Eye-Blink Active — Core Prototype'}
          </span>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => onSetStandbyMode(!isStandby)}
            className={`flex items-center space-x-1 px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${
              isStandby
                ? 'bg-emerald-600 text-white border-emerald-600 hover:bg-emerald-700'
                : 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100'
            }`}
          >
            {isStandby ? <Power className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            <span>{isStandby ? 'Wake Now' : 'Standby'}</span>
          </button>

          <button
            onClick={() => setIsCalibrationOpen(true)}
            className="flex items-center space-x-1 px-3 py-1.5 rounded-xl text-xs font-semibold bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-200 transition"
          >
            <Sliders className="w-3.5 h-3.5 text-brand-600" />
            <span>Calibrate</span>
          </button>
        </div>
      </div>

      {/* Patient Self-Start Standby Banner */}
      {isStandby && (
        <div className="bg-gradient-to-r from-amber-500 to-orange-500 text-white rounded-xl px-4 py-2.5 shadow flex flex-wrap items-center justify-between gap-2 border border-amber-400">
          <div className="flex items-center space-x-2.5">
            <Sparkles className="w-5 h-5 text-white flex-shrink-0" />
            <p className="text-xs">
              <strong>Standby Mode:</strong> Perform a <strong>Double Blink (2 quick blinks within 1.5s)</strong> to start controlling the menu on your own.
            </p>
          </div>
          <button
            onClick={() => onSimulateGesture('START_ASSISTANT')}
            className="bg-white text-amber-800 px-3 py-1.5 rounded-lg font-bold text-xs hover:bg-amber-50 transition shadow flex items-center gap-1 flex-shrink-0"
          >
            <Power className="w-3.5 h-3.5" />
            <span>Simulate Double-Blink Start (W)</span>
          </button>
        </div>
      )}

      {/* Unconscious / Involuntary Movement Emergency Alert Banner */}
      {unconsciousAlertVisible && (
        <div className="bg-red-700 text-white rounded-xl px-4 py-2.5 border-2 border-red-400 shadow-lg flex flex-wrap items-center justify-between gap-2 animate-pulse">
          <div className="flex items-center space-x-2.5">
            <ShieldAlert className="w-6 h-6 text-white flex-shrink-0" />
            <div className="text-xs">
              <strong className="uppercase tracking-wide block">Caregiver Emergency Alert Dispatched!</strong>
              <span>Unconscious or involuntary patient movement detected via safety camera.</span>
            </div>
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            <button
              onClick={() => onNavigateTab('caregiver')}
              className="bg-white text-red-700 px-3 py-1.5 rounded-lg font-bold text-xs hover:bg-red-50 transition flex items-center gap-1"
            >
              <BellRing className="w-3.5 h-3.5" />
              <span>Caregiver Station</span>
            </button>
            <button
              onClick={onDismissUnconsciousAlert}
              className="bg-red-900 text-white px-2.5 py-1.5 rounded-lg font-bold text-xs hover:bg-red-950 transition"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Emergency Confirmation Banner if pending */}
      {pendingConfirm && (
        <div className="bg-red-600 text-white rounded-xl px-4 py-2.5 border-2 border-red-700 shadow-lg flex flex-wrap items-center justify-between gap-2 animate-emergency-flash">
          <div className="flex items-center space-x-2.5">
            <AlertTriangle className="w-6 h-6 text-white animate-bounce" />
            <div className="text-xs">
              <strong className="uppercase tracking-wide block">Confirm Emergency Assistance</strong>
              <span>{pendingConfirm.prompt}</span>
            </div>
          </div>
          <div className="flex items-center space-x-2">
            <button
              onClick={() => onSimulateGesture('SELECT')}
              className="bg-white text-red-700 px-3 py-1.5 rounded-lg font-bold text-xs hover:bg-red-50 transition"
            >
              Confirm Emergency (Medium Blink)
            </button>
            <button
              onClick={() => onSimulateGesture('CANCEL')}
              className="bg-red-800 text-white px-3 py-1.5 rounded-lg font-bold text-xs hover:bg-red-900 transition"
            >
              Cancel (Long Blink 3s)
            </button>
          </div>
        </div>
      )}

      {/* Main Single-Screen Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        {/* Left 2 Columns: All 6 Core Menu Items Visible Together on One Page */}
        <div className="lg:col-span-2 space-y-3">
          {/* Clean Focused Option Banner */}
          <div className="bg-gradient-to-r from-slate-900 to-slate-800 text-white px-4 py-3.5 rounded-2xl shadow border border-slate-700 flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-lg bg-brand-500/20 text-brand-300 border border-brand-500/30">
                #{activeIdx + 1}/{flatItems.length}
              </span>
              <div className="min-w-0">
                <span className="text-[10px] uppercase tracking-wider text-brand-400 font-semibold block leading-none">
                  Current Highlighted Option ({currentItem?.category})
                </span>
                <h2 className="text-xl font-black text-white truncate">
                  {currentItem ? currentItem.label : 'Loading Menu...'}
                </h2>
              </div>
            </div>

            <div className="flex items-center space-x-2 bg-slate-800/80 px-3 py-1.5 rounded-xl border border-slate-700 flex-shrink-0">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping inline-block" />
              <span className="text-[11px] font-mono font-bold text-emerald-300">BLINK CONTROLLED</span>
            </div>
          </div>

          {/* All 6 Core Needs & Emergency Options */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            {flatItems.map((item, idx) => {
              const isSelected = activeIdx === idx;
              const Icon = ICON_MAP[item.id] || HelpCircle;
              const isEmergency = item.is_emergency;
              const badgeCls = CATEGORY_BADGE[item.category.toUpperCase()] || 'bg-slate-100 text-slate-600 border-slate-200';

              let cardStyle = 'bg-white border-slate-200 hover:border-slate-300 text-slate-800';
              if (isSelected) {
                cardStyle = isEmergency
                  ? 'bg-red-50 border-red-500 shadow-lg ring-4 ring-red-400/30 text-red-950 scale-[1.02]'
                  : 'bg-brand-50 border-brand-500 shadow-lg ring-4 ring-brand-400/30 text-brand-950 scale-[1.02]';
              } else if (isEmergency) {
                cardStyle = 'bg-red-50/40 border-red-200 hover:border-red-300 text-red-900';
              }

              return (
                <div
                  key={item.id}
                  onClick={() => {
                    if (isSelected) {
                      onSimulateGesture('SELECT');
                    } else {
                      onSimulateGesture(`SET_INDEX:${idx}`);
                    }
                  }}
                  className={`p-5 rounded-2xl border-2 transition-all cursor-pointer flex items-center space-x-4 ${cardStyle}`}
                >
                  <div
                    className={`w-14 h-14 rounded-xl flex items-center justify-center flex-shrink-0 transition ${
                      isSelected
                        ? isEmergency
                          ? 'bg-red-600 text-white'
                          : 'bg-brand-600 text-white'
                        : isEmergency
                        ? 'bg-red-100 text-red-600'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    <Icon className="w-7 h-7" />
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-1">
                      <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded border ${badgeCls}`}>
                        {item.category}
                      </span>
                      <span className="text-xs font-mono text-slate-400">#{idx + 1}</span>
                    </div>
                    <p className="font-bold text-base truncate mt-1.5">
                      {item.label}
                    </p>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {isSelected ? 'Medium blink to select' : 'Short blink to reach'}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Blink Interaction Legend Matching Slide Control Logic */}
          <div className="bg-slate-50 rounded-xl px-4 py-3 border border-slate-200 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <span className="font-bold text-amber-700 block">Double Blink</span>
              <span className="text-slate-500">Start assistant on own</span>
            </div>
            <div>
              <span className="font-bold text-sky-700 block">Short blink (0.15-0.65s)</span>
              <span className="text-slate-500">Move to next menu item</span>
            </div>
            <div>
              <span className="font-bold text-emerald-700 block">Medium blink (0.7-2.2s)</span>
              <span className="text-slate-500">Select the item</span>
            </div>
            <div>
              <span className="font-bold text-rose-700 block">Long blink (3s)</span>
              <span className="text-slate-500">Go back / cancel</span>
            </div>
          </div>
        </div>

        {/* Right Column: Webcam Feed & Simulation Demo */}
        <div className="space-y-3">
          <WebcamFeed
            isCameraActive={isCameraActive}
            cameraError={cameraError}
            telemetry={telemetry}
            mediaStream={mediaStream}
            onStartCamera={() => onStartCamera(false)}
            onStopCamera={onStopCamera}
            earThreshold={earThreshold}
            isStandby={isStandby}
          />

          {/* Compact Simulation & Safety Demo */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-xs text-slate-800 flex items-center gap-1.5 uppercase tracking-wider">
                <Keyboard className="w-3.5 h-3.5 text-brand-600" />
                Blink Simulation &amp; Safety Demo
              </h2>
              <span className="text-[10px] font-bold text-amber-600 bg-amber-50 px-2 py-0.5 rounded-full border border-amber-200">
                Space / Enter / Esc
              </span>
            </div>

            <div className="grid grid-cols-3 gap-1.5">
              <button
                onClick={() => onSimulateGesture('NEXT')}
                className="px-2 py-1.5 rounded-lg bg-sky-50 hover:bg-sky-100 font-bold text-[11px] text-sky-800 border border-sky-200 transition"
              >
                Short Blink
              </button>
              <button
                onClick={() => onSimulateGesture('SELECT')}
                className="px-2 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 font-bold text-[11px] text-white transition"
              >
                Medium Blink
              </button>
              <button
                onClick={() => onSimulateGesture('CANCEL')}
                className="px-2 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 font-bold text-[11px] text-rose-700 border border-rose-200 transition"
              >
                Long Blink (3s)
              </button>
            </div>

            <button
              onClick={() => onSimulateGesture('UNCONSCIOUS_MOVEMENT')}
              className="w-full px-3 py-2 rounded-xl bg-red-600 hover:bg-red-700 font-bold text-xs text-white shadow-sm flex items-center justify-center gap-1.5 transition"
            >
              <ShieldAlert className="w-4 h-4" />
              <span>Simulate Unconscious Movement Alert</span>
            </button>
          </div>
        </div>
      </div>

      {/* Calibration Wizard Modal */}
      <CalibrationModal
        isOpen={isCalibrationOpen}
        onClose={() => setIsCalibrationOpen(false)}
        currentAvgEar={telemetry.avg_ear}
        faceDetected={telemetry.face_detected}
        onCalibrationComplete={onEarThresholdChange}
      />
    </div>
  );
};
