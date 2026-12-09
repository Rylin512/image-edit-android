"""Android deployment entry point.

``pyside6-android-deploy`` requires the application's entry file to be named
``main.py`` at the project root. Desktop users keep using ``python -m app``;
this module only forwards to the same bootstrap.
"""

from __future__ import annotations

from app.main import main

if __name__ == "__main__":
    raise SystemExit(main())
