"""Write a rough cut straight into a CapCut desktop project.

Nothing is invented: a project you saved in CapCut yourself is cloned as the template,
its first camera clip is used as the pattern for every new clip, and everything else
(old clips, texts, effects, per-clip looks) is dropped. You open CapCut and the cut is
already on the timeline, ready for your own polish.

Rule number one: CapCut must be closed. It rewrites the project when it quits and would
throw the new timeline away. reelcut refuses to write while CapCut is running.
"""
import copy
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import uuid

US = 1_000_000

# extra materials a plain camera clip needs; looks (hsl, luts, curves, masks, animations) are dropped
KEEP_EXTRA = {"speeds", "canvases", "sound_channel_mappings", "material_colors",
              "vocal_separations", "placeholder_infos"}

CONTENT_FILES = ("draft_content.json", "draft_info.json")
COPIES = ("", ".bak")
TEMPLATES = ("template-2.tmp", "template.tmp")


def default_root():
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~/AppData/Local"))
        return os.path.join(base, "CapCut", "User Data", "Projects", "com.lveditor.draft")
    return os.path.expanduser("~/Movies/CapCut/User Data/Projects/com.lveditor.draft")


def capcut_running():
    try:
        if sys.platform == "win32":
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe", "/NH"],
                                 capture_output=True).stdout or b""
            return b"capcut.exe" in out.lower()
        return subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0
    except OSError:
        return False


def new_id():
    return str(uuid.uuid4()).upper()


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _dump(obj, path):
    tmp = path + ".reelcut-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def content_file(project_dir):
    for name in CONTENT_FILES:
        p = os.path.join(project_dir, name)
        if os.path.exists(p):
            with open(p, "rb") as f:
                if f.read(1) != b"{":
                    raise SystemExit(f"{p} is not plain JSON (encrypted JianYing project?) - can't write it.")
            return p
    return None


def list_projects(root):
    out = []
    for d in sorted(os.listdir(root)):
        meta = os.path.join(root, d, "draft_meta_info.json")
        if os.path.exists(meta):
            try:
                out.append((os.path.join(root, d), _load(meta)))
            except (ValueError, OSError):
                pass
    return out


def find_project(root, name):
    for d, meta in list_projects(root):
        if meta.get("draft_name") == name or os.path.basename(d) == name:
            return d
    return None


def _camera_segment(content):
    """First video clip that points at a real file, plus its material."""
    videos = {m["id"]: m for m in content.get("materials", {}).get("videos", [])}
    for track in content.get("tracks", []):
        if track.get("type") != "video":
            continue
        for seg in track.get("segments", []):
            mat = videos.get(seg.get("material_id"))
            if mat and mat.get("path"):
                return track, seg, mat
    return None


def find_template(root, name=None):
    """A project saved by CapCut that has at least one camera clip (newest first)."""
    if name:
        d = find_project(root, name)
        if not d:
            raise SystemExit(f"template project '{name}' not found in {root}")
        return d
    best = None
    for d, meta in list_projects(root):
        try:
            cf = content_file(d)
            if cf and _camera_segment(_load(cf)):
                t = meta.get("tm_draft_modified", 0)
                if best is None or t > best[0]:
                    best = (t, d)
        except (SystemExit, ValueError, OSError):
            continue
    if not best:
        raise SystemExit("no CapCut project with a video clip found - make one in CapCut first "
                         "(import any clip, put it on the timeline, close CapCut).")
    return best[1]


def fit_scale(src_w, src_h, canvas_w, canvas_h):
    """CapCut scale 1.0 = fit inside the canvas; this returns the scale that fills it."""
    rs, rc = src_w / src_h, canvas_w / canvas_h
    return max(rs / rc, rc / rs)


def _material_index(materials):
    idx = {}
    for kind, items in materials.items():
        if isinstance(items, list):
            for o in items:
                if isinstance(o, dict) and "id" in o:
                    idx[o["id"]] = (kind, o)
    return idx


