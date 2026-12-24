"""Safety gate: evaluates if a localization is safe enough to trust."""

import math

from core.types import GateDecision, Quality


def _is_valid(value: float | None) -> bool:
    """Check if a value is not None and not NaN."""
    return value is not None and not math.isnan(value)


def evaluate(quality: Quality) -> GateDecision:
    """Check the five safety criteria.

    Returns a GateDecision: passed=True, or reasons listing each failed check.
    Fails if any criterion is None, NaN, or out of range.
    """
    reasons = []

    if not _is_valid(quality.inliers) or quality.inliers < 30:
        reasons.append("too_few_inliers")

    if not _is_valid(quality.inlier_ratio) or quality.inlier_ratio < 0.25:
        reasons.append("too_few_inlier_ratio")

    if not _is_valid(quality.cells) or quality.cells < 4:
        reasons.append("too_few_cells")

    if not _is_valid(quality.uncertainty_m) or quality.uncertainty_m > 0.5:
        reasons.append("too_much_uncertainty")

    if not _is_valid(quality.camera_height_m) or quality.camera_height_m < 0.8 or quality.camera_height_m > 2.2:
        reasons.append("camera_height_out_of_range")

    return GateDecision(passed=len(reasons) == 0, reasons=reasons)
