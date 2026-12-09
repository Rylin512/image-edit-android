"""Android-only helpers.

Everything here is imported lazily from the platform layer, so desktop builds
never touch JNI and the test suite keeps running without a device.
"""