# ---- motion: keyframe shapes copied from what CapCut itself saves --------------------------
FRAME = 33333          # one frame at 30 fps, in microseconds
EASE = 0.42            # CapCut's "Sanfter Ein- und Ausstieg" puts the handles at 42 % of the gap
STYLES = ("mix", "push", "punch", "snap", "none")


def _kf(t, value, curve="Line", left=0.0, right=0.0):
    return {"id": new_id(), "curveType": curve, "time_offset": int(t),
            "left_control": {"x": float(left), "y": 0.0}, "right_control": {"x": float(right), "y": 0.0},
            "values": [float(value)], "string_value": "", "graphID": ""}


def _track(prop, points, ease=True):
    """points: [(source_time_us, value), ...] -> one CapCut keyframe track."""
    kfs = []
    for k, (t, v) in enumerate(points):
        if not ease:
            kfs.append(_kf(t, v))
            continue
        left = -(t - points[k - 1][0]) * EASE if k else 0.0
        right = (points[k + 1][0] - t) * EASE if k + 1 < len(points) else 0.0
        kfs.append(_kf(t, v, "FreeCurveInOut", left, right))
    return {"id": new_id(), "material_id": "", "property_type": prop, "keyframe_list": kfs}


def is_strong(clip):
    """Lines worth a zoom: questions, exclamations, numbers."""
    text = getattr(getattr(clip, "phrase", None), "text", "") or ""
    return text.rstrip().endswith(("?", "!")) or any(ch.isdigit() for ch in text)


