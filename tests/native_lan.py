# SPDX-License-Identifier: GPL-3.0-only
"""Test the actual KDE LAN plugin with a freshly generated Orbit identity."""
from multiprocessing import Process
import os
import socket
import time
from unittest.mock import patch

from orbit.direct import DirectClient
from orbit.service import serve, runtime
from orbit.wire import Network
from transfer import check


def run():
    announce = Network.announce
    with patch.object(Network, "announce", lambda self: announce(self, "127.0.0.1")):
        serve()


if __name__ == "__main__":
    assert os.environ.get("ORBIT_TEST_ISOLATED") and os.environ.get("ORBIT_TEST_LAN")
    assert all(name == "lo" for _, name in socket.if_nameindex())
    engine = Process(target=run)
    engine.start()
    try:
        for _ in range(100):
            if (runtime()/"control").is_socket():
                break
            time.sleep(.05)
        assert engine.is_alive() and (runtime()/"control").is_socket()
        if os.environ.get("ORBIT_TEST_VOLUME"):
            import volume
            volume.check(DirectClient())
        else:
            from media import main
            check(DirectClient())
            main(DirectClient())
    finally:
        engine.terminate()
        engine.join()
