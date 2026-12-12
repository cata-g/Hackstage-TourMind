"""TC-TMM-17 · TMM-09: pieces are cut from the ORIGINALS, frame-accurate, no audio, right crop (11 §10.1)."""
import io
import json
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest
from PIL import Image

from worker.montage.precut import MediaSource, cut_shot, delete_cuts, geometry_filter, precut_edl
from worker.montage.tools import bin_path, display_size, ffmpeg, probe

FPS = 30
CONCERT, EDL_ID = str(uuid.uuid4()), str(uuid.uuid4())
RED, GREEN, BLUE, YELLOW = (255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 0)


def colour_source(path: Path, w=1280, h=720, with_audio=True, rotate: int | None = None) -> Path:
    """Four 1 s segments red, green, blue, yellow at 30 fps, optionally with a sine track."""
    parts = "".join(f"color=c={c}:s={w}x{h}:d=1:r={FPS}[v{i}];" for i, c in enumerate(("red", "green", "blue", "yellow")))
    graph = parts + "[v0][v1][v2][v3]concat=n=4:v=1:a=0,format=yuv420p[v]"
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-filter_complex", graph]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=4"]
    cmd += ["-map", "[v]"] + (["-map", "0:a", "-c:a", "aac"] if with_audio else []) + [
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    if rotate is not None:  # same pixels, but flagged to be displayed rotated (a phone held upright)
        rotated = path.with_name("rot_" + path.name)
        subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-display_rotation:v:0", str(rotate),
                        "-i", str(path), "-c", "copy", str(rotated)], check=True, capture_output=True)
        return rotated
    return path


def banded_source(path: Path, w: int, h: int, band: tuple[int, int, int, int]) -> Path:
    """A green picture with a white band `(x, y, w, h)`, 2 s long."""
    x, y, bw, bh = band
    graph = f"color=c=green:s={w}x{h}:d=2:r={FPS},drawbox=x={x}:y={y}:w={bw}:h={bh}:color=white:t=fill,format=yuv420p"
    subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-f", "lavfi", "-i", graph,
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
                   check=True, capture_output=True)
    return path


def frame_at(video: Path, index: int) -> Image.Image:
    png = video.with_suffix(f".{index}.png")
    ffmpeg("-i", str(video), "-vf", f"select=eq(n\\,{index})", "-frames:v", "1", str(png))
    return Image.open(png).convert("RGB")


def near(pixel, colour, tol=40):
    return all(abs(a - b) <= tol for a, b in zip(pixel, colour))


@pytest.fixture(scope="module")
def landscape(tmp_path_factory):
    return colour_source(tmp_path_factory.mktemp("src") / "landscape.mp4")


def test_tc_tmm_17_piece_is_frame_accurate_and_starts_on_the_requested_frame(landscape, tmp_path):
    out = cut_shot(landscape, tmp_path / "p.mp4", src_in_s=2.0, duration_s=1.0, width=1080, height=1920)
    video = next(s for s in probe(out)["streams"] if s["codec_type"] == "video")
    assert int(video["nb_frames"]) == 30  # exactly round(1.0 * 30)
    assert (video["width"], video["height"], video["codec_name"]) == (1080, 1920, "h264")
    assert video["r_frame_rate"] == "30/1"
    first, last = frame_at(out, 0), frame_at(out, 29)
    centre = (540, 960)
    assert near(first.getpixel(centre), BLUE) and near(last.getpixel(centre), BLUE)  # no frame from the neighbours


def test_tc_tmm_17_piece_has_no_audio_and_no_metadata(landscape, tmp_path):
    out = cut_shot(landscape, tmp_path / "p.mp4", src_in_s=0.5, duration_s=0.7, width=1080, height=1920)
    info = probe(out)
    assert [s["codec_type"] for s in info["streams"]] == ["video"]  # the source had a sine track
    assert int(next(iter(info["streams"]))["nb_frames"]) == 21
    assert "creation_time" not in info["format"].get("tags", {})


@pytest.mark.parametrize("src_in,duration", [(0.0, 0.5), (3.5, 0.5), (1.25, 1.5)])
def test_pieces_at_the_edges_keep_their_exact_length(landscape, tmp_path, src_in, duration):
    out = cut_shot(landscape, tmp_path / "p.mp4", src_in_s=src_in, duration_s=duration, width=1080, height=1920)
    assert int(next(s for s in probe(out)["streams"] if s["codec_type"] == "video")["nb_frames"]) == round(duration * FPS)


def test_a_shot_that_runs_past_the_end_of_the_source_is_an_error(landscape, tmp_path):
    with pytest.raises(RuntimeError):
        cut_shot(landscape, tmp_path / "p.mp4", src_in_s=3.8, duration_s=1.0, width=1080, height=1920)