def motion(i, clip, start, dur, base, style="mix", punch=1.12, zoom=1.08):
    """Return (static_scale, common_keyframes) for clip i. Times are source time (CapCut's rule)."""
    end = start + max(dur - FRAME, FRAME)          # last keyframe one frame before the clip ends
    if style == "none":
        return base, []
    if style == "punch":
        return base * (punch if i % 2 else 1.0), []
    if style == "push":
        return base, [_track("KFTypeScaleX", [(start, base), (end, base * zoom)])]
    if style == "snap" or (style == "mix" and is_strong(clip)):
        snap = start + min(500_000, dur // 2)          # quick 0.5 s zoom onto the strong line, then hold
        return base, [_track("KFTypeScaleX", [(start, base), (snap, base * (zoom + 0.07)), (end, base * (zoom + 0.09))])]
    # mix: rotate between slow push-in, punch-in, slow pull-out, push-in with a slight drift
    kind = i % 4
    if kind == 0:
        return base, [_track("KFTypeScaleX", [(start, base), (end, base * zoom)])]
    if kind == 1:
        return base * punch, []
    if kind == 2:
        return base * zoom, [_track("KFTypeScaleX", [(start, base * zoom), (end, base)])]
    side = 0.025 if (i // 4) % 2 else -0.025
    return base * zoom, [_track("KFTypeScaleX", [(start, base * zoom), (end, base * (zoom + 0.04))]),
                         _track("KFTypePositionX", [(start, 0.0), (end, side)])]


def build_content(template, video, clips, src_w, src_h, src_dur, canvas=(1080, 1920), punch=1.12,
                  media_id=None, timeline_id=None, style="mix", zoom=1.08):
    """Return a new draft_content dict: one camera track with every clip, nothing else."""
    found = _camera_segment(template)
    if not found:
        raise ValueError("template has no camera clip")
    t_track, t_seg, t_mat = found
    idx = _material_index(template["materials"])
    extras = [idx[r] for r in t_seg.get("extra_material_refs", []) if r in idx and idx[r][0] in KEEP_EXTRA]

    c = copy.deepcopy(template)
    if timeline_id:
        c["id"] = timeline_id
    for kind, items in c["materials"].items():
        if isinstance(items, list):
            c["materials"][kind] = []
    for kind, items in c.get("keyframes", {}).items():
        if isinstance(items, list):
            c["keyframes"][kind] = []
    for key in ("keyframe_graph_list", "relationships", "time_marks", "group_container"):
        if isinstance(c.get(key), list):
            c[key] = []

    mat = copy.deepcopy(t_mat)
    mat.update(id=new_id(), path=video.replace("\\", "/"), duration=int(src_dur * US),
               width=src_w, height=src_h, material_name=os.path.basename(video),
               local_material_id=media_id or str(uuid.uuid4()), has_audio=True)
    for k in ("crop",):
        if k in mat:
            mat[k] = {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                      "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0}
    c["materials"]["videos"].append(mat)

    # CapCut desktop already fills the canvas at scale 1.0 (a 16:9 clip in a 9:16 project is
    # cropped to the middle), so 1.0 is the base. fit_scale() is kept for other editors.
    base = 1.0
    segs, t = [], 0
    for i, clip in enumerate(clips):
        start = int(round(clip.src_start * US))
        dur = int(round((clip.src_end - clip.src_start) * US))
        if dur <= 0:
            continue
        refs = []
        for kind, obj in extras:
            o = copy.deepcopy(obj)
            o["id"] = new_id()
            if kind == "speeds":
                o["speed"] = 1.0
                o["curve_speed"] = None
            c["materials"][kind].append(o)
            refs.append(o["id"])
        s = copy.deepcopy(t_seg)
        scale, kfs = motion(i, clip, start, dur, base, style, punch, zoom)
        s.update(id=new_id(), material_id=mat["id"], extra_material_refs=refs,
                 source_timerange={"start": start, "duration": dur},
                 target_timerange={"start": t, "duration": dur},
                 speed=1.0, volume=1.0, last_nonzero_volume=1.0, keyframe_refs=[],
                 common_keyframes=kfs, render_index=0, track_render_index=0, visible=True, group_id="")
        if kfs:
            s["uniform_scale"] = {"on": True, "value": 1.0}
        s["clip"] = dict(s.get("clip") or {}, scale={"x": scale, "y": scale}, rotation=0.0,
                         transform={"x": 0.0, "y": 0.0}, alpha=1.0)
        segs.append(s)
        t += dur

    track = copy.deepcopy(t_track)
    track.update(id=new_id(), segments=segs)
    c["tracks"] = [track]
    c["duration"] = t
    cc = dict(c.get("canvas_config") or {})
    cc.update(width=canvas[0], height=canvas[1], ratio="original")
    c["canvas_config"] = cc
    now = int(time.time() * US)
    c["create_time"] = c["update_time"] = now // US
    return c


def _write_content(project_dir, timeline_id, content):
    written = []
    targets = [project_dir, os.path.join(project_dir, "Timelines", timeline_id)]
    for d in targets:
        if not os.path.isdir(d):
            continue
        for name in CONTENT_FILES:
            if not os.path.exists(os.path.join(d, name)):
                continue
            for suf in COPIES:
                p = os.path.join(d, name + suf)
                _dump(content, p)
                written.append(p)
        for name in TEMPLATES:
            p = os.path.join(d, name)
            if os.path.exists(p):
                _dump(content, p)
                written.append(p)
    return written


def _clean_copy(project_dir):
    """Drop caches and leftovers of the template that would point at its old clips."""
    for sub in ("subdraft", "matting", "smart_crop", "qr_upload", "Resources"):
        p = os.path.join(project_dir, sub)
        if os.path.isdir(p):
            shutil.rmtree(p)
            os.makedirs(p)
    for patch in glob.glob(os.path.join(project_dir, "Timelines", "*", "attachment", "patch")):
        shutil.rmtree(patch)
    for cover in glob.glob(os.path.join(project_dir, "**", "draft_cover.jpg"), recursive=True):
        os.remove(cover)


def _unique_dir(root, name):
    d, n = os.path.join(root, name), 2
    while os.path.exists(d):
        d, n = os.path.join(root, f"{name} ({n})"), n + 1
    return d


def write_project(video, clips, name, src_w, src_h, src_dur, root=None, template=None,
                  canvas=(1080, 1920), punch=1.12, check_running=True, style="mix", zoom=1.08):
    """Create a new CapCut project NAME holding the cut. Returns its folder."""
    root = root or default_root()
    if not os.path.isdir(root):
        raise SystemExit(f"CapCut project folder not found: {root} (pass --capcut-root)")
    if check_running and capcut_running():
        raise SystemExit("CapCut is open. Close it completely first, otherwise it overwrites the new project.")
    tpl_dir = find_template(root, template)
    tpl = _load(content_file(tpl_dir))

    proj = _unique_dir(root, name)
    shutil.copytree(tpl_dir, proj)
    _clean_copy(proj)
    name = os.path.basename(proj)

    # fresh ids so CapCut never confuses the copy with the template
    old_tl = tpl.get("id")
    new_tl = new_id()
    tl_dir = os.path.join(proj, "Timelines")
    pj = os.path.join(tl_dir, "project.json")
    if old_tl and os.path.isdir(os.path.join(tl_dir, old_tl)):
        os.rename(os.path.join(tl_dir, old_tl), os.path.join(tl_dir, new_tl))
    if os.path.exists(pj):
        p = _load(pj)
        p["id"] = new_id()
        if p.get("main_timeline_id") == old_tl:
            p["main_timeline_id"] = new_tl
        for tl in p.get("timelines", []):
            if tl.get("id") == old_tl:
                tl["id"] = new_tl
        _dump(p, pj)
        if os.path.exists(pj + ".bak"):
            _dump(p, pj + ".bak")

    media_id = str(uuid.uuid4())
    content = build_content(tpl, video, clips, src_w, src_h, src_dur, canvas, punch, media_id, new_tl, style, zoom)
    _write_content(proj, new_tl, content)
    _write_meta(root, proj, name, video, content["duration"], src_w, src_h, src_dur, media_id)
    return proj


def _write_meta(root, proj, name, video, duration, src_w, src_h, src_dur, media_id):
    mp = os.path.join(proj, "draft_meta_info.json")
    meta = _load(mp)
    now = int(time.time() * US)
    draft_id = new_id()
    fold = proj.replace("\\", "/")
    entry = None
    for group in meta.get("draft_materials", []):
        for v in group.get("value", []):
            if group.get("type") == 0 and v.get("metetype") == "video" and entry is None:
                entry = copy.deepcopy(v)
        group["value"] = []
    if entry is None:
        entry = {"ai_group_type": "", "enter_from": 0, "item_source": 1, "material_color_tag": "", "md5": "",
                 "sub_time_range": {"duration": -1, "start": -1}, "type": 0}
    entry.update(id=media_id, file_Path=video.replace("\\", "/"), extra_info=os.path.basename(video),
                 duration=int(src_dur * US), width=src_w, height=src_h, metetype="video",
                 create_time=now // US, import_time=now // US, import_time_ms=now,
                 roughcut_time_range={"duration": int(src_dur * US), "start": 0})
    groups = meta.setdefault("draft_materials", [])
    g0 = next((g for g in groups if g.get("type") == 0), None)
    if g0 is None:
        g0 = {"type": 0, "value": []}
        groups.insert(0, g0)
    g0["value"] = [entry]
    meta.update(draft_name=name, draft_id=draft_id, draft_fold_path=fold, draft_root_path=root,
                tm_duration=duration, tm_draft_create=now, tm_draft_modified=now,
                draft_cover="draft_cover.jpg")
    for key in ("draft_segment_extra_info", "draft_materials_copied_info"):
        if isinstance(meta.get(key), list):
            meta[key] = []
    _dump(meta, mp)

    rp = os.path.join(root, "root_meta_info.json")
    if not os.path.exists(rp):
        return
    shutil.copy2(rp, rp + ".reelcut.bak")
    r = _load(rp)
    store = r.setdefault("all_draft_store", [])
    rec = copy.deepcopy(store[0]) if store else {}
    rec.update(draft_name=name, draft_id=draft_id, draft_fold_path=fold, draft_root_path=root.replace("\\", "/"),
               draft_json_file=fold + "/" + os.path.basename(content_file(proj)),
               draft_cover=fold + "/draft_cover.jpg", tm_duration=duration,
               tm_draft_create=now, tm_draft_modified=now)
    store.insert(0, rec)
    if isinstance(r.get("draft_ids"), int):
        r["draft_ids"] += 1
    _dump(r, rp)
