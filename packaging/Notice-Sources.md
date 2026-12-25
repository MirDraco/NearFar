Runtime notices used by build_app.py

- Python-LICENSE.txt comes from the exact build interpreter (sys.base_prefix).
- PyInstaller-COPYING.txt comes from the installed and pinned PyInstaller wheel.
- The dependency texts here are preserved from the cpython-build-standalone source for build 20261021: https://github.com/astral-sh/python-build-standalone/tree/20261021
- tk-LICENSE.txt is read from the Tk 9 library bundled in the build interpreter.
- libtommath-LICENSE.txt is the upstream license for the libtommath.dll shipped with Tcl: https://github.com/libtom/libtommath
- Microsoft-Runtime-NOTICE.txt identifies the Microsoft runtime files collected by the build.
- installer/notices covers Inno Setup. NearFar 0.1.3 and later ship no display driver or driver installation utility.

Recheck the runtime notices when changing the build interpreter or toolchain. Bundle the notices with the binaries, not just a link to a remote page.
