"""Synthetic videos only: moving noise, some frames blurred on purpose."""

import struct
from datetime import date

import cv2
import numpy as np
import pytest

from mapping.capture import list_photos, load_photo, read_info
from tools import video_frames


def make_video(path, seconds=3.0, fps=10, blurred=(), size=(320, 240)):
    texture = np.random.default_rng(0).integers(0, 255, (size[1], size[0] * 3, 3), np.uint8)
    texture = cv2.GaussianBlur(texture, (0, 0), 1.5)
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(round(seconds * fps)):
        frame = texture[:, i * 4 : i * 4 + size[0]].copy()
        cv2.rectangle(frame, (0, 0), (40, 40), (0, 0, 8 * i), -1)  # the red level says which frame it is
        out.write(cv2.GaussianBlur(frame, (0, 0), 6) if i in blurred else frame)
    out.release()
    return path


def which(path):
    return round(load_photo(path)[10:30, 10:30, 0].mean() / 8)


def set_mvhd(path, seconds_since_1904):
    data = bytearray(path.read_bytes())
    at = data.index(b"mvhd") + 8
    data[at : at + 4] = struct.pack(">I", seconds_since_1904)
    path.write_bytes(data)


def test_keeps_the_sharpest_frame_of_each_part(tmp_path):
    video = make_video(tmp_path / "v.mp4", blurred=[i for i in range(30) if i % 5 != 2])
    video_frames.extract(video, tmp_path / "out", per_second=2, filmed_on="2026-12-26")
    kept = list_photos(tmp_path / "out")
    assert len(kept) == 6
    assert [which(p) for p in kept] == pytest.approx([2, 7, 12, 17, 22, 27], abs=1)


def test_names_sort_in_time_order_and_say_the_time(tmp_path):
    video = make_video(tmp_path / "v.mp4")
    video_frames.extract(video, tmp_path / "out", per_second=2, filmed_on="2026-12-26")
    names = [p.name for p in list_photos(tmp_path / "out")]
    seconds = [float(n.removeprefix("video-").removesuffix("s.jpg")) for n in names]
    assert seconds == sorted(seconds) and seconds[0] < 0.5 and 2.5 <= seconds[-1] < 3


def test_frames_carry_the_day_and_nothing_else(tmp_path):
    video = make_video(tmp_path / "v.mp4", seconds=1)
    video_frames.extract(video, tmp_path / "out", filmed_on="2026-12-26")
    info = read_info(list_photos(tmp_path / "out")[0])
    assert info.taken_on == "2026-12-26"
    assert (info.focal_px, info.camera_model, info.lat, info.lon) == (None, None, None, None)


def test_day_comes_from_the_video_in_local_time(tmp_path, monkeypatch):
    monkeypatch.setattr(video_frames, "local_day", lambda utc: utc.date())
    video = make_video(tmp_path / "v.mp4", seconds=1)
    set_mvhd(video, int((date(2026, 12, 25) - date(1904, 1, 1)).days * 86400 + 3600))
    assert video_frames.day_in(video) == "2026-12-25"


def test_the_day_is_not_read_from_picture_data(tmp_path, monkeypatch):
    monkeypatch.setattr(video_frames, "local_day", lambda utc: utc.date())
    video = make_video(tmp_path / "v.mp4", seconds=1)
    set_mvhd(video, int((date(2026, 12, 25) - date(1904, 1, 1)).days * 86400 + 3600))
    data = b"mvhd" + struct.pack(">II", 0, int((date(2009, 1, 1) - date(1904, 1, 1)).days * 86400))
    pictures = struct.pack(">I4s", 8 + len(data), b"mdat") + data
    video.write_bytes(video.read_bytes() + pictures)  # phones that write the header first
    assert video_frames.day_in(video) == "2026-12-25"
    video.write_bytes(pictures)
    assert video_frames.day_in(video) is None


def test_video_without_a_day_asks_for_it(tmp_path):
    video = make_video(tmp_path / "v.mp4", seconds=1)
    set_mvhd(video, 0)
    with pytest.raises(ValueError, match="--filmed-on"):
        video_frames.extract(video, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_never_mixes_with_photos_that_are_already_there(tmp_path):
    video = make_video(tmp_path / "v.mp4", seconds=1)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "a.jpg").touch()
    with pytest.raises(FileExistsError):
        video_frames.extract(video, tmp_path / "out", filmed_on="2026-12-26")


def test_a_file_that_is_no_video(tmp_path):
    (tmp_path / "v.mp4").write_bytes(b"not a video")
    with pytest.raises(ValueError, match="can't be read"):
        video_frames.extract(tmp_path / "v.mp4", tmp_path / "out", filmed_on="2026-12-26")
