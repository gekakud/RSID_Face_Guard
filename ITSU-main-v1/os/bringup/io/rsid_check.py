"""ITSU bring-up: RealSense ID F450 smoke test (device info + one preview frame).
Run on the unit after `itsu-io rsid on`, using the face-guard app's venv:
  cd ~/RSID_Face_Guard && LD_LIBRARY_PATH=$PWD/rpi_py_build_lib .venv/bin/python rsid_check.py /tmp/f450.ppm
Prints device type, firmware, serial, device config and user count, then grabs ~30 preview
frames and saves the first as a PPM. Needs the udev rule deploy/99-realsense-id.rules for preview.
"""
import sys, time, threading
import numpy as np
import rsid_py

out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/f450.ppm"
print("rsid_py", rsid_py.__version__)
devs = rsid_py.discover_devices(); print("devices:", devs)
port = devs[0] if devs else "/dev/ttyACM0"
dt = rsid_py.discover_device_type(port); print("device type:", dt)

with rsid_py.DeviceController(port) as d:
    print("ping:", d.ping())
    print("firmware:", d.query_firmware_version())
    print("serial:", d.query_serial_number())

with rsid_py.FaceAuthenticator(dt, port) as f:
    cfg = f.query_device_config()
    print("config:", {k: str(getattr(cfg, k)) for k in dir(cfg) if not k.startswith("_")})
    print("users enrolled:", f.query_number_of_users())

got, done = {}, threading.Event()
def on_image(img):
    got["n"] = got.get("n", 0) + 1
    if "arr" not in got:
        a = np.asarray(memoryview(img.get_buffer()), dtype=np.uint8)
        got["arr"] = a.reshape((img.height, img.width, -1)).copy()
    if got["n"] >= 30:
        done.set()

pc = rsid_py.PreviewConfig(); pc.device_type = dt; pc.camera_number = -1
pc.preview_mode = rsid_py.PreviewMode.MJPEG_720P
p = rsid_py.Preview(pc)
t0 = time.time(); p.start(preview_callback=on_image, snapshot_callback=None)
done.wait(15); dt_s = time.time() - t0; p.stop()
n = got.get("n", 0)
print(f"preview: {n} frames in {dt_s:.1f} s")
if "arr" in got:
    a = got["arr"]; print("frame shape:", a.shape, "mean:", round(float(a.mean()), 1))
    h, w = a.shape[:2]
    with open(out, "wb") as fh:
        fh.write(f"P6 {w} {h} 255\n".encode()); fh.write(a[:, :, :3].tobytes())
    print("saved", out)
