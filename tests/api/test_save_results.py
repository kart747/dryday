"""tools/save_results.py against the real API, with a stand-in for the pipeline. SYNTHETIC photos.

The tests are here and not in tests/tools/ because they use the API fixtures.
"""

import io
import json

import pytest
from PIL import Image

from core.types import MESSAGE_DRAIN, MESSAGE_REFUSED, LocalizeResult, Quality
from tools import save_results as tool
from tools.paint_water import MADE_BY

PX = [[10.0, 20.0], [300.0, 20.0], [300.0, 400.0]]


@pytest.fixture
def out(tmp_path):
    """A page that already holds one older result."""
    folder = tmp_path / "saved"
    folder.mkdir()
    (folder / "old.jpg").write_bytes(b"old")
    (folder / "keep.txt").write_text("not ours")
    (folder / "results.json").write_text('[{"photo": "old.jpg"}]')
    return folder


@pytest.fixture
def client(make_client, add_map, monkeypatch):
    """The API with one map. It finds a drain in every photo that is not black."""
    add_map("lane01")

    def localize(image, bundle, focal_px=None):
        common = {"result_id": "r_1", "map": bundle.info, "quality": Quality(inliers=5)}
        if image.max() == 0:
            return LocalizeResult(
                status="refused", reason="too_few_inliers", message=MESSAGE_REFUSED, **common
            )
        drain = {"id": "drain-03", "outline_px": PX, "danger_zone_px": PX, "direction": "ahead"}
        return LocalizeResult(status="located", message=MESSAGE_DRAIN, hazards=[drain], **common)

    monkeypatch.setattr("locate.pipeline.localize", localize)
    return make_client()


def write_photo(path, size=(3000, 2000), colour=(90, 120, 150), tags=()):
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways, so upright it is 2000 x 3000
    exif.get_ifd(0x8825).update({1: "N", 2: (12.0, 58.0, 12.0)})  # GPS
    for tag, value in tags:
        exif[tag] = value
    path.parent.mkdir(exist_ok=True)
    Image.new("RGB", size, colour).save(path, exif=exif, comment=b"secret")
    return path


def listed(out):
    return json.loads((out / "results.json").read_text(encoding="utf-8"))


def files(out):
    return {p.name: p.read_bytes() for p in out.iterdir()}


def test_saves_the_answer_with_the_upright_size(client, out, tmp_path):
    photo = write_photo(tmp_path / "TARP.jpg")
    tool.save_results(client, "lane01", [(photo, "Tarp – spot 7")], out)
    [entry] = listed(out)
    assert (entry["photo"], entry["caption"]) == ("TARP.jpg", "Tarp – spot 7")
    assert (entry["width"], entry["height"]) == (2000, 3000)
    assert entry["result"]["status"] == "located"
    assert entry["result"]["hazards"][0]["outline_px"] == PX  # in original pixels


def test_the_saved_photo_is_small_upright_and_holds_no_metadata(client, out, tmp_path):
    photo = write_photo(tmp_path / "TARP.jpg")
    tool.save_results(client, "lane01", [(photo, "Tarp")], out)
    data = (out / "TARP.jpg").read_bytes()
    with Image.open(io.BytesIO(data)) as saved:
        assert saved.format == "JPEG" and max(saved.size) == tool.LONG_SIDE_PX
        assert saved.size[0] / saved.size[1] == pytest.approx(2 / 3, abs=0.01)
        assert not saved.getexif() and "comment" not in saved.info
    assert b"Exif" not in data and b"secret" not in data


def test_a_small_photo_is_not_made_bigger(client, out, tmp_path):
    photo = write_photo(tmp_path / "small.png", size=(600, 400))
    tool.save_results(client, "lane01", [(photo, "Small")], out)
    with Image.open(out / "small.jpg") as saved:
        assert saved.size == (400, 600)


def test_sends_the_original_file(client, out, tmp_path, monkeypatch):
    """A smaller copy would lose the focal length."""
    photo, sent = write_photo(tmp_path / "TARP.jpg"), []
    read_photo = tool.read_photo
    monkeypatch.setattr("api.main.read_photo", lambda data: sent.append(data) or read_photo(data))
    tool.save_results(client, "lane01", [(photo, "Tarp")], out)
    assert sent == [photo.read_bytes()]


