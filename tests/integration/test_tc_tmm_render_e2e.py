"""End to end through the real Remotion service (services/video): TC-TMM-03, -04, -16, -18 on rendered files.

Marked `render`: it needs MinIO, node with the service installed (`npm ci` in services/video) and a Chrome Headless
Shell. Set REMOTION_BROWSER_EXECUTABLE to run it; without it the tests are skipped (CI has no Chrome).
"""
import copy
import io
import json
import os
import socket
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

import pytest
import soundfile as sf
from PIL import Image
from tourmind_common import keys
from tourmind_common.storage import client_from_env

from tests.support.audio import SR, make_song
from worker.montage import poster
from worker.montage.audio import AudioPlan, measure_loudness, normalise_audio
from worker.montage.props import build_props, timeline_beats
from worker.montage.render_client import RenderError, render
from worker.montage.tools import bin_path, ffmpeg, probe

pytestmark = [pytest.mark.render, pytest.mark.integration]

REPO = Path(__file__).resolve().parents[2]
VIDEO_DIR = REPO / "services" / "video"
CHROME = os.environ.get("REMOTION_BROWSER_EXECUTABLE")
FPS, W, H = 30, 1080, 1920
COLOURS = {"red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255)}
ORANGE = (255, 140, 0)

if not CHROME or not Path(CHROME).is_file() or not (VIDEO_DIR / "node_modules" / "remotion").is_dir():
    pytest.skip("needs REMOTION_BROWSER_EXECUTABLE and `npm ci` in services/video", allow_module_level=True)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    port = free_port()
    log = (tmp_path_factory.mktemp("video") / "service.log").open("w")
    env = {**os.environ, "PORT": str(port), "FFMPEG_BIN": bin_path("ffmpeg"), "FFPROBE_BIN": bin_path("ffprobe")}
    proc = subprocess.Popen(["node", "server.js"], cwd=VIDEO_DIR, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{base}/health", timeout=1).read()
            break
        except OSError:
            time.sleep(0.25)
    else:
        proc.kill()
        pytest.fail("the video service did not start")
    yield base
    proc.terminate()
    proc.wait(10)
    log.close()


@pytest.fixture(scope="module")
def mc():
    client = client_from_env()
    for bucket in ("renders", "derived"):
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
    return client


def coloured_piece(path: Path, colour: str, seconds=3.0) -> Path:
    ffmpeg("-f", "lavfi", "-i", f"color=c={colour}:s={W}x{H}:r={FPS}:d={seconds}", "-c:v", "libx264", "-preset",
           "ultrafast", "-pix_fmt", "yuv420p", "-an", str(path))
    return path


def put(mc, bucket, key, path: Path, ctype):
    mc.fput_object(bucket, key, str(path), content_type=ctype)


def fetch(mc, bucket, key, dst: Path) -> Path:
    mc.fget_object(bucket, key, str(dst))
    return dst


def centre_colour(video: Path, index: int, tmp: Path):
    png = tmp / f"f{index}.png"
    ffmpeg("-i", str(video), "-vf", f"select=eq(n\\,{index})", "-frames:v", "1", str(png))
    return Image.open(png).convert("RGB").getpixel((W // 2, H // 2))


def near(a, b, tol=70):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def tag_keys(info: dict) -> set[str]:
    keys_ = set(info["format"].get("tags", {}))
    for s in info["streams"]:
        keys_ |= set(s.get("tags", {}))
    return {k.lower() for k in keys_}


@pytest.fixture(scope="module")
def clip(service, mc, tmp_path_factory):
    """A 5 s, 9:16 clip: red, green, photo (orange), blue, with a normalised studio-song soundtrack."""
    tmp = tmp_path_factory.mktemp("clip")
    concert, edl_id = str(uuid.uuid4()), str(uuid.uuid4())
    song = tmp / "song.wav"
    sf.write(song, make_song(seed=8, duration_s=20.0), SR)
    audio = normalise_audio(song, tmp / "audio.wav", AudioPlan("studio", "x", None, 3.0, 5.0))
    audio_key = keys.render_key(concert, str(uuid.uuid4()), "wav")
    put(mc, "renders", audio_key, audio, "audio/wav")

    photo_id = str(uuid.uuid4())
    photo = tmp / "photo.jpg"
    Image.new("RGB", (1600, 1200), ORANGE).save(photo, quality=95)
    photo_key = keys.media_derived_key(concert, photo_id, "photo.jpg")
    put(mc, "derived", photo_key, photo, "image/jpeg")

    drifting = [round(sum(1.0 + 0.02 * i for i in range(n)), 4) for n in range(12)]  # downbeats, not a fixed BPM
    beats = timeline_beats(drifting, 0.0, 5.0)
    edl = json.loads((REPO / "contracts/json/examples/edl.valid.json").read_text("utf-8"))
    edl["concert_id"] = concert
    base_video = edl["shots"][0]
    layout = [("red", 0.0), ("green", beats[1] + 0.04), ("photo", beats[2] - 0.03), ("blue", beats[3] + 0.02)]
    shots, cuts = [], {}
    for i, (what, start) in enumerate(layout):
        if what == "photo":
            shots.append({**copy.deepcopy(edl["shots"][1]), "media_id": photo_id, "start_s": start})
        else:
            piece = coloured_piece(tmp / f"{what}.mp4", what)
            cuts[i] = keys.cut_key(concert, edl_id, i)
            put(mc, "renders", cuts[i], piece, "video/mp4")
            shots.append({**copy.deepcopy(base_video), "media_id": str(uuid.uuid4()), "start_s": start})
    edl["shots"] = shots
    edl["cards"] = {"outro": {"lines": ["Ecou · Artist X", "Cluj · 27.02.2027"], "duration_s": 1.0}}
    props = build_props(edl, cut_keys=cuts, photo_keys={photo_id: f"derived/{photo_key}"}, audio_key=audio_key,
                        audio_duration_s=5.0, timeline_beat_times=beats)
    out_key = keys.render_key(concert, str(uuid.uuid4()), "mp4")
    started = time.perf_counter()
    result = render("video", props, f"renders/{out_key}", base_url=service, timeout=600)
    result["seconds"] = time.perf_counter() - started
    return {"props": props, "result": result, "out": fetch(mc, "renders", out_key, tmp / "out.mp4"), "tmp": tmp,
            "layout": [w for w, _ in layout]}


def test_render_returns_the_stored_file_and_its_dimensions(clip, mc):
    r = clip["result"]
    assert (r["width"], r["height"]) == (W, H)
    assert r["duration_s"] == pytest.approx(5.0, abs=0.1)
    assert mc.stat_object("renders", r["key"]).size > 0


def test_rendered_file_is_h264_aac_9_16_30fps(clip):
    info = probe(clip["out"])
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (video["codec_name"], video["width"], video["height"], video["r_frame_rate"]) == ("h264", W, H, "30/1")
    assert audio["codec_name"] == "aac"
    assert float(info["format"]["duration"]) == pytest.approx(5.0, abs=0.1)


def test_tc_tmm_18_render_has_no_date_or_location_metadata(clip):
    found = tag_keys(probe(clip["out"]))
    assert "creation_time" not in found
    assert not [k for k in found if k.startswith(("location", "com.apple", "date"))], found


def test_tc_tmm_16_rendered_loudness(clip):
    lufs, peak = measure_loudness(clip["out"])
    assert lufs == pytest.approx(-14.0, abs=1.0)
    assert peak <= -1.0


def test_tc_tmm_03_each_shot_starts_exactly_on_its_frame(clip):
    shots, tmp = clip["props"]["shots"], clip["tmp"]
    expected = {"red": COLOURS["red"], "green": COLOURS["green"], "photo": ORANGE, "blue": COLOURS["blue"]}
    for k, (shot, name) in enumerate(zip(shots, clip["layout"])):
        f = shot["start_frame"]
        assert near(centre_colour(clip["out"], f, tmp), expected[name]), f"frame {f} should show {name}"
        if k:  # the frame before is still the previous shot: the cut is on the frame, not a frame early or late
            prev = expected[clip["layout"][k - 1]]
            assert near(centre_colour(clip["out"], f - 1, tmp), prev), f"frame {f - 1} should still show the previous shot"


def test_outro_card_covers_the_last_second(clip):
    png = clip["tmp"] / "end.png"
    ffmpeg("-sseof", "-0.1", "-i", str(clip["out"]), "-frames:v", "1", str(png))
    px = Image.open(png).convert("RGB").getpixel((W // 2, 100))
    # the card is a dark translucent panel over the last shot (pure blue): the top of the frame is far darker than blue
    assert px[2] < 120


def test_tc_tmm_04_poster_is_1080x1350_jpeg_without_metadata(service, mc, tmp_path):
    concert, media = str(uuid.uuid4()), str(uuid.uuid4())
    photo = tmp_path / "p.jpg"
    Image.new("RGB", (1400, 1750), (30, 90, 160)).save(photo, quality=95)
    image_key = keys.media_derived_key(concert, media, "photo.jpg")
    put(mc, "derived", image_key, photo, "image/jpeg")
    source = poster.choose_source([poster.PosterCandidate(media, "photo", 0.8, 1, f"derived/{image_key}")])
    out_key = keys.render_key(concert, str(uuid.uuid4()), "jpg")
    request = poster.build_request(source, tour_name="Ecou", city="Cluj-Napoca", date_label="27.02.2027",
                                   output_key=out_key)

    result = render(request["kind"], request["props"], request["output_key"], base_url=service, timeout=300)

    assert (result["width"], result["height"]) == (1080, 1350)
    image = Image.open(fetch(mc, "renders", result["key"], tmp_path / "poster.jpg"))
    assert (image.format, image.size) == ("JPEG", (1080, 1350))
    assert not image.getexif()  # no EXIF at all, hence no GPS or date
    assert near(image.getpixel((540, 200)), (30, 90, 160), tol=40)  # the fan's photo fills the poster
    bottom = [image.getpixel((x, y)) for y in range(1000, 1300, 6) for x in range(60, 1000, 6)]
    assert any(min(p) > 200 for p in bottom)  # the white text lines (tour, city, date) are drawn


def test_bad_requests_are_rejected_with_a_message(service):
    with pytest.raises(RenderError, match="400"):
        render("nonsense", {}, "renders/x.mp4", base_url=service, timeout=30)
    with pytest.raises(RenderError, match="400.*bucket"):
        render("poster", {"image": {"key": "no-bucket-separator"}}, "renders/x.jpg", base_url=service, timeout=30)
    with pytest.raises(RenderError, match="400"):
        render("video", {"fps": 30}, "renders/x.mp4", base_url=service, timeout=30)
