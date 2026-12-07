"""Ponto de entrada da API Synapse 3D"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, List
import asyncio
import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from video_processor import VideoProcessor
from shared.models import CameraBase, StoreBase

app = FastAPI(
    title="Synapse 3D",
    description="Sistema de visão computacional para rede de farmácias",
    version="1.0.0",
)

# Configurar CORS para o frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

video_processor = VideoProcessor(enable_gaze=False, enable_depth=True)

active_connections: Dict[str, List[WebSocket]] = {}

cameras_db: Dict[str, CameraBase] = {}
stores_db: Dict[str, StoreBase] = {}


@app.get("/")
async def root():
    return {
        "message": "Synapse 3D API",
        "status": "online",
        "version": "1.0.0",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.websocket("/ws/{camera_id}")
async def websocket_endpoint(websocket: WebSocket, camera_id: str):
    await websocket.accept()
    if camera_id not in active_connections:
        active_connections[camera_id] = []
    active_connections[camera_id].append(websocket)

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)

            if message.get("type") == "frame":
                import base64
                import numpy as np
                import cv2

                frame_data = base64.b64decode(message["frame"])
                nparr = np.frombuffer(frame_data, np.uint8)
                frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

                if frame is not None:
                    camera_info = cameras_db.get(camera_id)
                    cam_pos = (0, 2.5, 0)
                    cam_rot = (0, 0, 0)
                    if camera_info:
                        cam_pos = (camera_info.position_x, camera_info.position_y, camera_info.position_z)
                        cam_rot = (0, camera_info.rotation_y, 0)

                    result = video_processor.process_frame(camera_id, frame, cam_pos, cam_rot)

                    await websocket.send_text(json.dumps({
                        "type": "detections",
                        "data": result
                    }))

    except WebSocketDisconnect:
        active_connections[camera_id].remove(websocket)
        if not active_connections[camera_id]:
            del active_connections[camera_id]


@app.websocket("/ws/stream/{camera_id}")
async def websocket_stream(websocket: WebSocket, camera_id: str, src: str = ""):
    """Stream processado no servidor a partir de um vídeo/RTSP/webcam.

    `src` aceita: caminho de arquivo de vídeo, URL RTSP/HTTP ou índice de webcam (ex: "0").
    """
    import base64
    import cv2

    await websocket.accept()

    source = src or os.environ.get("CAMERA_SOURCE", "0")
    if isinstance(source, str) and source.isdigit():
        source = int(source)

    cap = await asyncio.to_thread(cv2.VideoCapture, source)
    if not cap.isOpened():
        await websocket.send_text(json.dumps({
            "type": "error",
            "message": f"Não foi possível abrir a fonte: {src or source}"
        }))
        await websocket.close()
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    delay = max(0.15, min(0.6, 1.0 / max(fps, 1) * 4))

    try:
        while True:
            ok, frame = await asyncio.to_thread(cap.read)
            if not ok or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = await asyncio.to_thread(cap.read)
                if not ok or frame is None:
                    break

            h, w = frame.shape[:2]
            if w > 640:
                scale = 640.0 / w
                frame = cv2.resize(frame, (640, int(h * scale)), interpolation=cv2.INTER_AREA)

            result = await asyncio.to_thread(
                video_processor.process_frame, camera_id, frame
            )

            small = cv2.resize(frame, (320, 240), interpolation=cv2.INTER_AREA)
            ok_jpg, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 60])
            if ok_jpg:
                result["frame"] = base64.b64encode(buf).decode()

            await websocket.send_text(json.dumps({"type": "detections", "data": result}))
            await asyncio.sleep(delay)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_text(json.dumps({"type": "error", "message": str(e)}))
        except Exception:
            pass
    finally:
        cap.release()


@app.post("/cameras")
async def create_camera(camera: CameraBase):
    cameras_db[camera.id] = camera
    return {"status": "created", "camera_id": camera.id}


@app.get("/cameras")
async def list_cameras():
    return list(cameras_db.values())


@app.get("/cameras/{camera_id}")
async def get_camera(camera_id: str):
    if camera_id not in cameras_db:
        return {"error": "Camera not found"}
    return cameras_db[camera_id]


@app.post("/stores")
async def create_store(store: StoreBase):
    stores_db[store.id] = store
    return {"status": "created", "store_id": store.id}


@app.get("/stores")
async def list_stores():
    return list(stores_db.values())


@app.get("/stores/{store_id}")
async def get_store(store_id: str):
    if store_id not in stores_db:
        return {"error": "Store not found"}
    return stores_db[store_id]


@app.get("/heatmap/{camera_id}")
async def get_heatmap(camera_id: str):
    data = video_processor.get_heatmap_data(camera_id)
    if data is None:
        return {"error": "No heatmap data for this camera"}
    return {"camera_id": camera_id, "points": data}


async def broadcast_to_camera(camera_id: str, message: dict):
    if camera_id in active_connections:
        for ws in active_connections[camera_id]:
            try:
                await ws.send_text(json.dumps(message))
            except:
                pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)