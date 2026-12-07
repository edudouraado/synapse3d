"""Estimação de profundidade monocular (MiDaS) para reconstrução 3D a partir da câmera."""

import cv2
import numpy as np
import torch
import torch.hub

torch.hub._check_repo_is_trusted = lambda *a, **k: None


class DepthEstimator:
    """Gera um mapa de profundidade aproximado (em metros) para cada frame."""

    def __init__(self, near_m: float = 0.5, far_m: float = 12.0, out_w: int = 64, out_h: int = 48):
        self.device = torch.device("cpu")
        self.near_m = near_m
        self.far_m = far_m
        self.out_w = out_w
        self.out_h = out_h

        self.model = torch.hub.load(
            "intel-isl/MiDaS", "MiDaS_small", trust_repo=True
        ).to(self.device).eval()

        transforms = torch.hub.load(
            "intel-isl/MiDaS", "transforms", trust_repo=True
        )
        self.transform = transforms.small_transform

    @torch.no_grad()
    def estimate(self, frame_bgr: np.ndarray):
        """Retorna (depth_grid_m, depth_full) onde depth_grid_m é out_h x out_w em metros."""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        input_batch = self.transform(rgb).to(self.device)

        prediction = self.model(input_batch)
        prediction = torch.nn.functional.interpolate(
            prediction.unsqueeze(1),
            size=rgb.shape[:2],
            mode="bicubic",
            align_corners=False,
        ).squeeze()

        inverse_depth = prediction.cpu().numpy()

        lo = float(np.percentile(inverse_depth, 5))
        hi = float(np.percentile(inverse_depth, 95))
        if hi - lo < 1e-6:
            hi = lo + 1e-6
        norm = np.clip((inverse_depth - lo) / (hi - lo), 0.0, 1.0)

        depth_m = self.near_m + (1.0 - norm) * (self.far_m - self.near_m)

        grid = cv2.resize(depth_m, (self.out_w, self.out_h), interpolation=cv2.INTER_AREA)
        return grid.astype(np.float32), depth_m.astype(np.float32)

    def sample_depth(self, depth_full: np.ndarray, u: float, v: float) -> float:
        h, w = depth_full.shape[:2]
        x = int(np.clip(u, 0, w - 1))
        y = int(np.clip(v, 0, h - 1))
        return float(depth_full[y, x])
