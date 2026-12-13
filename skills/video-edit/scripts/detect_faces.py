#!/usr/bin/env python3
"""Extract face bounding boxes from video using mediapipe.

Usage: detect_faces.py INPUT [OUTPUT_JSON]   (default output: ./video-work/face_data.json)
"""
import cv2
import mediapipe as mp
import json
import sys

if len(sys.argv) < 2:
    sys.exit("usage: detect_faces.py INPUT [OUTPUT_JSON]")
video_path = sys.argv[1]
output_path = sys.argv[2] if len(sys.argv) > 2 else "./video-work/face_data.json"
cap = cv2.VideoCapture(video_path)
if not cap.isOpened():
    sys.exit(f"cannot open video: {video_path}")
fps = cap.get(cv2.CAP_PROP_FPS)
width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

face_detector = mp.solutions.face_detection.FaceDetection(
    model_selection=1, min_detection_confidence=0.5
)

# Sample every N frames (aim for ~4 samples per second for smooth tracking)
sample_interval = max(1, int(fps / 4))
face_data = []
reference_face = None

frame_idx = 0
while cap.isOpened():
    ret, frame = cap.read()
    if not ret:
        break

    if frame_idx % sample_interval == 0:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_detector.process(rgb)

        timestamp = frame_idx / fps
        entry = {"frame": frame_idx, "time": round(timestamp, 3), "face": None}

        if results.detections:
            det = results.detections[0]  # Primary face
            bb = det.location_data.relative_bounding_box
            entry["face"] = {
                "x": round(bb.xmin, 4),
                "y": round(bb.ymin, 4),
                "w": round(bb.width, 4),
                "h": round(bb.height, 4),
                "confidence": round(det.score[0], 3)
            }
            # First clear face = reference for calibration
            if reference_face is None and det.score[0] > 0.8:
                reference_face = entry["face"]

        face_data.append(entry)
    frame_idx += 1

cap.release()
face_detector.close()

output = {
    "width": width,
    "height": height,
    "fps": fps,
    "total_frames": total_frames,
    "sample_interval": sample_interval,
    "reference_face": reference_face,
    "frames": face_data
}

with open(output_path, "w") as f:
    json.dump(output, f, indent=2)

print(json.dumps({
    "output": output_path,
    "frames_sampled": len(face_data),
    "faces_detected": sum(1 for f in face_data if f["face"]),
    "reference_face": reference_face is not None
}))
