"""Módulo de processamento de vídeo: detecção, heatmap, profundidade e gaze (Synapse 3D)"""

import cv2
import numpy as np
from ultralytics import YOLO
from typing import List, Dict, Optional, Tuple


class VideoProcessor:
    def __init__(self, model_path: str = "yolov8n.pt", confidence: float = 0.4,
                 enable_gaze: bool = False, enable_depth: bool = True):
        self.model = YOLO(model_path)
        self.confidence = confidence
        self.heatmap_accumulator: Dict[str, np.ndarray] = {}

        self.enable_gaze = enable_gaze
        self.gaze_estimator = None
        if enable_gaze:
            try:
                from gaze_estimator import GazeEstimator
                self.gaze_estimator = GazeEstimator()
            except Exception as e:
                print(f"Warning: Gaze estimator not available: {e}")
                self.enable_gaze = False

        self.enable_depth = enable_depth
        self.depth_estimator = None
        if enable_depth:
            try:
                from depth_estimator import DepthEstimator
                self.depth_estimator = DepthEstimator()
                print("Depth estimator (MiDaS) carregado.")
            except Exception as e:
                print(f"Warning: Depth estimator not available: {e}")
                self.enable_depth = False

    def process_frame(self, camera_id: str, frame: np.ndarray,
                      camera_position: Tuple[float, float, float] = (0, 2.5, 0),
                      camera_rotation: Tuple[float, float, float] = (0, 0, 0)) -> Dict:
        results = self.model(frame, conf=self.confidence, verbose=False)
        detections = []

        h, w = frame.shape[:2]
        if camera_id not in self.heatmap_accumulator:
            self.heatmap_accumulator[camera_id] = np.zeros((h, w), dtype=np.float32)

        depth_grid = None
        depth_full = None
        if self.enable_depth and self.depth_estimator:
            try:
                depth_grid, depth_full = self.depth_estimator.estimate(frame)
            except Exception as e:
                print(f"Depth estimation failed: {e}")

        gaze_results = []
        if self.enable_gaze and self.gaze_estimator:
            try:
                gaze_results = self.gaze_estimator.process_frame(frame)
            except Exception as e:
                print(f"Gaze estimation failed: {e}")

        for r in results:
            boxes = r.boxes
            if boxes is None:
                continue
            for box in boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                conf = box.conf[0].cpu().numpy()
                cls = int(box.cls[0].cpu().numpy())

                if cls != 0:
                    continue

                cx = float((x1 + x2) / 2)
                cy = float((y1 + y2) / 2)

                self.heatmap_accumulator[camera_id][
                    max(0, int(cy) - 10): min(h, int(cy) + 10),
                    max(0, int(cx) - 10): min(w, int(cx) + 10),
                ] += 1.0

                center_depth = None
                if depth_full is not None:
                    center_depth = self.depth_estimator.sample_depth(depth_full, cx, cy)

                person_gaze = None
                if gaze_results:
                    for g in gaze_results:
                        iou = self._calculate_iou([x1, y1, x2, y2], g.bbox)
                        if iou > 0.25:
                            from gaze_estimator import project_to_3d_space
                            person_gaze = project_to_3d_space(g, camera_position, camera_rotation)
                            break

                detection = {
                    "bbox": [float(x1), float(y1), float(x2), float(y2)],
                    "center": [cx, cy],
                    "normalized_center": [cx / w, cy / h],
                    "confidence": float(conf),
                    "class": "person",
                    "center_depth": center_depth,
                }
                if person_gaze:
                    detection["gaze"] = person_gaze
                detections.append(detection)

        response = {
            "camera_id": camera_id,
            "detections": detections,
            "frame_shape": [h, w],
            "gaze_count": len(gaze_results),
        }

        if depth_grid is not None:
            import base64
            gh, gw = depth_grid.shape[:2]
            color_grid = cv2.resize(frame, (gw, gh), interpolation=cv2.INTER_AREA)
            color_rgb = cv2.cvtColor(color_grid, cv2.COLOR_BGR2RGB)
            colors_b64 = base64.b64encode(color_rgb.tobytes()).decode()
            response["depth"] = {
                "width": int(gw),
                "height": int(gh),
                "values": [round(float(v), 3) for v in depth_grid.flatten()],
                "colors": colors_b64,
                "near": float(self.depth_estimator.near_m),
                "far": float(self.depth_estimator.far_m),
            }

        return response

    def _calculate_iou(self, box1: List[float], box2: List[float]) -> float:
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])
        if x2 < x1 or y2 < y1:
            return 0.0
        intersection = (x2 - x1) * (y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection
        return intersection / union if union > 0 else 0.0

    def get_heatmap_data(self, camera_id: str) -> Optional[List[Dict]]:
        if camera_id not in self.heatmap_accumulator:
            return None
        acc = self.heatmap_accumulator[camera_id]
        if acc.max() == 0:
            return []
        acc_norm = acc / acc.max()
        h, w = acc_norm.shape
        points = []
        step = 10
        for y in range(0, h, step):
            for x in range(0, w, step):
                intensity = float(acc_norm[y, x])
                if intensity > 0.1:
                    points.append({"x": x / w, "y": y / h, "intensity": intensity})
        return points

    def reset_heatmap(self, camera_id: str):
        if camera_id in self.heatmap_accumulator:
            self.heatmap_accumulator[camera_id].fill(0)
