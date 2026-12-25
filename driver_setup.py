"""Read-only virtual display readiness check used by Setup."""
import time

from display_backend import MultipleVirtualDisplays

# Written by NearFar 0.1.0-0.1.2 around driver installation. Kept only so a
# leftover record still selects the data folder that owns it.
SNAPSHOT = 'driver-install-home.json'


def check_driver_display(backend, *, wait=time.sleep):
    """Wait for a usable CCD route; default_remote_profile uses VALIDATE, not APPLY."""
    for attempt in range(8):
        try:
            backend.default_remote_profile()
            return
        except (OSError, ValueError, RuntimeError) as exc:
            if attempt == 7:
                if isinstance(exc, MultipleVirtualDisplays):
                    raise
                raise RuntimeError('Windows did not expose a usable virtual display.') from exc
            wait(0.5)
