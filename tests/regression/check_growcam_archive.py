"""Local end-to-end archive test, including real FFmpeg and ffprobe. No camera access."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from check_growcam_station_cameras import isolated_app, cam, camera


def image(batch, name, timestamp, shade, key="camera_1"):
    path = cam._batch_dir(batch, key) / ("frame-" + name + ".jpg")
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (192, 108), (shade, shade, shade)).save(path)
    when = datetime.fromisoformat(timestamp).timestamp()
    os.utime(path, (when, when))
    return path


def main():
    os.environ["TZ"] = "Europe/Berlin"
    time.tzset()
    with isolated_app() as (app, _, permissions), patch.object(cam, "enqueue_event"), \
         patch.object(camera, "get_batch", side_effect=lambda n: {"id": n} if n in (1, 2) else None):
        cam.save_config(dict(cam.public_config(), batch_id=1, timelapse_enabled=True))
        cam.create_camera(dict(host="192.168.10.13", tent_id="tent_2", enabled=True, batch_id=2))
        client = app.test_client()
        cam_id = "camera_1"
        export = "/pflanzenmanagement/kamera/zeitraffer"
        page = "/pflanzenmanagement/zeitraffer"
        delete = "/pflanzenmanagement/kamera/zeitraffer-bilder/2/loeschen"
        client.post(page + "/konfiguration", data=dict(
            camera_id=cam_id, batch_id=1, timelapse_interval_sec=3600, timelapse_start_time="08:15",
            retention_days=30, video_retention_count=25))
        saved = cam.load_config()
        assert saved["timelapse_start_time"] == "08:15"
        now = datetime(2026, 12, 24, 13, 30)
        plan = cam.timelapse_schedule_snapshot(saved, now=now.timestamp())
        assert datetime.fromtimestamp(plan["next_capture_at"]) == now.replace(hour=14, minute=15)

        before = image(2, "before", "2026-03-28T23:59:59", 0)
        first = image(2, "z", "2026-03-29T00:00:00", 40)
        second = image(2, "a", "2026-03-29T23:59:59", 120)
        last = image(2, "b", "2026-03-30T23:59:59", 200)
        after = image(2, "after", "2026-03-31T00:00:00", 255)
        other_batch = image(1, "z", "2026-03-29T11:00:00", 80)
        other_camera = image(2, "z", "2026-03-29T11:00:00", 80, "camera_2")
        opts = dict(start_date="2026-03-29", end_date="2026-03-30")
        assert cam.list_timelapse_frames(2, **opts)["total"] == 3
        assert cam.list_timelapse_frames(2, end_date=opts["start_date"])["total"] == 3
        assert cam.list_timelapse_frames(2, start_date=opts["end_date"])["total"] == 2
        assert cam.timelapse_frame_days(2)["2026-03-29"] == 2
        assert not cam.start_timelapse_render(dict(start_date="2026-03-31"), batch_id=2)["success"]
        assert not cam.start_timelapse_render(dict(end_date="2026-02-31"), batch_id=2)["success"]
        assert not cam.start_timelapse_render(dict(start_date="2026-04-02", end_date="2026-03-30"), batch_id=2)["success"]
        assert not cam._timelapse_lock_for(cam_id).locked()
        form = dict(opts, batch_id=2, camera_id=cam_id, video_width=960, video_fps=15, video_crf=23)
        assert client.post(export, data=dict(form, batch_id="invalid")).status_code == 400
        assert client.get(page, query_string=dict(opts, batch_id=2, frames=1, camera_id=cam_id)).status_code == 200
        assert client.post(export, data=form).status_code == 302
        extra = image(2, "later", "2026-03-29T16:00:00", 90)
        deadline = time.monotonic() + 15
        while cam.status_snapshot()["timelapse_rendering"]:
            assert time.monotonic() < deadline
            time.sleep(.02)
        status = cam.status_snapshot()
        assert not status["timelapse_error"], status["timelapse_error"]
        assert status["timelapse_processed_frames"] == 3 and status["timelapse_progress"] == 100
        assert cam.public_config()["batch_id"] == 1 and not cam.timelapse_summary(1)["latest_video"]
        movie = first.parent / cam.timelapse_summary(2)["latest_video"]
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "stream=nb_frames,r_frame_rate", "-of", "json", movie]))
        assert probe["streams"][0] == {"nb_frames": "3", "r_frame_rate": "15/1"}
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-i", movie, "-vf", "scale=1:1",
                                          "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"])
        assert len(pixels) == 3 and all(abs(x-y) < 18 for x, y in zip(pixels, [40, 120, 200])), pixels
        assert not list(first.parent.glob("*.ffconcat"))
        print("OK – 3 Bilder in richtiger Reihenfolge, Ortszeit, Sommerzeitwechsel, fremder Durchgang")

        thumb = cam.resolve_timelapse_frame(2, first.name, thumbnail=True)
        args = dict(opts, camera_id=cam_id, filename=[first.name, second.name], confirmed="1")
        permissions.remove("plants.edit")
        assert client.post(delete, data=args).status_code == 403
        permissions.append("plants.edit")
        client.post(delete, data=dict(args, confirmed="0"))
        client.post(delete, data=dict(args, filename=[first.name, "../frame-z.jpg"]))
        client.post(delete, data=dict(args, filename=[first.name, "frame-missing.jpg"]))
        with cam._timelapse_lock_for(cam_id):
            client.post(delete, data=args)
        assert first.exists() and thumb.exists() and second.exists()
        result = client.post(delete, data=args)
        assert result.status_code == 302 and "start_date=2026-03-29" in result.location
        assert not any(f.exists() for f in (first, second, thumb))
        assert all(f.exists() for f in (before, extra, last, after, movie, other_camera, other_batch))
        print("OK – Mehrfachauswahl, Rechte, Bestätigung, Archivschutz und Vorschauen")


if __name__ == "__main__":
    main()
