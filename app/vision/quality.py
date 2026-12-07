"""OpenCV image quality checks for package label photographs."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class ImageQualityReport:
    """Quality gate metrics and pass/fail decision for a label photo."""

    passed: bool
    width: int
    height: int
    blur_score: float
    glare_fraction: float
    issues: list[str]


def check_image_quality(
    image_bytes: bytes,
    *,
    min_width: int = 640,
    min_height: int = 480,
    min_blur_variance: float = 80.0,
    max_glare_fraction: float = 0.08,
    glare_intensity_threshold: int = 248,
) -> ImageQualityReport:
    """Evaluate resolution, blur, and specular glare on encoded image bytes."""
    if not image_bytes:
        return ImageQualityReport(
            passed=False,
            width=0,
            height=0,
            blur_score=0.0,
            glare_fraction=0.0,
            issues=["Empty image payload."],
        )

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return ImageQualityReport(
            passed=False,
            width=0,
            height=0,
            blur_score=0.0,
            glare_fraction=0.0,
            issues=["Unable to decode image bytes."],
        )

    height, width = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    glare_fraction = float(np.mean(gray >= glare_intensity_threshold))

    issues: list[str] = []
    if width < min_width or height < min_height:
        issues.append(
            f"Resolution {width}x{height} is below minimum {min_width}x{min_height}."
        )
    if blur_score < min_blur_variance:
        issues.append(
            f"Image appears blurry (sharpness {blur_score:.1f} < {min_blur_variance:.1f})."
        )
    if glare_fraction > max_glare_fraction:
        issues.append(
            f"Excessive glare/overexposure ({glare_fraction:.1%} > {max_glare_fraction:.1%})."
        )

    return ImageQualityReport(
        passed=len(issues) == 0,
        width=width,
        height=height,
        blur_score=blur_score,
        glare_fraction=glare_fraction,
        issues=issues,
    )