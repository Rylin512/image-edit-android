"""Platform profile: one codebase, desktop defaults, Android overrides.

Every value in :class:`PlatformProfile` defaults to the behaviour the desktop
build has always had. :data:`ANDROID_PROFILE` overrides only the handful of
values that matter on a phone: window size, undo depth, preview sizes, compact
layout and the OpenGL policy. Keeping the overrides in one dataclass makes the
shared code straightforward to merge back into the desktop repository.

``IMAGE_EDIT_PROFILE=android|desktop`` is an explicit override, used by the
tests and by desktop developers previewing the mobile layout.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

PROFILE_ENV = "IMAGE_EDIT_PROFILE"


@dataclass(frozen=True)
class PlatformProfile:
    """Defaults shared by the desktop and Android builds."""

    name: str = "desktop"
    is_mobile: bool = False
    is_touch: bool = False
    compact_ui: bool = False

    # Multiplier for drag handles and their hit radii.
    touch_scale: float = 1.0

    # Window geometry. The desktop values are the historical defaults.
    minimum_window: tuple[int, int] = (760, 500)
    default_window: tuple[int, int] = (1100, 720)

    # A full-resolution 16-bit snapshot is large; phones get a shallower stack.
    max_undo_steps: int = 20

    # Live preview limits (longest side, in pixels).
    preview_coarse: int = 900
    preview_fine: int = 1400
    preview_fine_max: int = 1800

    # Compute backend: "gl" uses the desktop GLSL 3.30 shaders, "gles" requests
    # an OpenGL ES 3.0 context and the ES shader variants.
    gpu_backend: str = "gl"
    allow_gpu_pipeline: bool = True
    allow_gpu_viewport: bool = True

    @property
    def allow_gpu(self) -> bool:
        """True when both halves of the hardware-accelerated path are usable."""
        return self.allow_gpu_pipeline and self.allow_gpu_viewport

    @property
    def is_android(self) -> bool:
        """True for the mobile profile (also when set via IMAGE_EDIT_PROFILE)."""
        return self.name == "android"


DESKTOP_PROFILE = PlatformProfile()

ANDROID_PROFILE = PlatformProfile(
    name="android",
    is_mobile=True,
    is_touch=True,
    compact_ui=True,
    touch_scale=2.5,
    minimum_window=(360, 480),
    default_window=(480, 800),
    max_undo_steps=5,
    preview_coarse=640,
    preview_fine=1000,
    preview_fine_max=1280,
    gpu_backend="gles",
    allow_gpu_pipeline=True,
    allow_gpu_viewport=True,
)


def detect_profile() -> PlatformProfile:
    """Return the profile for this process."""
    override = os.environ.get(PROFILE_ENV, "").strip().lower()
    if override == "android":
        return ANDROID_PROFILE
    if override == "desktop":
        return DESKTOP_PROFILE
    if sys.platform == "android":
        return ANDROID_PROFILE
    return DESKTOP_PROFILE
