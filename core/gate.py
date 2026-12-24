"""Safety gate: evaluates if a localization is safe enough to trust."""

from core.types import GateDecision, Quality


def evaluate(quality: Quality) -> GateDecision:
    """Check the five safety criteria.

    Returns a GateDecision: passed=True, or reasons listing each failed check.
    Pass only if all criteria met, or if a criterion was never computed (None).
    """
    reasons = []

    if quality.inliers is not None and quality.inliers < 30:
        reasons.append("too_few_inliers")

    if quality.inlier_ratio is not None and quality.inlier_ratio < 0.25:
        reasons.append("too_few_inlier_ratio")

    if quality.cells is not None and quality.cells < 4:
        reasons.append("too_few_cells")

    if quality.uncertainty_m is not None and quality.uncertainty_m > 0.5:
        reasons.append("too_much_uncertainty")

    if quality.camera_height_m is not None:
        if quality.camera_height_m < 0.8 or quality.camera_height_m > 2.2:
            reasons.append("camera_height_out_of_range")

    return GateDecision(passed=len(reasons) == 0, reasons=reasons)
