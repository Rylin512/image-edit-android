from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtGui import QSurfaceFormat

from app.core import gpu_pipeline
from app.core.gpu_pipeline import GpuPipeline, shader_source
from app.core.pipeline import ImagePipeline

FRAGMENT_SHADERS = (
    gpu_pipeline._COLOUR,
    gpu_pipeline._GREY,
    gpu_pipeline._INVERT,
    gpu_pipeline._LUT,
    gpu_pipeline._BLUR,
    gpu_pipeline._MEDIAN,
    gpu_pipeline._PIXELATE,
)


def test_desktop_shader_stays_glsl_330() -> None:
    assert shader_source(gpu_pipeline._VERTEX, "gl").startswith("#version 330 core")


def test_gles_shader_gets_the_es_header_and_precision() -> None:
    source = shader_source(gpu_pipeline._VERTEX, "gles")

    assert source.startswith("#version 300 es")
    assert "precision highp float;" in source
    assert "precision highp int;" in source
    assert "precision highp sampler2D;" in source
    assert "#version 330 core" not in source


def test_every_fragment_shader_converts_to_es() -> None:
    for fragment in FRAGMENT_SHADERS:
        converted = shader_source(fragment, "gles")

        assert converted.startswith("#version 300 es")
        assert "out vec4 fragColor;" in converted


def test_requested_format_matches_the_backend() -> None:
    desktop = GpuPipeline.requested_format("gl")
    assert desktop.renderableType() == QSurfaceFormat.RenderableType.OpenGL
    assert (desktop.majorVersion(), desktop.minorVersion()) == (3, 3)
    assert desktop.profile() == QSurfaceFormat.OpenGLContextProfile.CompatibilityProfile

    mobile = GpuPipeline.requested_format("gles")
    assert mobile.renderableType() == QSurfaceFormat.RenderableType.OpenGLES
    assert (mobile.majorVersion(), mobile.minorVersion()) == (3, 0)
    assert mobile.profile() == QSurfaceFormat.OpenGLContextProfile.NoProfile


def test_float16_upload_scales_uint16_channels() -> None:
    channels = np.array([[[0, 65535, 32768, 65535]]], dtype=np.uint16)

    halves = np.frombuffer(GpuPipeline._float16_bytes(channels), dtype=np.float16)

    assert halves[0] == 0.0
    assert halves[1] == pytest.approx(1.0, abs=1e-3)
    assert halves[2] == pytest.approx(0.5, abs=1e-3)
    assert halves[3] == pytest.approx(1.0, abs=1e-3)


def test_half_float_readback_scales_back_to_uint16() -> None:
    halves = np.array([0.0, 1.0, 0.5, 0.25], dtype=np.float16)

    channels = GpuPipeline._uint16_from_float16(halves)

    assert channels.tolist() == [0, 65535, 32768, 16384]


def test_software_pipeline_reports_no_gpu_backend(qapp) -> None:
    pipeline = ImagePipeline(prefer_gpu=False)

    assert pipeline.gpu_backend is None
    assert not pipeline.gpu_supports_deep
