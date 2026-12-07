"""Gaze estimation and head pose tracking for first-person view synthesis"""

import cv2
import numpy as np
import mediapipe as mp
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass


@dataclass
class HeadPose:
    yaw: float
    pitch: float
    roll: float
    position_3d: Tuple[float, float, float]


@dataclass
class GazeData:
    person_id: int
    head_pose: HeadPose
    left_eye_gaze: Tuple[float, float, float]
    right_eye_gaze: Tuple[float, float, float]
    combined_gaze: Tuple[float, float, float]
    bbox: List[float]
    confidence: float


class GazeEstimator:
    def __init__(self, max_num_faces: int = 10, min_detection_confidence: float = 0.5):
        self.mp_face_landmarker = mp.tasks.vision.FaceLandmarker
        self.face_landmarker = self.mp_face_landmarker.create_from_options(
            mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path='face_landmarker.task'),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                num_faces=max_num_faces,
                min_face_detection_confidence=min_detection_confidence,
                min_face_presence_confidence=0.5,
                min_tracking_confidence=0.5,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=True,
            )
        )

        self.LEFT_EYE_LANDMARKS = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
        self.RIGHT_EYE_LANDMARKS = [362, 382, 381, 380, 374, 373, 390, 249, 263, 466, 388, 387, 386, 385, 384, 398]
        self.LEFT_IRIS_LANDMARKS = [474, 475, 476, 477]
        self.RIGHT_IRIS_LANDMARKS = [469, 470, 471, 472]

        self.MODEL_POINTS = np.array([
            (0.0, 0.0, 0.0),
            (0.0, -330.0, -65.0),
            (-225.0, 170.0, -135.0),
            (225.0, 170.0, -135.0),
            (-150.0, -150.0, -125.0),
            (150.0, -150.0, -125.0),
        ], dtype=np.float64)

    def estimate_head_pose(self, landmarks: List, image_shape: Tuple[int, int]) -> Optional[HeadPose]:
        h, w = image_shape

        image_points = np.array([
            (landmarks[1].x * w, landmarks[1].y * h),
            (landmarks[152].x * w, landmarks[152].y * h),
            (landmarks[263].x * w, landmarks[263].y * h),
            (landmarks[33].x * w, landmarks[33].y * h),
            (landmarks[287].x * w, landmarks[287].y * h),
            (landmarks[57].x * w, landmarks[57].y * h),
        ], dtype=np.float64)

        focal_length = w
        center = (w / 2, h / 2)
        camera_matrix = np.array([
            [focal_length, 0, center[0]],
            [0, focal_length, center[1]],
            [0, 0, 1]
        ], dtype=np.float64)

        dist_coeffs = np.zeros((4, 1))

        success, rotation_vector, translation_vector = cv2.solvePnP(
            self.MODEL_POINTS, image_points, camera_matrix, dist_coeffs
        )

        if not success:
            return None

        rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
        pose_matrix = cv2.hconcat((rotation_matrix, translation_vector))
        _, _, _, _, _, _, euler_angles = cv2.decomposeProjectionMatrix(pose_matrix)

        pitch, yaw, roll = euler_angles.flatten()[:3]

        return HeadPose(
            yaw=float(yaw),
            pitch=float(pitch),
            roll=float(roll),
            position_3d=(float(translation_vector[0]), float(translation_vector[1]), float(translation_vector[2]))
        )

    def get_eye_center(self, landmarks: List, eye_indices: List[int], image_shape: Tuple[int, int]) -> Tuple[float, float]:
        h, w = image_shape
        x_sum = sum(landmarks[i].x * w for i in eye_indices)
        y_sum = sum(landmarks[i].y * h for i in eye_indices)
        return (x_sum / len(eye_indices), y_sum / len(eye_indices))

    def get_iris_center(self, landmarks: List, iris_indices: List[int], image_shape: Tuple[int, int]) -> Tuple[float, float]:
        h, w = image_shape
        x_sum = sum(landmarks[i].x * w for i in iris_indices)
        y_sum = sum(landmarks[i].y * h for i in iris_indices)
        return (x_sum / len(iris_indices), y_sum / len(iris_indices))

    def estimate_gaze_vector(self, eye_center: Tuple[float, float], iris_center: Tuple[float, float],
                             head_pose: HeadPose, image_shape: Tuple[int, int]) -> Tuple[float, float, float]:
        dx = iris_center[0] - eye_center[0]
        dy = iris_center[1] - eye_center[1]

        h, w = image_shape
        norm_dx = dx / w * 2
        norm_dy = dy / h * 2

        yaw_rad = np.deg2rad(head_pose.yaw)
        pitch_rad = np.deg2rad(head_pose.pitch)

        gaze_x = np.sin(yaw_rad) + norm_dx * 0.5
        gaze_y = -np.sin(pitch_rad) + norm_dy * 0.5
        gaze_z = -np.cos(yaw_rad) * np.cos(pitch_rad)

        norm = np.sqrt(gaze_x**2 + gaze_y**2 + gaze_z**2)
        if norm > 0:
            gaze_x /= norm
            gaze_y /= norm
            gaze_z /= norm

        return (float(gaze_x), float(gaze_y), float(gaze_z))

    def process_frame(self, frame: np.ndarray) -> List[GazeData]:
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        results = self.face_landmarker.detect(mp_image)

        gaze_data_list = []

        if results.face_landmarks:
            for face_idx, face_landmarks in enumerate(results.face_landmarks):
                landmarks = face_landmarks

                head_pose = self.estimate_head_pose(landmarks, frame.shape[:2])
                if head_pose is None:
                    continue

                left_eye_center = self.get_eye_center(landmarks, self.LEFT_EYE_LANDMARKS, frame.shape[:2])
                right_eye_center = self.get_eye_center(landmarks, self.RIGHT_EYE_LANDMARKS, frame.shape[:2])

                left_iris_center = self.get_iris_center(landmarks, self.LEFT_IRIS_LANDMARKS, frame.shape[:2])
                right_iris_center = self.get_iris_center(landmarks, self.RIGHT_IRIS_LANDMARKS, frame.shape[:2])

                left_gaze = self.estimate_gaze_vector(left_eye_center, left_iris_center, head_pose, frame.shape[:2])
                right_gaze = self.estimate_gaze_vector(right_eye_center, right_iris_center, head_pose, frame.shape[:2])

                combined_gaze = (
                    (left_gaze[0] + right_gaze[0]) / 2,
                    (left_gaze[1] + right_gaze[1]) / 2,
                    (left_gaze[2] + right_gaze[2]) / 2
                )

                x_coords = [l.x * frame.shape[1] for l in landmarks]
                y_coords = [l.y * frame.shape[0] for l in landmarks]
                bbox = [min(x_coords), min(y_coords), max(x_coords), max(y_coords)]

                gaze_data_list.append(GazeData(
                    person_id=face_idx,
                    head_pose=head_pose,
                    left_eye_gaze=left_gaze,
                    right_eye_gaze=right_gaze,
                    combined_gaze=combined_gaze,
                    bbox=bbox,
                    confidence=1.0
                ))

        return gaze_data_list

    def draw_debug(self, frame: np.ndarray, gaze_data_list: List[GazeData]) -> np.ndarray:
        for gaze_data in gaze_data_list:
            x1, y1, x2, y2 = map(int, gaze_data.bbox)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

            center_x = int((x1 + x2) / 2)
            center_y = int((y1 + y2) / 2)

            gaze = gaze_data.combined_gaze
            length = 100
            end_x = int(center_x + gaze[0] * length)
            end_y = int(center_y - gaze[1] * length)
            cv2.arrowedLine(frame, (center_x, center_y), (end_x, end_y), (255, 0, 0), 3)

            cv2.putText(frame, f"ID:{gaze_data.person_id} Yaw:{gaze_data.head_pose.yaw:.1f}",
                       (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

        return frame

    def close(self):
        self.face_landmarker.close()


def project_to_3d_space(gaze_data: GazeData, camera_position: Tuple[float, float, float],
                        camera_rotation: Tuple[float, float, float],
                        person_distance_estimate: float = 3.0) -> Dict:
    head_pos = gaze_data.head_pose.position_3d

    person_x = camera_position[0] + head_pos[0] / 100.0
    person_y = camera_position[1] + head_pos[1] / 100.0
    person_z = camera_position[2] + person_distance_estimate

    gaze_dir = gaze_data.combined_gaze

    cam_yaw = np.deg2rad(camera_rotation[1])
    rotated_gaze_x = gaze_dir[0] * np.cos(cam_yaw) - gaze_dir[2] * np.sin(cam_yaw)
    rotated_gaze_z = gaze_dir[0] * np.sin(cam_yaw) + gaze_dir[2] * np.cos(cam_yaw)
    rotated_gaze_y = gaze_dir[1]

    return {
        "person_id": gaze_data.person_id,
        "position": [person_x, person_y, person_z],
        "gaze_direction": [float(rotated_gaze_x), float(rotated_gaze_y), float(rotated_gaze_z)],
        "head_rotation": [gaze_data.head_pose.pitch, gaze_data.head_pose.yaw, gaze_data.head_pose.roll],
        "confidence": gaze_data.confidence
    }