#!/usr/bin/env python3
"""Detect content type: talking_head, screen_recording, or mixed."""
import cv2
import mediapipe as mp
import numpy as np
import json
import sys

video_path = sys.argv[1]
cap = cv2.VideoCapture(video_path)
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
fps = cap.get(cv2.CAP_PROP_FPS)
sample_count = min(30, total_frames)  # Sample 30 frames evenly
sample_indices = np.linspace(0, total_frames - 1, sample_count, dtype=int)

face_detector = mp.solutions.face_detection.FaceDetection(
    model_selection=1, min_detection_confidence=0.5
)

face_frames = 0
static_frames = 0
prev_gray = None

for idx in sample_indices:
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
    ret, frame = cap.read()
    if not ret:
        continue

    # Face detection
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    results = face_detector.process(rgb)
    if results.detections:
        face_frames += 1

    # SSIM-like static detection (simplified: histogram correlation)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if prev_gray is not None:
        score = cv2.compareHist(
            cv2.calcHist([prev_gray], [0], None, [256], [0, 256]),
            cv2.calcHist([gray], [0], None, [256], [0, 256]),
            cv2.HISTCMP_CORREL
        )
        if score > 0.995:  # Nearly identical frames
            static_frames += 1
    prev_gray = gray

cap.release()
face_detector.close()

face_ratio = face_frames / sample_count
static_ratio = static_frames / max(1, sample_count - 1)

if face_ratio > 0.5 and static_ratio < 0.5:
    content_type = "talking_head"
elif static_ratio > 0.7 and face_ratio < 0.2:
    content_type = "screen_recording"
else:
    content_type = "mixed"

result = {
    "content_type": content_type,
    "face_ratio": round(face_ratio, 3),
    "static_ratio": round(static_ratio, 3),
    "sampled_frames": sample_count
}
print(json.dumps(result))