def test_landscape_source_is_centre_cropped_to_9_16(tmp_path):
    src = banded_source(tmp_path / "land.mp4", 1280, 720, band=(0, 0, 64, 720))  # white band on the left edge
    out = cut_shot(src, tmp_path / "p.mp4", src_in_s=0.0, duration_s=1.0, width=1080, height=1920)
    frame = frame_at(out, 3)
    assert frame.size == (1080, 1920)
    assert near(frame.getpixel((10, 960)), GREEN)  # the edge band is cropped away
    assert near(frame.getpixel((540, 960)), GREEN)


def test_portrait_source_gets_a_blurred_background_in_16_9(tmp_path):
    src = banded_source(tmp_path / "port.mp4", 720, 1280, band=(0, 0, 720, 64))  # white band across the top
    out = cut_shot(src, tmp_path / "p.mp4", src_in_s=0.0, duration_s=1.0, width=1920, height=1080)
    frame = frame_at(out, 3)
    assert frame.size == (1920, 1080)
    assert near(frame.getpixel((960, 20)), (255, 255, 255), tol=30)  # the whole picture is kept in the middle
    assert not near(frame.getpixel((50, 20)), (255, 255, 255), tol=60)  # the sides are the enlarged, blurred copy
    assert near(frame.getpixel((50, 540)), GREEN, tol=60)


def test_geometry_choice():
    assert "boxblur" in geometry_filter(720, 1280, 1920, 1080)
    assert "boxblur" not in geometry_filter(1280, 720, 1080, 1920)
    assert "boxblur" not in geometry_filter(1280, 720, 1920, 1080)
    assert "boxblur" not in geometry_filter(720, 1280, 1080, 1920)


def test_rotation_is_applied_before_cropping(tmp_path):
    rotated = colour_source(tmp_path / "land.mp4", w=1280, h=720, with_audio=False, rotate=90)
    assert display_size(rotated) == (720, 1280)  # stored landscape, displayed upright
    out = cut_shot(rotated, tmp_path / "p.mp4", src_in_s=0.0, duration_s=0.5, width=1080, height=1920)
    assert (probe(out)["streams"][0]["width"], probe(out)["streams"][0]["height"]) == (1080, 1920)


class FakeMinio:
    """Records what the montage downloads and uploads."""

    def __init__(self, files: dict[tuple[str, str], Path]):
        self.files, self.gets, self.puts, self.removed = files, [], {}, []

    def fget_object(self, bucket, key, dst):
        self.gets.append((bucket, key))
        shutil.copy(self.files[(bucket, key)], dst)

    def fput_object(self, bucket, key, src, content_type=None):
        self.puts[(bucket, key)] = Path(src).read_bytes()

    def remove_object(self, bucket, key):
        self.removed.append((bucket, key))


def test_tc_tmm_17_pieces_come_from_the_originals_in_raw(landscape, tmp_path):
    m1, m2 = str(uuid.uuid4()), str(uuid.uuid4())
    other = colour_source(tmp_path / "other.mp4", with_audio=False)
    mc = FakeMinio({("raw", f"concerts/{CONCERT}/media/{m1}.mov"): landscape,
                    ("raw", f"concerts/{CONCERT}/media/{m2}.mp4"): other})
    edl = json.loads((Path(__file__).resolve().parents[2] / "contracts/json/examples/edl.valid.json").read_text("utf-8"))
    edl["concert_id"] = CONCERT
    video = {"kind": "video", "slots": [0], "section": "chorus", "start_s": 0.0, "duration_s": 1.0, "effect": "none"}
    edl["shots"] = [video | {"media_id": m1, "src_in_s": 0.0},
                    {"kind": "photo", "media_id": str(uuid.uuid4()), "slots": [1], "section": "chorus",
                     "start_s": 1.0, "duration_s": 0.5, "src_in_s": None, "effect": "ken_burns"},
                    video | {"media_id": m2, "src_in_s": 2.0, "start_s": 1.5},
                    video | {"media_id": m1, "src_in_s": 1.0, "start_s": 2.5}]
    sources = {m1: MediaSource(f"concerts/{CONCERT}/media/{m1}.mov"), m2: MediaSource(f"concerts/{CONCERT}/media/{m2}.mp4")}

    cuts = precut_edl(mc, edl, edl_id=EDL_ID, media=sources, work_dir=tmp_path / "work")

    assert sorted(cuts) == [0, 2, 3]  # the photo shot is not cut
    assert cuts[0] == f"concerts/{CONCERT}/cuts/{EDL_ID}/0.mp4"
    assert {b for b, _ in mc.gets} == {"raw"}  # originals, never `derived` proxies
    assert len(mc.gets) == 2  # an original used by two shots is downloaded once
    assert set(mc.puts) == {("renders", k) for k in cuts.values()}
    for (_, key), data in mc.puts.items():
        piece = tmp_path / "check.mp4"
        piece.write_bytes(data)
        assert probe(piece)["streams"][0]["width"] == 1080

    delete_cuts(mc, cuts)
    assert sorted(mc.removed) == sorted(("renders", k) for k in cuts.values())
