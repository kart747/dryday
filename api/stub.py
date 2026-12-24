"""The CONTRACT.md example, served when DRYDAY_STUB=1. Made-up values, not a real lane."""

from core.types import MESSAGE_DRAIN, LocalizeResult, MapInfo

MAP = MapInfo(id="lane01", version=1, captured_on="2026-12-25", lat=12.97, lon=77.59)

RESULT = LocalizeResult.model_validate(
    {
        "status": "located",
        "result_id": "r_8f2a",
        "map": {"id": MAP.id, "version": MAP.version, "captured_on": MAP.captured_on},
        "hazards": [
            {
                "id": "drain-03",
                "outline_px": [[610, 1180], [760, 1176], [802, 1310], [598, 1318]],
                "danger_zone_px": [[560, 1090], [815, 1085], [870, 1370], [540, 1380]],
                "direction": "About 3 m ahead, on your left, near the blue shutter",
            }
        ],
        "quality": {
            "inliers": 214,
            "inlier_ratio": 0.61,
            "cells": 9,
            "uncertainty_m": 0.12,
            "camera_height_m": 1.5,
        },
        "message": MESSAGE_DRAIN,
        "timing_ms": {"mask": 0, "match": 0, "pose": 0},
    }
)