def test_a_photo_the_safety_checks_refused_is_saved_too(client, out, tmp_path):
    photo = write_photo(tmp_path / "other.jpg", colour=(0, 0, 0))
    tool.save_results(client, "lane01", [(photo, "Another street")], out)
    assert listed(out)[0]["result"]["reason"] == "too_few_inliers"


def test_a_new_run_replaces_the_page_and_only_its_photos(client, out, tmp_path):
    photo = write_photo(tmp_path / "TARP.jpg")
    tool.save_results(client, "lane01", [(photo, "Tarp")], out)
    assert set(files(out)) == {"TARP.jpg", "keep.txt", "results.json"}


def test_painted_photos_are_called_synthetic(client, out, tmp_path):
    by_tag = write_photo(tmp_path / "a.jpg", tags=[(0x0131, MADE_BY)])
    by_name = write_photo(tmp_path / "b_painted.jpg")
    said = write_photo(tmp_path / "c_painted.jpg")
    pairs = [(by_tag, "Flood"), (by_name, "Flood"), (said, "Real flood, not synthetic")]
    tool.save_results(client, "lane01", pairs, out)
    assert [entry["caption"] for entry in listed(out)] == [
        "Synthetic painted water: Flood",
        "Synthetic painted water: Flood",
        "Synthetic painted water: Real flood, not synthetic",
    ]


def test_names_work_in_a_link_and_never_clash(client, out, tmp_path):
    photos = [
        write_photo(tmp_path / "one" / "lane #1 50%.jpg"),
        write_photo(tmp_path / "two" / "lane #1 50%.jpg"),
        write_photo(tmp_path / "one" / "LANE_1_50_.png"),
    ]
    tool.save_results(client, "lane01", [(p, "Lane") for p in photos], out)
    names = [entry["photo"] for entry in listed(out)]
    assert len({name.lower() for name in names}) == 3  # Windows ignores upper and lower case
    assert all(name.replace("_", "").replace("-", "").replace(".", "").isalnum() for name in names)
    assert all((out / name).exists() for name in names)


def test_stub_answers_are_never_saved(make_client, out, tmp_path):
    before = files(out)
    with pytest.raises(tool.NotSaved, match="stub"):
        photo = write_photo(tmp_path / "TARP.jpg")
        tool.save_results(make_client(DRYDAY_STUB="1"), "lane01", [(photo, "Tarp")], out)
    assert files(out) == before


def test_one_failure_leaves_the_old_page_as_it_was(client, out, tmp_path, monkeypatch):
    good, broken = write_photo(tmp_path / "TARP.jpg"), tmp_path / "broken.jpg"
    broken.write_bytes(b"not a photo")
    before = files(out)
    with pytest.raises(tool.NotSaved, match="broken.jpg.*unreadable_photo"):
        tool.save_results(client, "lane01", [(good, "Tarp"), (broken, "Broken")], out)
    with pytest.raises(tool.NotSaved, match="unknown_map"):
        tool.save_results(client, "lane99", [(good, "Tarp")], out)
    monkeypatch.setattr("api.main.MAX_UPLOAD_BYTES", 10)
    with pytest.raises(tool.NotSaved, match="413"):
        tool.save_results(client, "lane01", [(good, "Tarp")], out)
    assert files(out) == before


