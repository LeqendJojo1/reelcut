import json
import os

from reelcut.capcut import FRAME, build_content, fit_scale, is_strong, motion, write_project
from reelcut.takes import Phrase
from reelcut.transcript import Word
from reelcut.takes import Clip


def _template():
    seg = {"id": "S1", "material_id": "V1", "extra_material_refs": ["SP1", "H1"],
           "source_timerange": {"start": 0, "duration": 1}, "target_timerange": {"start": 0, "duration": 1},
           "clip": {"scale": {"x": 1, "y": 1}, "transform": {"x": 0.2, "y": 0}}, "keyframe_refs": ["K"]}
    return {"id": "TL1", "duration": 1, "canvas_config": {"width": 1920, "height": 1080, "ratio": "original"},
            "tracks": [{"id": "T1", "type": "video", "segments": [seg]},
                       {"id": "T2", "type": "text", "segments": [{"id": "X"}]}],
            "materials": {"videos": [{"id": "V1", "path": "C:/old.mp4", "duration": 1, "width": 1, "height": 1}],
                          "speeds": [{"id": "SP1", "speed": 2.0}], "hsl": [{"id": "H1"}],
                          "texts": [{"id": "TX"}]},
            "keyframes": {"videos": [{"id": "K"}]}}


def _clips():
    return [Clip(1.0, 2.5, 0.0, None), Clip(4.0, 5.0, 1.5, None), Clip(7.0, 9.0, 2.5, None)]


def test_fit_scale():
    assert fit_scale(1080, 1920, 1080, 1920) == 1.0
    assert abs(fit_scale(1920, 1080, 1080, 1920) - (16 / 9) ** 2) < 1e-9


def test_build_content():
    c = build_content(_template(), "D:/new.mp4", _clips(), 1080, 1920, 60.0, punch=1.1, timeline_id="NEW",
                      style="punch")
    assert c["id"] == "NEW"
    assert [t["type"] for t in c["tracks"]] == ["video"]
    segs = c["tracks"][0]["segments"]
    assert len(segs) == 3
    assert segs[1]["target_timerange"] == {"start": 1_500_000, "duration": 1_000_000}
    assert segs[2]["source_timerange"]["start"] == 7_000_000
    assert [s["clip"]["scale"]["x"] for s in segs] == [1.0, 1.1, 1.0]
    assert c["duration"] == 4_500_000
    assert c["materials"]["hsl"] == [] and c["materials"]["texts"] == []   # looks and texts dropped
    assert len(c["materials"]["speeds"]) == 3 and all(s["speed"] == 1.0 for s in c["materials"]["speeds"])
    assert c["materials"]["videos"][0]["path"] == "D:/new.mp4"
    assert c["keyframes"]["videos"] == [] and segs[0]["keyframe_refs"] == []
    assert c["canvas_config"]["width"] == 1080


def test_landscape_source_is_not_zoomed_twice():
    c = build_content(_template(), "D:/new.mp4", _clips(), 1920, 1080, 60.0, style="none")
    assert [s["clip"]["scale"]["x"] for s in c["tracks"][0]["segments"]] == [1.0, 1.0, 1.0]


def test_write_project(tmp_path):
    root = tmp_path / "drafts"
    tpl = root / "mine"
    (tpl / "Timelines" / "TL1").mkdir(parents=True)
    t = _template()
    for p in (tpl / "draft_content.json", tpl / "Timelines" / "TL1" / "draft_content.json"):
        p.write_text(json.dumps(t), encoding="utf-8")
    (tpl / "Timelines" / "project.json").write_text(json.dumps(
        {"id": "P", "main_timeline_id": "TL1", "timelines": [{"id": "TL1"}]}), encoding="utf-8")
    (tpl / "draft_meta_info.json").write_text(json.dumps(
        {"draft_name": "mine", "tm_draft_modified": 1,
         "draft_materials": [{"type": 0, "value": [{"id": "x", "metetype": "video", "file_Path": "C:/old.mp4"}]}]}),
        encoding="utf-8")
    (root / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "mine"}], "draft_ids": 1, "root_path": str(root)}), encoding="utf-8")

    proj = write_project("D:/new.mp4", _clips(), "cut", 1080, 1920, 60.0, root=str(root), check_running=False)
    assert os.path.basename(proj) == "cut"
    pj = json.loads((root / "cut" / "Timelines" / "project.json").read_text(encoding="utf-8"))
    tl = pj["main_timeline_id"]
    assert tl != "TL1"
    inner = json.loads((root / "cut" / "Timelines" / tl / "draft_content.json").read_text(encoding="utf-8"))
    outer = json.loads((root / "cut" / "draft_content.json").read_text(encoding="utf-8"))
    assert inner == outer and outer["id"] == tl
    meta = json.loads((root / "cut" / "draft_meta_info.json").read_text(encoding="utf-8"))
    assert meta["draft_name"] == "cut" and meta["tm_duration"] == 4_500_000
    assert meta["draft_materials"][0]["value"][0]["file_Path"] == "D:/new.mp4"
    rm = json.loads((root / "root_meta_info.json").read_text(encoding="utf-8"))
    assert rm["all_draft_store"][0]["draft_name"] == "cut" and rm["draft_ids"] == 2
    # template untouched, second run gets its own folder
    assert json.loads((tpl / "draft_content.json").read_text(encoding="utf-8")) == t
    assert os.path.basename(write_project("D:/new.mp4", _clips(), "cut", 1080, 1920, 60.0,
                                          root=str(root), check_running=False)) == "cut (2)"


def _clip_with(text):
    return Clip(0, 1, 0, Phrase([Word(w, 0.0, 1.0) for w in text.split()]) if text is not None else None)


def test_strong_lines():
    assert is_strong(_clip_with("Wer sagt das noch?"))
    assert is_strong(_clip_with("50 Betriebe angerufen"))
    assert not is_strong(_clip_with("Ein Haus verkauft man nicht im Sommer."))
    assert not is_strong(_clip_with(None))


def test_motion_keyframes():
    c = build_content(_template(), "D:/new.mp4", _clips(), 1080, 1920, 60.0, timeline_id="N", style="mix")
    segs = c["tracks"][0]["segments"]
    push = segs[0]["common_keyframes"]
    assert [k["property_type"] for k in push] == ["KFTypeScaleX"]
    a, b = push[0]["keyframe_list"]
    assert a["time_offset"] == 1_000_000                      # source time, clip start
    assert b["time_offset"] == 2_500_000 - FRAME               # one frame before the end
    assert a["curveType"] == b["curveType"] == "FreeCurveInOut"
    assert a["right_control"]["x"] > 0 and b["left_control"]["x"] < 0
    assert a["values"] == [1.0] and b["values"][0] > 1.0
    assert segs[1]["common_keyframes"] == [] and segs[1]["clip"]["scale"]["x"] > 1.0   # punch-in
    pull = segs[2]["common_keyframes"][0]["keyframe_list"]
    assert pull[0]["values"][0] > pull[1]["values"][0]        # pull-out


def test_snap_zoom_is_half_a_second():
    _, kfs = motion(0, _clip_with("Was?"), 10_000_000, 3_000_000, 1.0, style="mix")
    pts = kfs[0]["keyframe_list"]
    assert pts[1]["time_offset"] - pts[0]["time_offset"] == 500_000
    assert motion(0, _clip_with("x"), 0, 1_000_000, 1.0, style="none") == (1.0, [])
