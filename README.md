# Single-Click Assistant for Paralyzed Patients
### An Eye-Blink Controlled Assistive Communication & Caregiver Safety System (Software-Only Prototype)

![Release](https://img.shields.io/github/v/release/Gauravchaudhary76/single-click-assistant?label=Release&color=blue)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688.svg)
![React](https://img.shields.io/badge/React-19-61DAFB.svg)
![MediaPipe](https://img.shields.io/badge/MediaPipe-FaceLandmarker-orange.svg)
![OpenCV](https://img.shields.io/badge/OpenCV-Computer_Vision-5C3EE8.svg)

**[Download v1.0.0 Release](https://github.com/Gauravchaudhary76/single-click-assistant/releases/tag/v1.0.0)** · **[Overview](#1-project-overview)** · **[Architecture](#2-system-architecture--control-logic)** · **[Setup](#4-installation--startup-instructions)**

> **Project Group:** NIT Manipur ECE B.Tech Team (2026-27)  
> **Department:** Department of Electronics and Communication Engineering, National Institute of Technology, Manipur  
> **Team Members:** Gaurav Kumar Chaudhary (23105026), Rahul Deb (23105031), Dilkhush Raj (23105008)  
> **Project Guide:** Prof. L. Lolitkumar Singh

---

## 1. Project Overview
**Single-Click Assistant** is an offline-first, software-only assistive healthcare prototype designed for patients with severe motor paralysis (such as locked-in syndrome or advanced ALS) who retain voluntary eye control.

Using a standard laptop or desktop webcam, the system captures real-time facial landmarks via MediaPipe FaceLandmarker and OpenCV to detect intentional eye blinks and monitor involuntary movement. Patients can wake the system independently using a **Double Blink**, navigate all needs and emergency options on **one single page** without scrolling, receive spoken voice confirmations, and automatically alert caregivers if sustained unconscious movement occurs—all without Raspberry Pi, external sensors, relays, or cloud dependencies.

---

## 2. System Architecture & Control Logic

```
   [ Patient Eye Blinks & Motion ]
                 │
                 ▼
   [ Standard PC Webcam ] ──> Real-Time Video Stream
                 │
                 ▼
┌────────────────────────────────────────────────────────────────┐
│ Computer Vision Pipeline (MediaPipe + OpenCV)                  │
│ • 478 3D Facial Landmarks + CLAHE Low-Light Enhancement        │
│ • 3D 3-Chord Modified EAR (Soukupová & Čech 2016; Dewi 2022)   │
│ • Speed-Adaptive 1€ (One Euro) Low-Pass Filter                 │
│ • Adaptive Open-Eye Baseline + Neural Blendshape Fusion        │
│ • Unconscious / Involuntary Movement Safety Monitor            │
└───────────────────────────────┬────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────┐
│ Finite State Machine (Mealy FSM Blink Logic / Moore Alerts)    │
│ • Standby Mode -> Double Blink (2x within 1.5s): Self-Start    │
│ • Short Blink  (0.15s - 0.65s): Move to Next Menu Item         │
│ • Medium Blink (0.70s - 2.20s): Select Highlighted Item        │
│ • Long Blink   (3.0s+):         Go Back / Cancel               │
│ • Unconscious Movement Monitor: Auto Caregiver Emergency Alert │
└───────────────────────────────┬────────────────────────────────┘
                                │
                                ▼
┌────────────────────────────────────────────────────────────────┐
│ Backend & Presentation Layer (FastAPI + SQLite + React)        │
│ • REST API & WebSockets (/api/vision, /api/requests, /api/logs)│
│ • Single-Screen Patient Menu (Needs + Emergency Safety)        │
│ • Caregiver Alert Station + Spoken TTS & Emergency Siren       │
└────────────────────────────────────────────────────────────────┘
```

### Technology Stack
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide React icons.
- **Backend:** Python, FastAPI, Uvicorn, SQLite3, WebSockets.
- **Computer Vision:** OpenCV (`cv2`), MediaPipe FaceLandmarker (`face_landmarker.task`), 3D Modified Eye Aspect Ratio (EAR), 1€ Filter.
- **Voice & Audio:** Web SpeechSynthesis API, Web Audio API tone synthesizer.
- **Testing:** Pytest, FastAPI TestClient, HTTPX.

---

## 3. Core Prototype Features

1. **Patient Self-Start Standby Mode (Double Blink):**
   - When resting in Standby, natural single blinks are ignored. Performing a deliberate **Double Blink** activates the control menu automatically without caregiver intervention.
2. **All-In-One Single-Page Menu:**
   - Displays all 6 essential options (`Request Water`, `Request Food`, `Pain or Discomfort`, `Washroom Assistance`, `General Help`, and `Emergency Assistance`) simultaneously on one screen so the patient never needs to scroll.
3. **Research-Backed Blink Detection Accuracy:**
   - Combines 3D 3-chord Modified EAR, a speed-adaptive 1€ low-pass filter, rolling adaptive open-eye baseline normalization, downward-gaze guard, neural blendshape fusion, and Schmitt-trigger hysteresis.
4. **Unconscious Movement Caregiver Alert:**
   - Continuously tracks normalized landmark velocity and frame-difference motion energy. Sustained involuntary movement automatically dispatches a `HIGH` priority emergency alert to the Caregiver Alerts station and sounds an alarm.
5. **Guided 5-Step Calibration & Spoken Feedback:**
   - Personalizes EAR thresholds per patient and reads highlighted options and confirmations aloud with live visual subtitles.
6. **Caregiver Dispatch & Audit History:**
   - Triage dashboard with Acknowledge / Resolve workflows, persistent SQLite logging, priority filters, and CSV export.

---

## 4. Installation & Startup Instructions

### Prerequisites
- Python 3.10+ (Tested on Python 3.13)
- Node.js 18+ and npm
- Standard laptop or desktop webcam (optional when using Manual Simulation mode)

### Step 1: Clone & Install Dependencies
```bash
git clone https://github.com/Gauravchaudhary76/single-click-assistant.git
cd single-click-assistant

# Backend dependencies
cd backend
pip install -r requirements.txt

# Frontend dependencies & production build
cd ../frontend
npm install
npm run build
```

### Step 2: Run the Application
FastAPI serves both the backend APIs and the compiled React frontend on port `8000`:

```bash
cd backend
python app/main.py
```

Open your browser to **`http://localhost:8000`** *(API docs at `http://localhost:8000/docs`)*.

### Development Mode (Hot-Reload)
- **Terminal 1 (Backend):** `cd backend && python app/main.py`
- **Terminal 2 (Frontend):** `cd frontend && npm run dev` -> **`http://localhost:5173`**

---

## 5. Running Automated Tests

```bash
cd backend
python -m pytest tests/ -v
```

---

## 6. Software Simulation Disclaimer
> **Academic Research Prototype:** All alerts, caregiver notifications, and spoken/alarm outputs run locally on the host computer for engineering demonstration and evaluation at NIT Manipur. It is not a certified medical device.