def test_a_failed_pipeline_is_not_shown_as_a_refusal(client, out, tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("no GPU memory")

    monkeypatch.setattr("locate.pipeline.localize", broken)
    with pytest.raises(tool.NotSaved, match="not_ready"):
        tool.save_results(client, "lane01", [(write_photo(tmp_path / "a.jpg"), "A")], out)


def test_every_photo_needs_a_caption(client, out, tmp_path):
    with pytest.raises(tool.NotSaved, match="caption"):
        tool.save_results(client, "lane01", [(write_photo(tmp_path / "a.jpg"), " ")], out)


def test_a_full_disk_leaves_the_old_page_as_it_was(client, out, tmp_path, monkeypatch):
    """Else an old answer would stand next to a new photo with the same name."""
    photos = [write_photo(tmp_path / name) for name in ("old.jpg", "b.jpg")]
    before, save, count = files(out), Image.Image.save, []

    def full(image, target, *args, **kwargs):
        count.append(target)
        save(image, target, *args, **kwargs)
        if len(count) == 2:
            raise OSError("No space left on device")

    monkeypatch.setattr(Image.Image, "save", full)
    with pytest.raises(OSError, match="No space"):
        tool.save_results(client, "lane01", [(p, "New") for p in photos], out)
    assert files(out) == before


def test_a_new_name_differs_from_the_old_ones_also_on_windows(client, out, tmp_path):
    """There OLD.jpg and old.jpg are one file, and removing the old photo would remove the new."""
    tool.save_results(client, "lane01", [(write_photo(tmp_path / "OLD.jpg"), "New")], out)
    [entry] = listed(out)
    assert entry["photo"].lower() != "old.jpg"
    assert set(files(out)) == {entry["photo"], "keep.txt", "results.json"}


def test_photos_in_the_page_folder_are_refused(client, out):
    """They are the small copies, without a focal length, and this run would delete them."""
    photo = write_photo(out / "big.jpg")
    before = files(out)
    with pytest.raises(tool.NotSaved, match="original"):
        tool.save_results(client, "lane01", [(photo, "Big")], out)
    assert files(out) == before


CREDIT = {
    "text": "Photo: Someone, changed by us.",
    "links": [{"text": "CC BY 4.0", "url": "https://example.org/by"}],
}


def test_a_credit_is_saved_with_every_photo(client, out, tmp_path):
    photos = [(write_photo(tmp_path / name), "Lane") for name in ("a.jpg", "b.jpg")]
    tool.save_results(client, "lane01", photos, out, credit=CREDIT)
    assert [entry["credit"] for entry in listed(out)] == [CREDIT, CREDIT]


def test_our_own_photos_need_no_credit(client, out, tmp_path):
    tool.save_results(client, "lane01", [(write_photo(tmp_path / "a.jpg"), "Lane")], out)
    assert "credit" not in listed(out)[0]


def test_the_credit_comes_from_the_command_line(client, out, tmp_path, monkeypatch):
    monkeypatch.setattr(tool.httpx, "Client", lambda **kwargs: client)
    photo = write_photo(tmp_path / "a.jpg")
    command = ["save_results", "lane01", "--photo", str(photo), "Lane", "--out", str(out)]
    [link] = CREDIT["links"]
    credit = ["--credit", CREDIT["text"], "--credit-link", link["text"], link["url"]]
    monkeypatch.setattr("sys.argv", command + credit)
    tool.main()
    assert listed(out)[0]["credit"] == CREDIT


@pytest.mark.parametrize(
    ("extra", "problem"),
    [
        (["--credit-link", "Site", "https://example.org"], "needs --credit"),
        (["--credit", "Me", "--credit-link", "Site", "javascript:1"], "https://"),
    ],
)
def test_a_link_needs_a_credit_and_a_web_address(extra, problem, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["save_results", "lane01", "--photo", "a.jpg", "Lane", *extra])
    with pytest.raises(SystemExit) as stopped:
        tool.main()
    assert stopped.value.code == 2 and problem in capsys.readouterr().err


def test_saves_the_same_view_without_water_next_to_its_photo(client, out, tmp_path):
    flooded, dry = write_photo(tmp_path / "flood.jpg"), write_photo(tmp_path / "dry.jpg")
    tool.save_results(client, "lane01", [(flooded, "A")], out, dry={flooded: dry})
    [entry] = listed(out)
    assert (entry["photo"], entry["dry"]) == ("flood.jpg", "dry.jpg")
    assert b"secret" not in files(out)["dry.jpg"] and b"GPS" not in files(out)["dry.jpg"]
    tool.save_results(client, "lane01", [(flooded, "B")], out)
    assert "dry.jpg" not in files(out)  # the old page's pictures go


def test_a_dry_view_of_another_size_or_photo_saves_nothing(client, out, tmp_path):
    before = files(out)
    flooded, small = write_photo(tmp_path / "f.jpg"), write_photo(tmp_path / "s.jpg", (300, 200))
    for dry in ({flooded: small}, {small: flooded}):
        with pytest.raises(tool.NotSaved):
            tool.save_results(client, "lane01", [(flooded, "A")], out, dry=dry)
    assert files(out) == before
