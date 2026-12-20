"""Local integration test. The camera input is always a synthetic FFmpeg video."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from check_growcam_station_cameras import isolated_app
from services import growcam as cam
from services import growcam_hub as hubs


def tick():
    with patch.object(cam, "capture_snapshot", return_value={"success": True}) as capture, \
         patch.object(cam.time, "sleep", side_effect=StopIteration):
        try:
            cam.growcam_loop()
        except StopIteration:
            pass
        return [call.kwargs for call in capture.call_args_list]


def wait_for(predicate, seconds=6):
    deadline = time.monotonic() + seconds
    while not predicate():
        assert time.monotonic() < deadline, "Kamerastatus nicht rechtzeitig erreicht"
        time.sleep(0.02)


def main():
    with isolated_app() as (app, _, _), patch.object(hubs, "_hubs", {}), \
         patch.object(cam, "enqueue_event"), patch.object(cam, "_statuses", {}):
        client = app.test_client()
        key = "camera_1"
        hub = hubs.hub_for(key)
        hub.cooldown = 0.1
        # 3.18.23 stored no separate preview flag.
        data = json.loads(cam.CONFIG_FILE.read_text())
        data["cameras"][0].pop("auto_snapshots")
        cam.CONFIG_FILE.write_text(json.dumps(data))
        assert not cam.load_config()["auto_snapshots"] and tick() == []
        assert not cam.camera_health_snapshot(now=time.time() + 7200)[0]["stale"]
        page = client.get("/pflanzenmanagement/kamera").get_data(as_text=True)
        assert 'name="auto_snapshots"' in page and 'src="/pflanzenmanagement/kamera/live.mjpg' not in page
        form = dict(camera_id=key, enabled="1", tent_id="tent_1", live_width="640", live_fps="5")
        url = "/pflanzenmanagement/kamera/konfiguration"
        client.post(url, data=dict(form, auto_snapshots="1", interval_sec="900"))
        assert cam.load_config()["auto_snapshots"]
        assert tick() == [dict(archive=False, camera_id=key)]
        cam.save_config(dict(cam.public_config(), batch_id=7, timelapse_enabled=True))
        assert tick() == [dict(archive=True, camera_id=key)]
        client.post(url, data=form)
        saved = cam.load_config()
        assert saved["interval_sec"] == 900 and saved["timelapse_enabled"] and not saved["auto_snapshots"]
        assert saved["has_rtsp_password"] and tick() == [dict(archive=True, camera_id=key)]
        health = cam.camera_health_snapshot(now=time.time() + 7200)[0]
        assert health["archive_stale"] and not health["stale"]
        print("OK – Migration, Vorschau, Zeitraffer, Formular und Alarmgrenzen")

        sample = cam.CONFIG_FILE.parent / "sample.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=640x360:rate=10", "-t", "2", "-c:v", "mpeg4",
                        str(sample)], check=True)
        starts = []

        @contextmanager
        def simulated(config):
            starts.append(time.monotonic())
            yield ["-re", "-stream_loop", "-1", "-i", str(sample)], subprocess.DEVNULL

        with patch.object(cam, "_camera_input", simulated):
            one, two = cam.mjpeg_stream(), cam.mjpeg_stream()
            try:
                assert b"image/jpeg" in next(one) and b"image/jpeg" in next(two)
                assert hub.stats()["live_clients"] == 2 and hub.stats()["rtsp_active"] == 1
                assert cam.capture_snapshot(archive=True)["success"]
                assert cam.timelapse_summary(7)["frame_count"] == 1
                assert hub.stats()["shared_captures"] == 1 and len(starts) == 1
                try:
                    cam.test_and_save_connection(saved)
                    raise AssertionError("Ein Test darf kein Livebild übernehmen.")
                except RuntimeError as error:
                    assert "Livebild" in str(error)
                two.close()
                assert hub.stats()["live_clients"] == 1
                print("OK – Zwei Zuschauer und Zeitraffer teilen einen FFmpeg-Eingang")
                # Exercise a short recording without waiting for the UI minimum of 30s.
                assert cam._recording_lock_for(key).acquire(False)
                worker = cam.threading.Thread(target=cam._recording_worker,
                                             args=(cam._stream_config(key), 7, 3))
                worker.start()
                wait_for(lambda: hub.stats()["rtsp_mode"] == "video" and hub.frame)
                assert b"image/jpeg" in next(one)
                assert cam.capture_snapshot()["success"] and len(starts) == 2
                worker.join(8)
                assert not worker.is_alive() and cam.list_recordings(camera_id=key)["total"] == 1
                assert b"image/jpeg" in next(one) and len(starts) == 3
                assert hub.stats()["shared_captures"] == 2 and hub.stats()["rtsp_errors"] == 0
                print("OK – MP4, paralleles Livebild und Foto, Rückkehr zum Livebild")
            finally:
                one.close()
                two.close()
            wait_for(lambda: not hub.producer)
            assert hub.stats()["rtsp_active"] == 0 and hub.stats()["live_clients"] == 0
            earliest = hub.next_open
            assert cam.capture_snapshot()["success"] and len(starts) == 4
            assert starts[-1] >= earliest

        def denied(args, **kw):
            kw["stderr"].write(b"401 Unauthorized")
            kw["stderr"].flush()
            return popen([sys.executable, "-c", "pass"], **kw)

        popen = subprocess.Popen
        with patch.object(cam.subprocess, "Popen", side_effect=denied) as proc:
            assert list(cam.mjpeg_stream()) == []
            wait_for(lambda: not hub.producer)
            assert cam.load_config()["auth_paused"] and tick() == []
            assert not cam.capture_snapshot()["success"] and proc.call_count == 1
            assert hub.stats()["rtsp_errors"] == 1
            assert "test-only-secret" not in str(cam.status_snapshot())
        print("OK – Freigabe, Startabstand und persistente Sperre nach 401")


if __name__ == "__main__":
    main()
