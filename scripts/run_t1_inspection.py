"""Editable runner script for inspecting multi-view label photo sets."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from scripts.inspect_label import inspect_photos

VIEW_PATHS: dict[str, Path] = {
    "front": Path("test_images/t1/front.jpeg"),
    "side1": Path("test_images/t1/side1.jpeg"),
    "side2": Path("test_images/t1/side2.jpeg"),
    "side3": Path("test_images/t1/side3.jpeg"),
}

PRODUCT_NAME: str | None = None
PRODUCT_CATEGORY: str = "packaged_food"
ACTOR: str = "yuvraj"
BYPASS_QUALITY_GATE: bool = False


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(
        inspect_photos(
            VIEW_PATHS,
            product_name=PRODUCT_NAME,
            product_category=PRODUCT_CATEGORY,
            actor=ACTOR,
            bypass_quality_gate=BYPASS_QUALITY_GATE,
        )
    )


if __name__ == "__main__":
    main()