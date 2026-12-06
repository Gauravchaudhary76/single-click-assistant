import { useState, useRef, useEffect, useCallback } from 'react';
import { BlinkTelemetry, MenuState } from '../types';
import { api } from '../services/api';
import { audio } from '../services/audio';

interface UseBlinkDetectionProps {
  onMenuUpdate?: (menuState: MenuState) => void;
  onActionResult?: (actionResult: any) => void;
  onGesture?: (gesture: string) => void;
  onWakeAssistant?: () => void;
  onUnconsciousMovement?: (alertData: any) => void;
  earThreshold?: number;
}

export function useBlinkDetection({
  onMenuUpdate,
  onActionResult,
  onGesture,
  onWakeAssistant,
  onUnconsciousMovement,
}: UseBlinkDetectionProps = {}) {
  const [isCameraActive, setIsCameraActive] = useState<boolean>(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [isStandby, setIsStandby] = useState<boolean>(true);
  const [mediaStream, setMediaStream] = useState<MediaStream | null>(null);
  const [telemetry, setTelemetry] = useState<BlinkTelemetry>({
    face_detected: false,
    left_ear: 0.0,
    right_ear: 0.0,
    avg_ear: 0.0,
    eye_status: 'Camera Offline',
    blink_count: 0,
    current_closure_ms: 0,
    standby_mode: true,
    motion_level: 0,
    motion_status: 'Calm',
    unconscious_movement_alert: false
  });

  // Persistent off-screen / capture elements owned by App so vision stays alive across all tabs
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const loopRef = useRef<number | null>(null);
  const inFlightRef = useRef<boolean>(false);

  // Stop camera stream
  const stopCamera = useCallback(() => {
    if (loopRef.current) {
      window.clearTimeout(loopRef.current);
      loopRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(track => track.stop());
      streamRef.current = null;
    }
    setMediaStream(null);
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsCameraActive(false);
    setTelemetry(prev => ({ ...prev, eye_status: 'Camera Stopped', motion_level: 0, motion_status: 'Calm' }));
  }, []);

  // Frame processing loop
  const processFrameLoop = useCallback(async () => {
    if (!videoRef.current || !canvasRef.current || !streamRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;

    if (video.readyState === video.HAVE_ENOUGH_DATA && !inFlightRef.current) {
      inFlightRef.current = true;
      try {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          canvas.width = 320;
          canvas.height = 240;
          ctx.drawImage(video, 0, 0, 320, 240);
          const b64 = canvas.toDataURL('image/jpeg', 0.65);

          const result = await api.processFrame(b64);
          setTelemetry({
            face_detected: result.face_detected,
            left_ear: result.left_ear,
            right_ear: result.right_ear,
            avg_ear: result.avg_ear,
            eye_status: result.eye_status,
            blink_count: result.blink_count,
            gesture_detected: result.gesture_detected,
            gesture_description: result.gesture_description,
            duration_ms: result.duration_ms,
            current_closure_ms: result.current_closure_ms,
            standby_mode: result.standby_mode,
            motion_level: result.motion_level ?? 0,
            motion_status: result.motion_status ?? 'Calm',
            unconscious_movement_alert: result.unconscious_movement_alert ?? false,
            ear_baseline: result.ear_baseline ?? 0.30,
            adaptive_threshold: result.adaptive_threshold,
            blink_confidence: result.blink_confidence ?? 0,
            landmarks_preview: result.landmarks_preview
          });

          if (typeof result.standby_mode === 'boolean') {
            setIsStandby(result.standby_mode);
          }

          if (result.gesture_detected) {
            onGesture?.(result.gesture_detected);
            if (result.gesture_detected === 'START_ASSISTANT') {
              audio.playSelectChime();
              setIsStandby(false);
              onWakeAssistant?.();
            } else if (result.gesture_detected === 'NEXT' || result.gesture_detected === 'PREV') {
              audio.playNavigationTick();
              if (result.menu_state?.current_item) {
                audio.speak(result.menu_state.current_item.spoken || result.menu_state.current_item.label);
              }
            } else if (result.gesture_detected === 'SELECT') {
              audio.playSelectChime();
            }
          }

          if (result.unconscious_movement_alert || result.action_result?.type === 'unconscious_movement_emergency') {
            audio.startEmergencySiren();
            onUnconsciousMovement?.(result.action_result);
          }

          if (result.menu_state) {
            onMenuUpdate?.(result.menu_state);
          }

          if (result.action_result) {
            onActionResult?.(result.action_result);
            if (result.action_result.speech && result.gesture_detected !== 'NEXT' && result.gesture_detected !== 'PREV') {
              audio.speak(result.action_result.speech);
            }
          }
        }
      } catch (err) {
        // Backend frame process error handling
      } finally {
        inFlightRef.current = false;
      }
    }

    loopRef.current = window.setTimeout(processFrameLoop, 75); // ~13 fps
  }, [onGesture, onMenuUpdate, onActionResult, onWakeAssistant, onUnconsciousMovement]);

  // Start camera stream (optionally specifying standby state)
  const startCamera = useCallback(async (standby?: boolean) => {
    setCameraError(null);
    if (typeof standby === 'boolean') {
      setIsStandby(standby);
      try {
        await api.setStandbyMode(standby);
      } catch {
        // ignore if backend waking up
      }
    }

    if (streamRef.current && videoRef.current) {
      setIsCameraActive(true);
      return;
    }

    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error('Webcam mediaDevices API is not supported in this browser environment');
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
        audio: false
      });

      streamRef.current = stream;
      setMediaStream(stream);
      if (videoRef.current) {
        const video = videoRef.current;
        video.onloadedmetadata = () => {
          video.play().catch(() => {});
          setIsCameraActive(true);
          setTelemetry(prev => ({ ...prev, eye_status: 'Detecting...' }));
          if (loopRef.current) {
            window.clearTimeout(loopRef.current);
            loopRef.current = null;
          }
          processFrameLoop();
        };
        video.srcObject = stream;
      }
    } catch (err: any) {
      console.error('Camera access error:', err);
      let msg = 'Failed to access webcam.';
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        msg = 'Camera permission denied. Please allow camera permissions in your browser or use Manual Simulation mode.';
      } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
        msg = 'No camera device found on this computer. Use Manual Simulation mode for testing.';
      }
      setCameraError(msg);
      setIsCameraActive(false);
    }
  }, [processFrameLoop]);

  const setStandbyMode = useCallback(async (standby: boolean) => {
    setIsStandby(standby);
    setTelemetry(prev => ({ ...prev, standby_mode: standby }));
    try {
      const res = await api.setStandbyMode(standby);
      if (res.menu_state) {
        onMenuUpdate?.(res.menu_state);
      }
      if (standby) {
        audio.speak('Assistant in standby mode. Double blink anytime to start.');
      } else {
        audio.playSelectChime();
        audio.speak('Assistant active. Short blink to scroll down, medium blink to select.');
      }
    } catch (err) {
      console.error('Standby toggle error:', err);
    }
  }, [onMenuUpdate]);

  // Clean up on unmount
  useEffect(() => {
    return () => {
      stopCamera();
    };
  }, [stopCamera]);

  // Manual gesture triggers (for demonstration mode or simulation)
  const simulateGesture = useCallback(async (gesture: string) => {
    try {
      const res = await api.simulateGesture(gesture);
      if (gesture === 'NEXT' || gesture === 'PREV') {
        audio.playNavigationTick();
      } else if (gesture === 'SELECT' || gesture === 'START_ASSISTANT') {
        audio.playSelectChime();
      } else if (gesture === 'EMERGENCY' || gesture === 'UNCONSCIOUS_MOVEMENT') {
        audio.startEmergencySiren();
      }

      if (gesture === 'START_ASSISTANT') {
        setIsStandby(false);
        setTelemetry(prev => ({ ...prev, standby_mode: false }));
        onWakeAssistant?.();
      } else if (gesture === 'STANDBY') {
        setIsStandby(true);
        setTelemetry(prev => ({ ...prev, standby_mode: true }));
      } else if (gesture === 'UNCONSCIOUS_MOVEMENT') {
        setTelemetry(prev => ({ ...prev, motion_level: 85, motion_status: 'UNCONSCIOUS MOVEMENT', unconscious_movement_alert: true }));
        onUnconsciousMovement?.(res.action_result);
      }

      onGesture?.(gesture);
      if (res.menu_state) {
        onMenuUpdate?.(res.menu_state);
      }
      if ((gesture === 'NEXT' || gesture === 'PREV' || gesture.startsWith('SET_INDEX')) && res?.menu_state?.current_item) {
        audio.speak(res.menu_state.current_item.spoken || res.menu_state.current_item.label);
      } else if (res.action_result) {
        onActionResult?.(res.action_result);
        if (res.action_result.speech) {
          audio.speak(res.action_result.speech);
        }
      }
      if (res.action_result && (gesture === 'SELECT' || gesture === 'EMERGENCY' || gesture === 'UNCONSCIOUS_MOVEMENT' || gesture === 'CANCEL')) {
        onActionResult?.(res.action_result);
      }
      return res;
    } catch (err) {
      console.error('Simulation error:', err);
    }
  }, [onGesture, onMenuUpdate, onActionResult, onWakeAssistant, onUnconsciousMovement]);

  return {
    isCameraActive,
    cameraError,
    isStandby,
    mediaStream,
    telemetry,
    videoRef,
    canvasRef,
    startCamera,
    stopCamera,
    setStandbyMode,
    simulateGesture
  };
}
