"""Test script for gaze estimation and first-person view synthesis"""

import cv2
import numpy as np
from gaze_estimator import GazeEstimator, project_to_3d_space


def test_gaze_estimation():
    print("Iniciando teste de gaze estimation...")
    print("Pressione 'q' para sair")

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    estimator = GazeEstimator(max_num_faces=5)

    camera_position = (0, 2.5, 0)
    camera_rotation = (0, 0, 0)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gaze_data_list = estimator.process_frame(frame)

        frame_with_debug = estimator.draw_debug(frame, gaze_data_list)

        for gaze_data in gaze_data_list:
            projected = project_to_3d_space(
                gaze_data, camera_position, camera_rotation, person_distance_estimate=3.0
            )
            print(f"Pessoa {projected['person_id']}:")
            print(f"  Posição 3D: {projected['position']}")
            print(f"  Direção do olhar: {projected['gaze_direction']}")
            print(f"  Rotação cabeça: {projected['head_rotation']}")

        cv2.imshow('Gaze Estimation Test', frame_with_debug)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    estimator.close()
    print("Teste finalizado")


def test_with_video_file(video_path: str):
    print(f"Processando vídeo: {video_path}")

    cap = cv2.VideoCapture(video_path)
    estimator = GazeEstimator(max_num_faces=5)

    camera_position = (0, 2.5, 0)
    camera_rotation = (0, 0, 0)

    frame_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1
        if frame_count % 5 != 0:
            continue

        gaze_data_list = estimator.process_frame(frame)

        frame_with_debug = estimator.draw_debug(frame, gaze_data_list)

        for gaze_data in gaze_data_list:
            projected = project_to_3d_space(
                gaze_data, camera_position, camera_rotation, person_distance_estimate=3.0
            )
            print(f"Frame {frame_count} - Pessoa {projected['person_id']}: pos={projected['position']}, gaze={projected['gaze_direction']}")

        cv2.imshow('Gaze Estimation Video', frame_with_debug)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    estimator.close()
    print("Processamento de vídeo finalizado")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        test_with_video_file(sys.argv[1])
    else:
        test_gaze_estimation()