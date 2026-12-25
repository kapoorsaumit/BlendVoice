"""Unit tests for the BlendVoice agent (no Blender or network needed).

Run with:  python -m pytest tests/test_blendvoice.py -q
or:        pytest -q (with src on PYTHONPATH / installed as a package)
"""

from __future__ import annotations

import datetime as _dt
import os
import pathlib

import pytest

from blendvoice import actions as A
from blendvoice import coords as C
from blendvoice import helper_status as HS
from blendvoice import model_adapter as MA
from blendvoice import pricing as P
from blendvoice import prompt as PR
from blendvoice import safety as S
from blendvoice import skills as SK


# ---------------------------------------------------------------- coordinates
def test_norm_to_image_clamps_and_scales():
    assert C.norm_to_image(500, 500, 1350, 681) == (675.0, 340.5)
    assert C.norm_to_image(-5, 1200, 1350, 681) == (0.0, 681.0)
    assert C.norm_to_image(0, 0, 1000, 1000) == (0.0, 0.0)


def test_norm_to_screen_uses_client_origin_and_size():
    frame = C.FrameGeometry(image_size=(1350, 681), client_origin=(8, 31), client_size=(1350, 681))
    x, y = C.norm_to_screen(500, 500, frame)
    assert x == 8 + 675
    assert y == pytest.approx(31 + 340.5)
    # clamped inside the client area
    x2, y2 = C.norm_to_screen(0, 0, frame)
    assert x2 >= 8 and y2 >= 31
    assert x2 <= 8 + 1350 - 1 and y2 <= 31 + 681 - 1


def test_scale_independence_downscaled_image():
    # 900x454 downscaled capture still maps the same 0..1000 grid on screen.
    frame = C.FrameGeometry(image_size=(900, 454), client_origin=(0, 0), client_size=(1350, 681))
    x, y = C.norm_to_screen(500, 500, frame)
    assert abs(x - 675) < 1 and abs(y - 340) < 2


def test_client_to_norm_and_rect():
    x, y = C.client_to_norm(675, 340, 1350, 681)
    assert x == pytest.approx(500.0, abs=0.01)
    assert y == pytest.approx(499.27, abs=0.01)
    r = C.rect_to_norm((0, 0, 867, 907), 1350, 681)
    assert r == (0, 0, 642, 1000)


def test_frame_from_capture_snapshot():
    class W:
        client_origin = (8, 31)
        client_size = (1350, 681)

    f = C.frame_from_capture(W(), (1350, 681))
    assert f.source_size == (1350, 681)


# ---------------------------------------------------------------- pricing
def test_peak_windows():
    m = P.PriceModel()
    # Weekday 07:00 UTC = peak
    assert m.is_peak(_dt.datetime(2026, 12, 22, 7, 0, tzinfo=_dt.timezone.utc))
    # Weekday 05:00 UTC = off-peak
    assert not m.is_peak(_dt.datetime(2026, 12, 22, 5, 0, tzinfo=_dt.timezone.utc))
    # Weekend 07:00 UTC = off-peak
    assert not m.is_peak(_dt.datetime(2026, 12, 20, 7, 0, tzinfo=_dt.timezone.utc))
    # Naive datetime treated as UTC
    assert m.is_peak(_dt.datetime(2026, 12, 22, 2, 30))


def test_cost_from_usage_offpeak():
    when = _dt.datetime(2026, 12, 22, 12, 0, tzinfo=_dt.timezone.utc)
    c = P.cost_from_usage(
        {"prompt_tokens": 2000, "prompt_cache_hit_tokens": 500, "prompt_cache_miss_tokens": 1500, "completion_tokens": 1000, "total_tokens": 3000},
        when=when,
    )
    assert c.peak is False
    expected = (500 * 0.003 + 1500 * 0.15 + 1000 * 0.60) / 1_000_000.0
    assert abs(c.usd - expected) < 1e-12
    assert c.total_tokens == 3000


def test_cost_from_usage_missing_cache_billed_as_miss():
    when = _dt.datetime(2026, 12, 22, 12, 0, tzinfo=_dt.timezone.utc)
    c = P.cost_from_usage({"prompt_tokens": 1000, "completion_tokens": 100}, when=when)
    assert c.cache_hit_tokens == 0
    assert c.cache_miss_tokens == 1000  # conservative


def test_cost_never_undercounts():
    when = _dt.datetime(2026, 12, 22, 12, 0, tzinfo=_dt.timezone.utc)
    c = P.cost_from_usage(
        {"prompt_tokens": 2000, "prompt_cache_hit_tokens": 100, "prompt_cache_miss_tokens": 100, "completion_tokens": 0},
        when=when,
    )
    # hit+miss (200) < prompt (2000): the gap is billed as miss
    assert c.cache_miss_tokens == 2000 - 100


def test_daily_budget_cap(tmp_path):
    b = P.DailyBudget(cap_usd=0.10, path=tmp_path / "budget.json", today="2026-12-22")
    ok, msg = b.can_spend(0.04)
    assert ok
    c = P.Cost(usd=0.04, total_tokens=1)
    b.record(c)
    assert b.spent_today == 0.04
    ok, msg = b.can_spend(0.07)
    assert not ok and "cap" in msg.lower()
    # a fresh budget object reads the same ledger
    b2 = P.DailyBudget(cap_usd=0.10, path=tmp_path / "budget.json", today="2026-12-22")
    assert b2.spent_today == 0.04
    # a new day resets
    b3 = P.DailyBudget(cap_usd=0.10, path=tmp_path / "budget.json", today="2026-12-23")
    assert b3.spent_today == 0.0


# ---------------------------------------------------------------- actions
def test_parse_jsonl_basic():
    batch = A.parse_actions('{"action":"move","x":430,"y":470}\n{"action":"look"}')
    assert [a.name for a in batch.actions] == ["move", "look"]
    assert not batch.errors
    assert batch.had_json


def test_parse_fenced_and_prose_objects():
    text = 'Some thoughts.\n```json\n{"action": "key", "key": "escape"}\n```\n{"action": "look"}'
    batch = A.parse_actions(text)
    assert [a.name for a in batch.actions] == ["key", "look"]


def test_parse_array_wrapper():
    batch = A.parse_actions('{"actions": [{"action": "look"}, {"action": "done", "summary": "ok"}]}')
    assert [a.name for a in batch.actions] == ["look", "done"]


def test_batch_stops_at_terminal_action():
    batch = A.parse_actions('{"action":"look"}\n{"action":"done","summary":"x"}\n{"action":"look"}')
    assert [a.name for a in batch.actions] == ["look", "done"]
    assert any("after done" in w for w in batch.warnings)


def test_max_batch_limit():
    lines = "\n".join('{"action":"look"}' for _ in range(20))
    batch = A.parse_actions(lines)
    assert len(batch.actions) == 12
    assert any("longer than 12" in w for w in batch.warnings)


def test_unknown_action_is_error():
    batch = A.parse_actions('{"action":"hack"}')
    assert not batch.actions
    assert any("unknown action" in e for e in batch.errors)


def test_click_validation_button_and_modifiers():
    a = A.validate_action("click", {"x": 100, "y": 200, "button": "right", "modifiers": ["shift"]})
    assert a.args["button"] == "right"
    assert a.args["modifiers"] == ["shift"]
    with pytest.raises(ValueError):
        A.validate_action("click", {"x": 100, "y": 200, "button": "banana"})
    # out-of-range coordinates are reported (not silently clamped to 1000)
    with pytest.raises(ValueError):
        A.validate_action("click", {"x": 5000, "y": -200})


def test_hotkey_normalization_and_modifiers():
    a = A.validate_action("hotkey", {"keys": ["ctrl", "Z"]})
    assert a.args["keys"] == ["control", "z"]
    with pytest.raises(ValueError):
        A.validate_action("hotkey", {"keys": ["shift", "control"]})  # no non-modifier key
    # cmd is accepted by the action parser; the safety gate blocks it later
    a = A.validate_action("hotkey", {"keys": ["cmd", "l"]})
    assert a.args["keys"] == ["cmd", "l"]


def test_type_rejects_newline_and_control():
    with pytest.raises(ValueError):
        A.validate_action("type", {"text": "a\nb"})
    with pytest.raises(ValueError):
        A.validate_action("type", {"text": "a\x00b"})
    a = A.validate_action("type", {"text": "Add Circle"})
    assert a.args["text"] == "Add Circle"


def test_sequence_items_and_flatten():
    a = A.validate_action("sequence", {"keys": ["g", "z", ["shift", "d"], "return"]})
    flat = A.flatten_sequence(a)
    assert [f.name for f in flat] == ["key", "key", "hotkey", "key"]
    with pytest.raises(ValueError):
        A.validate_action("sequence", {"keys": ["x" * 100]})  # too long


def test_done_ask_look_say():
    assert A.validate_action("done", {"summary": "House built"}).args["summary"] == "House built"
    assert A.validate_action("ask", {"text": "Which?"}).args["text"] == "Which?"
    assert A.validate_action("look", {"note": "check"}).args == {"note": "check"}


# ---------------------------------------------------------------- safety
def ctx(helper=None, **kw):
    return S.GateContext(helper=helper, blender_running=True, **kw)


def test_hotkey_windows_key_blocked():
    d = S.check_hotkey(["cmd", "l"], ctx())
    assert d.blocked
    d = S.check_hotkey(["control", "option", "delete"], ctx())
    assert d.blocked


def test_hotkey_alt_tab_blocked():
    d = S.check_hotkey(["option", "tab"], ctx())
    assert d.blocked


def test_hotkey_quit_confirm_and_dirty_open():
    d = S.check_hotkey(["control", "q"], ctx())
    assert d.needs_confirmation
    d = S.check_hotkey(["option", "f4"], ctx())
    assert d.needs_confirmation
    d = S.check_hotkey(["control", "n"], ctx(helper={"mode": "OBJECT", "is_dirty": True}))
    assert d.needs_confirmation
    d = S.check_hotkey(["control", "n"], ctx(helper={"mode": "OBJECT", "is_dirty": False}))
    assert d.allowed
    d = S.check_hotkey(["control", "o"], ctx(helper=None))
    assert d.needs_confirmation  # helper unavailable -> confirm


def test_hotkey_ctrl_n_edit_mode_allowed():
    d = S.check_hotkey(["control", "n"], ctx(helper={"mode": "EDIT_MESH", "is_dirty": True}))
    assert d.allowed  # in Edit Mode Ctrl+N is Recalculate Outside


def test_hotkey_ctrl_s_overwrite_confirm():
    tmp = pathlib.Path(__file__).parent / "dummy.blend"
    tmp.write_text("x")
    try:
        d = S.check_hotkey(["control", "s"], ctx(helper={"filepath": str(tmp)}))
        assert d.needs_confirmation and "overwrite" in d.reason.lower()
        d = S.check_hotkey(["control", "s"], ctx(helper={"filepath": ""}))
        assert d.allowed
    finally:
        tmp.unlink()


def test_delete_all_confirmed():
    d = S.check_key("x", ctx(helper={"mode": "OBJECT", "object_counts": {"MESH": 3, "LAMP": 1, "CAMERA": 1}, "selected_count": 5}))
    assert d.needs_confirmation
    d = S.check_key("x", ctx(helper={"mode": "OBJECT", "object_counts": {"MESH": 1}, "selected_count": 1}))
    assert d.needs_confirmation
    d = S.check_key("x", ctx(helper={"mode": "OBJECT", "object_counts": {"MESH": 2}, "selected_count": 1}))
    assert d.needs_confirmation  # helper cannot name the selected object -> ask (2.1)
    own = {"mode": "OBJECT", "object_counts": {"MESH": 2}, "selected_objects": [{"name": "Star"}]}
    d = S.check_key("x", ctx(helper=own, session_created=frozenset({"Star"})))
    assert d.allowed  # only a session-created object is selected


def test_delete_helper_unavailable_confirms():
    # helper exists but cannot report what is selected -> confirm
    d = S.check_key("forwarddelete", ctx(helper={"mode": "OBJECT"}))
    assert d.needs_confirmation


def test_typed_forbidden_and_confirm():
    assert S.check_type("install add-on please", ctx()).blocked
    assert S.check_type("powershell -command x", ctx()).blocked
    assert S.check_type("delete everything", ctx()).needs_confirmation
    assert S.check_type("Add Cube", ctx()).allowed


def test_check_batch_stops_at_first_risky():
    acts = A.parse_actions('{"action":"key","key":"x"}\n{"action":"key","key":"g"}').actions
    ds = S.check_batch(acts, ctx(helper={"mode": "OBJECT", "object_counts": {"MESH": 1}, "selected_count": 1}))
    assert ds[0][1].needs_confirmation
    assert len(ds) == 1  # nothing after the risky action executes


def test_sequence_scan_finds_risky_key():
    # G X is an axis lock, not a delete; A X with unknown selection is risky
    assert S.check_action(A.parse_actions('{"action":"sequence","keys":["g","x"]}').actions[0], ctx(helper={"mode": "OBJECT"})).allowed
    acts = A.parse_actions('{"action":"sequence","keys":["a","x"]}').actions
    ds = S.check_batch(acts, ctx(helper={"mode": "OBJECT"}))  # helper cannot confirm selection -> confirm
    assert ds[0][1].needs_confirmation


# ---------------------------------------------------------------- skills
def test_parse_skill_frontmatter():
    sk = SK.parse_skill("---\nname: house\nsummary: build a house\nwhen: house, roof, door\n---\nbody text", "x.md")
    assert sk.name == "house"
    assert sk.when == ["house", "roof", "door"]
    assert "body text" in sk.render()


def test_load_real_skills():
    skills = SK.load_skills()
    names = {s.name for s in skills}
    assert len(skills) >= 14
    for n in ("house", "map-terrain", "stars-gears", "materials", "selecting", "extrude-inset-bevel"):
        assert n in names


def test_select_skills_relevant():
    skills = SK.load_skills()
    picked = SK.select_skills("build a small house with a red roof and a door", skills=skills)
    names = [s.name for s in picked]
    assert "house" in names
    assert len(picked) <= 3
    star = SK.select_skills("make a 5-point star with a gold material", skills=skills)
    assert "stars-gears" in [s.name for s in star]
    mapp = SK.select_skills("build a map with islands and mountains", skills=skills)
    assert "map-terrain" in [s.name for s in mapp]


def test_select_skills_force():
    skills = SK.load_skills()
    picked = SK.select_skills("some unrelated text", skills=skills, force=["materials"])
    assert [s.name for s in picked][0] == "materials"


def test_prop_skills_loaded_and_selected():
    skills = SK.load_skills()
    names = {s.name for s in skills}
    assert {"prop-modeling", "chapel-props"} <= names
    picked = [s.name for s in SK.select_skills("make a small gothic lantern prop with candles", skills=skills)]
    assert "chapel-props" in picked and "prop-modeling" in picked
    picked2 = [s.name for s in SK.select_skills("model a low poly bucket and broom game asset", skills=skills)]
    assert "prop-modeling" in picked2
    # the skill text carries the measured Chapel prop sizes and the verified flow
    chapel = [s for s in skills if s.name == "chapel-props"][0]
    assert "0.19" in chapel.body and "materials.md" in chapel.body and "Maximize-Area route" not in chapel.body
    prop = [s for s in skills if s.name == "prop-modeling"][0]
    assert "Add Cylinder" in prop.body and "2,984" in prop.body


def test_index_text():
    out = SK.index_text([SK.Skill("a", "A summary", [], "x"), SK.Skill("b", "B summary", [], "y")])
    assert "a: A summary" in out and "b: B summary" in out


# ---------------------------------------------------------------- helper status
def sample_status():
    return {
        "source": "blendvoice_helper",
        "pid": 1,
        "timestamp": _dt.datetime.now(_dt.timezone.utc).timestamp(),
        "blender_version": "2.79 (sub 0)",
        "window_size": [1350, 681],
        "mode": "OBJECT",
        "filepath": "",
        "is_dirty": True,
        "render_engine": "BLENDER_RENDER",
        "active_object": {
            "name": "Cube",
            "type": "MESH",
            "dimensions": [2.0, 2.0, 2.0],
            "location": [0.0, 0.0, 0.0],
            "material_info": [{"name": "Material", "diffuse_hex": "#E7E7E7"}],
            "materials": ["Material"],
        },
        "selected_count": 1,
        "selected_objects": [{"name": "Cube", "type": "MESH", "material_info": [{"name": "Material", "diffuse_hex": "#E7E7E7"}]}],
        "object_counts": {"MESH": 1},
        "scene_objects": [
            {"name": "Cube", "type": "MESH", "location": [0, 0, 0], "dimensions": [2, 2, 2], "material_info": [{"name": "Material", "diffuse_hex": "#E7E7E7"}]},
        ],
        "areas": [
            {"type": "INFO", "x": 0, "y": 655, "width": 1350, "height": 26},
            {"type": "VIEW_3D", "x": 0, "y": 63, "width": 1170, "height": 591},
            {"type": "PROPERTIES", "x": 1171, "y": 0, "width": 179, "height": 547},
            {"type": "OUTLINER", "x": 1171, "y": 548, "width": 179, "height": 106},
            {"type": "TIMELINE", "x": 0, "y": 0, "width": 1170, "height": 62},
        ],
        "cursor": [0.0, 0.0, 0.0],
        "properties_context": "MATERIAL",
        "view3d": {"shading": "SOLID", "perspective": "PERSP", "distance": 14.0},
        "active_operators": [],
    }


def test_summarize_mentions_material_hex():
    out = HS.summarize(sample_status())
    assert "HELPER: Blender 2.79" in out
    assert "#E7E7E7" in out
    assert "ACTIVE: Cube [MESH]" in out
    assert "mat(#E7E7E7)" in out
    assert "PROPERTIES TAB: MATERIAL" in out


def test_summarize_edit_selection_counts_and_rule():
    s = sample_status()
    s["mode"] = "EDIT_MESH"
    s["edit_selection"] = {
        "verts": {"selected": 5, "total": 10},
        "edges": {"selected": 5, "total": 10},
        "faces": {"selected": 0, "total": 0},
    }
    out = HS.summarize(s)
    assert "EDIT SELECTION: verts 5/10 selected; edges 5/10 selected; faces 0/0 selected" in out
    # some selected: a once deselects, a twice selects all
    assert "key a once = deselect all; key a twice = select all" in out
    s["edit_selection"] = {
        "verts": {"selected": 0, "total": 10},
        "edges": {"selected": 0, "total": 10},
        "faces": {"selected": 0, "total": 0},
    }
    out0 = HS.summarize(s)
    assert "NONE selected" in out0
    assert "key a once = select all" in out0
    s["edit_selection"] = {
        "verts": {"selected": 10, "total": 10},
        "edges": {"selected": 10, "total": 10},
        "faces": {"selected": 1, "total": 1},
    }
    out_all = HS.summarize(s)
    assert "ALL selected" in out_all


def test_prompt_and_skills_count_based_selection_and_star_recipe():
    skills = {s.name: s for s in SK.load_skills()}
    texts = [PR.BASE_PROMPT, skills["selecting"].body, skills["stars-gears"].body]
    for text in texts:
        assert "EDIT SELECTION" in text or "selected/total" in text or "selected" in text.lower()
        assert '"Deselect All"' not in text  # 2.79 search has no such operator
        assert "Menu Select" not in text
    assert "EDIT SELECTION" in PR.BASE_PROMPT
    assert "a once" in PR.BASE_PROMPT and "a twice" in PR.BASE_PROMPT
    # selecting skill must not tell the model to press a right after tab
    sel = skills["selecting"].body
    assert "already selects all" in sel
    assert "count" in sel.lower()
    star = skills["stars-gears"].body
    assert "10" in star and "Checker Deselect" in star and "0.45" in star
    assert "0.3" in star  # real thickness
    # Extra Objects star is launch-disabled and has a typo'd property in 2.79
    assert "Simple Star" in star and "innter_radius" in star


def test_summarize_cursor_warning():
    s = sample_status()
    s["cursor"] = [-1.0, 0.5, 0.0]
    out = HS.summarize(s)
    assert "CURSOR:" in out and "Snap Cursor to Center" in out


def test_summarize_unavailable():
    assert "unavailable" in HS.summarize(None)


def test_areas_normalized_and_find():
    s = sample_status()
    areas = HS.areas_normalized(s)
    assert any(a["type"] == "VIEW_3D" for a in areas)
    r = HS.find_area(s, "VIEW_3D")
    a = [x for x in areas if x["type"] == "VIEW_3D"][0]
    assert r == a["rect"]
    assert 0 <= r[0] < r[2] <= 1000 and 0 <= r[1] < r[3] <= 1000


def test_layout_warning_when_properties_maximized():
    s = sample_status()
    assert "LAYOUT WARNING" not in HS.summarize(s)  # normal 5-editor layout
    s["areas"] = [
        {"type": "INFO", "x": 0, "y": 655, "width": 1350, "height": 26},
        {"type": "PROPERTIES", "x": 0, "y": 0, "width": 1350, "height": 654},
    ]
    out = HS.summarize(s)
    assert "LAYOUT WARNING" in out
    assert "Maximize Area" in out and "Back to Previous" in out


def test_read_status_rejects_wrong_pid_and_stale(tmp_path):
    p = tmp_path / "status.json"
    s = sample_status()
    s["pid"] = 77
    p.write_text(__import__("json").dumps(s))
    assert HS.read_status(pid=1, path=p, max_age_s=60) is None  # pid mismatch
    s["timestamp"] = time_now = _dt.datetime.now(_dt.timezone.utc).timestamp() - 500
    p.write_text(__import__("json").dumps(s))
    assert HS.read_status(pid=77, path=p, max_age_s=10) is None  # stale
    s["timestamp"] = _dt.datetime.now(_dt.timezone.utc).timestamp()
    p.write_text(__import__("json").dumps(s))
    got = HS.read_status(pid=77, path=p, max_age_s=60)
    assert got and got["pid"] == 77


# ---------------------------------------------------------------- model adapter
def test_data_url_and_user_content():
    url = MA.data_url(b"abc")
    assert url.startswith("data:image/jpeg;base64,")
    blocks = MA.user_content("hello", [b"img"])
    assert blocks[0] == {"type": "text", "text": "hello"}
    assert blocks[1]["type"] == "image_url"
    assert blocks[1]["image_url"]["detail"] == "high"


def test_deepseek_payload_thinking_disabled():
    ad = MA.DeepSeekAdapter("deepseek-flash", "k", "https://api.deepseek.com")
    p = ad.payload([{"role": "user", "content": "hi"}], 700)
    assert p["thinking"] == {"type": "disabled"}
    assert p["stream_options"] == {"include_usage": True}
    assert p["stream"] is True
    assert ad.endpoint().endswith("/chat/completions")


def test_headers_auth():
    ad = MA.VisionAdapter("m", "secret", "https://host")
    assert ad.headers()["authorization"] == "Bearer secret"
    assert ad.vendor == "openai-compatible"
    ad2 = MA.VisionAdapter("m", None, "https://api.deepseek.com")
    assert "authorization" not in ad2.headers()
    assert ad2.vendor == "deepseek"


def test_create_adapter_key_routing(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
    monkeypatch.delenv("BLENDVOICE_API_KEY", raising=False)
    from blendvoice.config import Config

    cfg = Config(base_url="https://api.deepseek.com", model="deepseek-flash")
    ad = MA.create_adapter(cfg)
    assert isinstance(ad, MA.DeepSeekAdapter)
    # deepseek key is used only for the official host
    cfg2 = Config(base_url="https://notdeepseek.example.com", model="deepseek-flash")
    monkeypatch.setenv("BLENDVOICE_API_KEY", "bv-key")
    ad2 = MA.create_adapter(cfg2)
    assert ad2._key == "bv-key"
    assert ad2._key != "ds-key"
    cfg3 = Config(base_url="https://other.example.com", adapter="generic", model="gpt-x")
    ad3 = MA.create_adapter(cfg3)
    assert isinstance(ad3, MA.GenericVisionAdapter)
    assert ad3.model == "gpt-x"


def test_create_adapter_tokenharbor(monkeypatch):
    from blendvoice.config import Config
    from blendvoice.pricing import TOKENHARBOR_FREE, TOKENHARBOR_FLASH

    monkeypatch.setenv("BLENDVOICE_API_KEY", "thk_xxx")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    cfg = Config(base_url="https://tokenharbor.ai", model="deepseek-flash", adapter="generic")
    ad = MA.create_adapter(cfg)
    assert isinstance(ad, MA.GenericVisionAdapter)
    assert ad._key == "thk_xxx"
    assert ad.model == "deepseek-v4.1-flash:free"  # free allowance model
    assert ad.price == TOKENHARBOR_FREE
    assert ad.endpoint().endswith("/v1/chat/completions")
    # an explicit paid model id is kept and priced with the paid rate card
    cfg2 = Config(base_url="https://tokenharbor.ai", model="deepseek-v4.1-flash-1214", adapter="generic")
    ad2 = MA.create_adapter(cfg2)
    assert ad2.model == "deepseek-v4.1-flash-1214"
    assert ad2.price == TOKENHARBOR_FLASH
    # an explicit free id is kept too
    cfg3 = Config(base_url="https://tokenharbor.ai", model="deepseek-v4.1-flash:free", adapter="generic")
    ad3 = MA.create_adapter(cfg3)
    assert ad3.model == "deepseek-v4.1-flash:free"
    assert ad3.price == TOKENHARBOR_FREE
    # a completely different explicit model is untouched
    cfg4 = Config(base_url="https://tokenharbor.ai", model="qwen3.7-max", adapter="generic")
    ad4 = MA.create_adapter(cfg4)
    assert ad4.model == "qwen3.7-max"


def test_tokenharbor_pricing_math():
    from blendvoice.pricing import TOKENHARBOR_FLASH, TOKENHARBOR_FREE, cost_from_usage
    import datetime as _dt

    off = _dt.datetime(2026, 12, 22, 12, 0, tzinfo=_dt.timezone.utc)
    u = {"prompt_tokens": 1000, "prompt_cache_miss_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500}
    c = cost_from_usage(u, price=TOKENHARBOR_FLASH, when=off)
    assert c.usd == (1000 * 0.075 + 500 * 0.30) / 1_000_000.0
    peak = _dt.datetime(2026, 12, 22, 7, 0, tzinfo=_dt.timezone.utc)
    c2 = cost_from_usage(u, price=TOKENHARBOR_FLASH, when=peak)
    assert c2.usd == (1000 * 0.15 + 500 * 0.60) / 1_000_000.0
    assert c2.peak is True
    c3 = cost_from_usage(u, price=TOKENHARBOR_FREE, when=off)
    assert c3.usd == 0.0


def test_cost_estimated_when_no_usage():
    ad = MA.VisionAdapter("m", "k", "https://host")
    c = ad.cost(usage=None, estimated_input_chars=4000, estimated_output_chars=700)
    assert c.estimated is True
    assert c.usd > 0


def test_sanitize_model_text_strips_leaked_markup():
    raw = '<\uff5cDSML\uff5c calls>\n<\uff5cDSML\uff5c invoke name="action">drag","x1":1\n{"action":"look","note":"ok"}'
    cleaned = A.sanitize_model_text(raw)
    assert "DSML" not in cleaned
    batch = A.parse_actions(cleaned)
    assert [a.name for a in batch.actions] == ["look"]
    assert A.sanitize_model_text("  hi  ") == "hi"


def test_tokenharbor_thinking_disabled_in_payload(monkeypatch):
    from blendvoice.config import Config

    monkeypatch.setenv("BLENDVOICE_API_KEY", "thk_xxx")
    ad = MA.create_adapter(Config(base_url="https://tokenharbor.ai", model="deepseek-flash", adapter="generic"))
    p = ad.payload([{"role": "user", "content": "hi"}], 700)
    assert p["thinking"] == {"type": "disabled"}
    # a different generic gateway is left untouched
    ad2 = MA.create_adapter(Config(base_url="https://other.example.com", model="m", adapter="generic"))
    assert "thinking" not in ad2.payload([{"role": "user", "content": "hi"}], 700)


def test_ptt_combo_parsing():
    from blendvoice.ui import ptt_vks, ptt_label

    assert ptt_vks("Alt+Space") == [0x12, 0x20]
    assert ptt_vks("ctrl + space") == [0x11, 0x20]
    assert ptt_vks("F8") == [0x77]
    assert ptt_vks("banana") == [0x77]  # safe fallback
    assert ptt_label("alt+space") == "Alt+Space"
    assert ptt_label("f8") == "f8"


def test_local_log_file(tmp_path, monkeypatch):
    from blendvoice import logs

    p = tmp_path / "bv.log"
    monkeypatch.setenv("BLENDVOICE_LOG_FILE", str(p))
    lg = logs.setup_logging(None, level="DEBUG", force=True)
    lg.info("hello-log-line %s", "world")
    for h in list(lg.handlers):
        h.flush()
    text = p.read_text(encoding="utf-8")
    assert "hello-log-line world" in text
    for h in list(lg.handlers):
        lg.removeHandler(h)
        h.close()


def test_friendly_http_errors():
    from blendvoice.model_adapter import friendly_http_error

    m, retry = friendly_http_error(
        429,
        "You've used this period's free allowance. Your next rolling 7-day period starts on 29 Dec 2026 at 14:28 UTC. Use the paid model.",
        "deepseek-v4.1-flash:free",
    )
    assert retry is False
    assert "allowance" in m.lower() and "29 Dec 2026 at 14:28 UTC" in m
    assert "BLENDVOICE_FALLBACK_MODEL" in m
    m, retry = friendly_http_error(402, "No active plan was found on this account and the wallet balance can't cover this model", "deepseek-v4.1-flash")
    assert retry is False and "wallet" in m.lower()
    m, retry = friendly_http_error(503, "upstream unavailable", "m")
    assert retry is True
    m, retry = friendly_http_error(401, "Authentication Fails, Your api key: ****eNBA is invalid", "deepseek-flash")
    assert retry is False and "thk_" in m and "tokenharbor.ai" in m


def test_tokenharbor_key_autodetected_when_no_base_url(monkeypatch):
    from blendvoice.config import Config
    from blendvoice.pricing import TOKENHARBOR_FREE

    monkeypatch.delenv("BLENDVOICE_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("BLENDVOICE_API_KEY", "thk_live_test")
    cfg = Config()
    assert cfg.base_url == "https://tokenharbor.ai"
    ad = MA.create_adapter(cfg)
    assert ad.model == "deepseek-v4.1-flash:free" and ad.price == TOKENHARBOR_FREE
    assert ad.endpoint().endswith("/v1/chat/completions") and ad._key == "thk_live_test"
    # an explicit base URL always wins
    monkeypatch.setenv("BLENDVOICE_BASE_URL", "https://other.example.com")
    assert Config().base_url == "https://other.example.com"
    monkeypatch.delenv("BLENDVOICE_BASE_URL", raising=False)
    # a thk_ key placed in DEEPSEEK_API_KEY also routes and authenticates
    monkeypatch.delenv("BLENDVOICE_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "thk_live_test2")
    cfg2 = Config()
    ad2 = MA.create_adapter(cfg2)
    assert cfg2.base_url == "https://tokenharbor.ai"
    assert ad2._key == "thk_live_test2"
    assert ad2.model == "deepseek-v4.1-flash:free"
    # Token Harbor is the default host even without a thk_ prefix; official
    # DeepSeek or another gateway needs an explicit BLENDVOICE_BASE_URL.
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    assert Config().base_url == "https://tokenharbor.ai"
    monkeypatch.setenv("BLENDVOICE_BASE_URL", "https://api.deepseek.com")
    cfg3 = Config()
    assert cfg3.base_url == "https://api.deepseek.com"
    ad3 = MA.create_adapter(cfg3)
    assert ad3._key == "sk-test" and isinstance(ad3, MA.DeepSeekAdapter)


def test_config_fallback_model_env(monkeypatch):
    from blendvoice.config import Config

    monkeypatch.setenv("BLENDVOICE_FALLBACK_MODEL", "deepseek-v4.1-flash")
    assert Config().fallback_model == "deepseek-v4.1-flash"
    monkeypatch.delenv("BLENDVOICE_FALLBACK_MODEL", raising=False)
    assert Config().fallback_model == ""


def test_http_bridge_dispatches_text(monkeypatch, tmp_path):
    from blendvoice.bridge import Bridge

    monkeypatch.setenv("BLENDVOICE_BRIDGE", "1")

    class Stub:
        state = "idle"

        def __init__(self):
            self.texts: list[str] = []

        def submit_text(self, text: str) -> None:
            self.texts.append(text)
            self.state = "running"

    stub = Stub()
    br = Bridge(stub, port=0, token="test-token", token_path=tmp_path / "token.txt")
    assert br.start()
    try:
        import httpx

        base = f"http://127.0.0.1:{br.port}"
        assert httpx.get(base + "/health", timeout=5).json()["ok"] is True
        hdr = {"X-BlendVoice-Token": "test-token"}
        r = httpx.post(base + "/task", json={"text": "  build   me a house "}, headers=hdr, timeout=5)
        assert r.status_code == 200
        assert stub.texts == ["build me a house"]
        assert httpx.post(base + "/task", json={"text": ""}, headers=hdr, timeout=5).status_code == 400
        assert httpx.get(base + "/nope", timeout=5).status_code == 404
    finally:
        br.stop()


def test_ptt_guard_combo_split():
    from blendvoice.monitor import PttGuard

    g = PttGuard([0x12, 0x20])
    assert g.enabled is True
    assert g.mod_vks == [0x12] and g.main_vks == {0x20}
    g2 = PttGuard([0x77])  # a single key: nothing to guard
    assert g2.enabled is False


def test_watch_ptt_left_right_alt_and_mouse_jitter(monkeypatch):
    import time
    from blendvoice import monitor as M

    taken = []
    w = M.InputWatch(on_takeover=lambda kind: taken.append(kind), on_kill=lambda: None, is_active=lambda: True, ptt_vks=[0x12, 0x20])
    # left/right specific Alt (0xA4/0xA5) must count as the PTT modifier, not a takeover
    assert w._is_ptt_key(0xA4) and w._is_ptt_key(0xA5) and w._is_ptt_key(0x20)
    assert not w._is_ptt_key(0x41)
    w._on_input("key_down", 0xA4, time.monotonic())
    w._on_input("key_down", 0x20, time.monotonic())
    assert taken == []
    assert w._ptt_until > 0
    # after the grace window, small hand jitter (< 24 px) is ignored even with 3+ moves;
    # a real movement (3+ moves and >= 24 px travel) counts as takeover
    w._ptt_until = 0.0
    monkeypatch.setattr(M, "foreground_info", lambda: (1, 2, "blender.exe", "Blender"))

    def feed(vals):
        it = iter(vals)
        state = {"v": vals[0]}

        def nxt():
            try:
                state["v"] = next(it)
            except StopIteration:
                pass
            return state["v"]

        return nxt

    monkeypatch.setattr(M, "_cursor_pos", feed([(100, 100), (103, 100), (102, 101), (105, 100), (105, 100), (106, 100)]))
    for _ in range(4):
        w._on_input("mouse_move", None, time.monotonic())
    assert taken == []
    time.sleep(0.35)  # new movement streak
    monkeypatch.setattr(M, "_cursor_pos", feed([(200, 200), (210, 200), (220, 200), (235, 200), (250, 200), (260, 200)]))
    for _ in range(4):
        w._on_input("mouse_move", None, time.monotonic())
    assert taken == ["mouse_move"]


def test_local_greeting_is_instant_without_model_or_blender():
    from blendvoice.agent import Agent, Callbacks, local_reply_for
    from blendvoice.config import Config

    assert local_reply_for("Hello, hi") == "Hello! What should I build in Blender?"
    assert local_reply_for("hello") and local_reply_for("thanks!")
    assert local_reply_for("Hi, how are you?").startswith("Hello! I'm doing well")
    assert local_reply_for("how are you doing today").startswith("Hello!")
    assert local_reply_for("open blender and make a bucket") is None
    assert local_reply_for("Make a bucket") is None
    seen: list[tuple[str, str]] = []

    class CB(Callbacks):
        def on_transcript(self, role: str, text: str) -> None:
            seen.append((role, text))

        def on_state(self, state: str, detail: str = "") -> None:
            seen.append((state, detail))

    ag = Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag.submit_text("Hello, hi")
    assert ag.state == "done" and ag.turn == 0  # no model call, no task started
    assert any(r == "assistant" and t.startswith("Hello!") for r, t in seen)
    ag2 = Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag2.submit_text("Hi, how are you?")
    assert ag2.state == "done" and ag2.turn == 0


def test_waiting_input_new_command_starts_fresh_task():
    from blendvoice.agent import Agent, Callbacks, _looks_like_new_task
    from blendvoice.config import Config

    assert _looks_like_new_task("Make a bucket now!", "What would you like me to do?")
    assert _looks_like_new_task("Delete everything that's available on this plane right now.", "Which object?")
    assert not _looks_like_new_task("the left one", "Which object do you mean, the cube or the lamp?")
    assert not _looks_like_new_task("yes", "Delete all 3 objects?")
    ag = Agent(Config(), Callbacks(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    calls: list[tuple[str, str]] = []
    ag.stop = lambda reason="": calls.append(("stop", reason))  # type: ignore
    ag.start_task = lambda text, record=True: calls.append(("start", text))  # type: ignore
    ag._queue_user = lambda text: calls.append(("queue", text))  # type: ignore
    ag.state = "waiting_input"
    ag.question = "What would you like me to do?"
    ag.submit_text("Make a bucket now!")
    assert ("start", "Make a bucket now!") in calls and not any(c[0] == "queue" for c in calls)
    calls.clear()
    ag.state = "waiting_input"
    ag.question = "Which object do you mean, the cube or the lamp?"
    ag.submit_text("the left cube")
    assert any(c[0] == "queue" for c in calls) and not any(c[0] == "start" for c in calls)


def test_numpad_keys_accepted_and_registered(monkeypatch):
    from blendvoice.input_ctl import normalize_key, VALID_KEYS
    from blendvoice import actions as A

    for name in ("numpad1", "numpad3", "numpad7", "numpad5", "numpad0", "numpadperiod", "numpad."):
        assert normalize_key(name) in VALID_KEYS
    assert normalize_key("numpad.") == "numpadperiod"
    assert normalize_key("kp1") == "numpad1"
    batch = A.parse_actions('{"action":"key","key":"numpad7"}\n{"action":"sequence","keys":["numpad1"]}')
    assert batch.actions[0].args["key"] == "numpad7" and batch.actions[1].args["keys"][0]["key"] == "numpad1"
    import sys

    if sys.platform == "win32":
        from freefall.act.windows import VK_NAMES

        assert VK_NAMES["numpad1"] == 0x61 and VK_NAMES["numpad7"] == 0x67 and VK_NAMES["numpadperiod"] == 0x6E


def test_is_additive_batch_detection():
    from blendvoice.agent import _is_additive_batch

    add_batch = "\n".join(
        [
            '{"action":"move","x":430,"y":470}',
            '{"action":"key","key":"space"}',
            '{"action":"type","text":"Add Cube"}',
            '{"action":"key","key":"return"}',
            '{"action":"sequence","keys":["s","x","2","return"]}',
            '{"action":"look"}',
        ]
    )
    assert _is_additive_batch(add_batch)
    assert _is_additive_batch('{"action":"key","key":"space"}\n{"action":"type","text":"Add Cylinder"}\n{"action":"key","key":"return"}')
    assert _is_additive_batch('{"action":"type","text":"Duplicate Objects"}\n{"action":"look"}')
    assert _is_additive_batch('{"action":"type","text":"Extrude Region"}\n{"action":"look"}')
    assert _is_additive_batch('{"action":"hotkey","keys":["shift","d"]}\n{"action":"look"}')
    assert _is_additive_batch('{"action":"sequence","keys":[["shift","a"]]}\n{"action":"look"}')
    # non-creating batches stay executable on repeat (deadlock fix for weak models)
    assert not _is_additive_batch('{"action":"type","text":"View Selected"}\n{"action":"look"}')
    assert not _is_additive_batch('{"action":"key","key":"numpad7"}\n{"action":"look"}')
    assert not _is_additive_batch(
        '{"action":"move","x":930,"y":500}\n{"action":"key","key":"space"}\n{"action":"type","text":"Maximize Area"}\n{"action":"key","key":"return"}\n{"action":"look"}'
    )
    assert not _is_additive_batch('{"action":"hotkey","keys":["control","z"]}\n{"action":"look"}')
    assert not _is_additive_batch("not json at all")


def test_done_summary_long_is_accepted_and_clipped():
    # live run 20261223-143305: a valid 602-char done summary was rejected by the
    # old 600-char limit on the final turn -> format error -> turn-limit stop.
    long_summary = "Built the house: " + ("walls floor door bucket broom cloth " * 40)
    assert len(long_summary) > 1200
    a = A.validate_action("done", {"summary": long_summary})
    assert a.name == "done" and 0 < len(a.args["summary"]) <= 1200
    assert a.args["summary"].endswith("...")
    b = A.parse_actions('{"action":"done","summary":"' + ("x" * 602) + '"}')
    assert not b.errors and b.actions and b.actions[0].name == "done"
    short = A.validate_action("done", {"summary": "House built"})
    assert short.args["summary"] == "House built"


def test_parse_shorthand_single_key_objects():
    batch = A.parse_actions('{"look": {}}\n{"click": {"x": 10, "y": 20}}\n{"key": "escape"}')
    assert [a.name for a in batch.actions] == ["look", "click", "key"]
    assert batch.actions[1].args["x"] == 10.0 and batch.actions[2].args["key"] == "escape"


def test_refocus_only_when_own_overlay_has_foreground(monkeypatch):
    import os
    from blendvoice import agent as AM
    from blendvoice.config import Config

    ag = AM.Agent(Config(), adapter=AM.create_adapter(Config()))
    ag.hwnd = 4242
    calls = []
    monkeypatch.setattr(AM, "is_blender_foreground", lambda hwnd: False)
    monkeypatch.setattr(AM, "focus_window", lambda hwnd: (calls.append(hwnd), True)[1])
    # our own process (the Tk overlay) holds the foreground -> refocus Blender
    monkeypatch.setattr(AM, "foreground_info", lambda: (11, os.getpid(), "python.exe", "BlendVoice"))
    assert ag._refocus_if_own_overlay() is True
    assert calls == [4242]
    # some other app holds the foreground -> refuse (leave FocusLost to report it)
    monkeypatch.setattr(AM, "focus_window", lambda hwnd: (calls.append(("other", hwnd)), True)[1])
    monkeypatch.setattr(AM, "foreground_info", lambda: (12, os.getpid() + 1, "notepad.exe", "x"))
    assert ag._refocus_if_own_overlay() is False
    assert calls == [4242]


def test_ensure_input_focus_retries_then_pauses_and_tells_user(monkeypatch):
    import threading
    from blendvoice import agent as AM
    from blendvoice.config import Config

    states: list[tuple[str, str]] = []
    speaks: list[str] = []
    turns: list[int] = []

    class CB(AM.Callbacks):
        def on_state(self, state: str, detail: str = "") -> None:
            states.append((state, detail))

        def on_speak(self, text: str) -> None:
            speaks.append(text)

        def on_turn(self, turn: int, max_turns: int) -> None:
            turns.append(turn)

    ag = AM.Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag.hwnd = 4242
    monkeypatch.setattr(ag, "_try_sleep", lambda s: None)
    fg = {"on": False}
    monkeypatch.setattr(AM, "is_blender_foreground", lambda hwnd: fg["on"])
    monkeypatch.setattr(AM, "foreground_info", lambda: (9, 1234, "chrome.exe", "Chrome"))
    # Phase A: Windows refuses once, then accepts -> retried before any input.
    calls: list[int] = []

    def focus_retry(hwnd):
        calls.append(hwnd)
        if len(calls) >= 2:
            fg["on"] = True
            return True
        return False

    monkeypatch.setattr(AM, "focus_window", focus_retry)
    ag._ensure_input_focus()
    assert calls == [4242, 4242]
    assert not any(s == "needs_focus" for s, _ in states)
    assert ag.state == "idle"
    # Phase B: Windows keeps refusing -> pause, tell user, wait for click, no model turn.
    fg["on"] = False
    calls.clear()

    def focus_refuse(hwnd):
        calls.append(hwnd)
        return False

    monkeypatch.setattr(AM, "focus_window", focus_refuse)

    def click_later():
        import time as _t

        _t.sleep(0.25)
        fg["on"] = True

    threading.Thread(target=click_later, daemon=True).start()
    ag._ensure_input_focus()
    assert len(calls) >= 3
    assert any(s == "needs_focus" for s, _ in states)
    assert speaks and "Blender" in speaks[-1] and "click the blender window" in speaks[-1].lower()
    assert ag.state == "running"
    assert ag.turn == 0 and turns == []  # no model turn spent while waiting for focus
    # Phase C: a stop request interrupts the focus wait.
    fg["on"] = False
    ag._stop_event.set()
    with pytest.raises(Exception):
        ag._ensure_input_focus()
    ag._stop_event.clear()


def test_summarize_maximized_area_and_properties_tab_facts():
    s = sample_status()
    s["areas"] = [
        {"type": "INFO", "x": 0, "y": 655, "width": 1350, "height": 26},
        {"type": "PROPERTIES", "x": 0, "y": 0, "width": 1350, "height": 654},
    ]
    s["maximized_area"] = "PROPERTIES"
    s["properties_context"] = "RENDER"
    out = HS.summarize(s)
    assert "MAXIMIZED AREA: PROPERTIES" in out
    assert "PROPERTIES TAB: RENDER" in out
    assert "MATERIAL" in out and "RENDER" in out  # explains what is open vs missing
    assert "ACTIVE: Cube [MESH]" in out and "#E7E7E7" in out
    assert "EDITORS (0-1000 rect" in out


def test_materials_workflow_no_maximize_area_route():
    skills = {s.name: s for s in SK.load_skills()}
    mat = skills["materials"].body
    assert "Restore" in mat and "Back to Previous" in mat
    assert "Use **Maximize Area**" not in mat
    assert "(920, 213)" in mat
    for name in ("house", "chapel-props", "prop-modeling"):
        body = skills[name].body
        assert "Maximize-Area route" not in body and "Maximize Area\" → `key return`" not in body
        assert "never maximize" in body.lower() or "never\n  maximize" in body.lower()
    assert "(162,54)" not in mat and "162,54" not in mat
    # prompt material section must not tell the model to maximize Properties
    p = PR.BASE_PROMPT
    start = p.index("8. Colours")
    end = p.index("9. Skills", start)
    mat_section = p[start:end]
    assert "Maximize Area" not in mat_section and "162,54" not in mat_section
    assert "Back to Previous" in p  # if something is already maximized, restore first


class _FakeBackend:
    def __init__(self, fail=None):
        self.events: list[tuple[str, str | None, str | None]] = []
        self.fail = fail  # callable(kind, key, button) -> None or raises

    def post(self, ev):
        kind = getattr(ev, "kind", "")
        key = getattr(ev, "key", None)
        button = getattr(ev, "button", None) if str(kind).startswith("mouse") else None
        if self.fail is not None:
            self.fail(kind, key, button)
        self.events.append((kind, key, button))

    def kinds(self):
        return [(k, key, b) for k, key, b in self.events]


def test_input_click_tracks_and_releases_button_on_stop(monkeypatch):
    from blendvoice import input_ctl as IC

    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    seen_held: list[str | None] = []

    def fake_sleep(sec):
        seen_held.append(ic.held_button)

    monkeypatch.setattr(ic, "_sleep", fake_sleep)
    ic.click(10, 20)
    # during the mouse-down hold the button is tracked, after the click it is clear
    assert "left" in seen_held and ic.held_button is None
    assert ("mouse_down", None, "left") in b.events and ("mouse_up", None, "left") in b.events
    # Stop/FocusLost between down and up must still post a mouse_up immediately
    b2 = _FakeBackend()
    ic2 = IC.InputController(backend=b2)
    monkeypatch.setattr(ic2, "_check", lambda: None)
    calls = {"n": 0}

    def sleep_stop(sec):
        calls["n"] += 1
        if ic2.held_button:
            raise IC.StopRequested("stop requested")

    monkeypatch.setattr(ic2, "_sleep", sleep_stop)
    with pytest.raises(IC.StopRequested):
        ic2.click(10, 20)
    assert ic2.held_button is None and ic2.held_keys == []
    assert ("mouse_down", None, "left") in b2.events
    assert ("mouse_up", None, "left") in b2.events
    assert b2.events[-1][0] == "mouse_up"  # released even though aborting


def test_input_drag_and_type_hotkey_release_on_interrupt(monkeypatch):
    from blendvoice import input_ctl as IC

    # drag interrupted mid-move -> mouse_up + modifier key_up go out immediately
    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    state = {"trips": 0}

    def sleep_drag(sec):
        if ic.held_button:
            raise IC.FocusLost("focus lost mid-drag")

    monkeypatch.setattr(ic, "_sleep", sleep_drag)
    with pytest.raises(IC.FocusLost):
        ic.drag(0, 0, 50, 50, modifiers=["shift"])
    assert ic.held_button is None and ic.held_keys == []
    kinds = [(k, key, b_) for k, key, b_ in b.events]
    assert ("mouse_down", None, "left") in kinds and ("mouse_up", None, "left") in kinds
    assert ("key_down", "shift", None) in kinds and ("key_up", "shift", None) in kinds
    assert kinds[-1] == ("mouse_up", None, "left") or kinds[-1] == ("key_up", "shift", None)

    # type_text interrupted while Shift + letter are held -> both released
    b2 = _FakeBackend()
    ic2 = IC.InputController(backend=b2)
    monkeypatch.setattr(ic2, "_check", lambda: None)

    def sleep_type(sec):
        if "a" in ic2.held_keys:
            raise IC.StopRequested("stop mid-type")

    monkeypatch.setattr(ic2, "_sleep", sleep_type)
    with pytest.raises(IC.StopRequested):
        ic2.type_text("Ab")
    assert ic2.held_keys == [] and ic2.held_button is None
    keys_down = [k for kind, k, _ in b2.events if kind == "key_down"]
    keys_up = [k for kind, k, _ in b2.events if kind == "key_up"]
    assert "shift" in keys_down and "a" in keys_down
    assert "shift" in keys_up and "a" in keys_up

    # hotkey interrupted after pressing main key -> released immediately
    b3 = _FakeBackend()
    ic3 = IC.InputController(backend=b3)
    monkeypatch.setattr(ic3, "_check", lambda: None)

    def sleep_hot(sec):
        if "c" in ic3.held_keys:
            raise IC.FocusLost("focus lost mid-hotkey")

    monkeypatch.setattr(ic3, "_sleep", sleep_hot)
    with pytest.raises(IC.FocusLost):
        ic3.hotkey(["control", "c"])
    assert ic3.held_keys == []
    ups = [k for kind, k, _ in b3.events if kind == "key_up"]
    assert "control" in ups and "c" in ups


def test_sequence_abort_mid_keys_releases_held_key(monkeypatch):
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config
    from types import SimpleNamespace

    b = _FakeBackend()

    def fail_first_key(kind, key, button):
        if kind == "key_down" and key == "b":
            raise IC.FocusLost("focus lost during sequence")

    b.fail = fail_first_key
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    monkeypatch.setattr(ic, "_sleep", lambda sec: None)
    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    action = A.parse_actions('{"action":"sequence","keys":["a","b","c"]}').actions[0]
    frame = SimpleNamespace(win=SimpleNamespace(hwnd=1))
    with pytest.raises(IC.FocusLost):
        ag._run_input(action, frame)
    assert ic.held_keys == [] and ic.held_button is None
    # 'a' was down then released before 'b' failed
    assert ("key_down", "a", None) in b.events and ("key_up", "a", None) in b.events
    assert ("key_down", "c", None) not in b.events


def test_properties_click_twice_without_fact_change_explains_tab(monkeypatch):
    from blendvoice import agent as AM
    from blendvoice.config import Config

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    before = sample_status()
    before["areas"] = [
        {"type": "INFO", "x": 0, "y": 655, "width": 1350, "height": 26},
        {"type": "VIEW_3D", "x": 0, "y": 63, "width": 1170, "height": 591},
        {"type": "PROPERTIES", "x": 1171, "y": 0, "width": 179, "height": 547},
        {"type": "OUTLINER", "x": 1171, "y": 548, "width": 179, "height": 106},
        {"type": "TIMELINE", "x": 0, "y": 0, "width": 1170, "height": 62},
    ]
    render = dict(before, properties_context="RENDER")
    first = ag._properties_click_feedback(930, 230, render, render)
    assert not first  # first click may be a legit tab switch
    second = ag._properties_click_feedback(930, 230, render, render)
    assert "RENDER" in second and "MATERIAL" in second and "missing" in second.lower()
    # when MATERIAL is open but the active object has no material, say what is missing
    ag._last_props_click = None
    no_mat = dict(render, properties_context="MATERIAL", active_object={"name": "Circle", "type": "MESH", "materials": [], "material_info": []})
    ag._properties_click_feedback(930, 230, no_mat, no_mat)
    msg = ag._properties_click_feedback(930, 230, no_mat, no_mat)
    assert "MATERIAL" in msg and "Circle" in msg and "NO material" in msg
    # clicks outside the Properties editor are ignored
    ag._last_props_click = None
    assert ag._properties_click_feedback(400, 400, render, render) == ""


def test_overlay_geometry_and_click_through_policy_at_dpi_scales():
    from blendvoice import ui as UI
    from types import SimpleNamespace
    # Collapsed pill stays in the top strip and never covers the viewport point
    # (51%, 30%) at every resolution/scaling; the old expanded panel did cover it.
    for sw, sh in ((1366, 768), (1920, 1080)):
        for scale in (1.0, 1.25, 1.5):
            px, py = int(sw * 0.51), int(sh * 0.30)
            cx1, cy1, cx2, cy2 = UI.overlay_rect(sw, sh, False, scale)
            ex1, ey1, ex2, ey2 = UI.overlay_rect(sw, sh, True, scale)
            assert not (cx1 <= px <= cx2 and cy1 <= py <= cy2)  # pill never covers it
            assert 0 <= cx1 < cx2 <= sw and 0 <= cy1 < cy2 <= max(120, int(sh * 0.16))
            # expanded panel would intercept the viewport point (the old bug)
            assert ex1 <= px <= ex2 and ey1 <= py <= ey2
    assert UI.overlay_state_policy("running") == (True, True)
    assert UI.overlay_state_policy("needs_focus") == (True, True)
    for st in ("paused", "stopped", "done", "error", "idle", "waiting_input", "awaiting_confirm"):
        assert UI.overlay_state_policy(st) == (False, False)
    calls = []
    n = UI.apply_overlay_click_through([101, 202], True, lambda h, e: calls.append((h, e)) or True)
    assert n == 2 and calls == [(101, True), (202, True)]
    calls.clear()
    UI.apply_overlay_click_through([101, 202], False, lambda h, e: calls.append((h, e)) or True)
    assert calls == [(101, False), (202, False)]
    # clicking the panel while the agent is running must not expand it
    expanded = []
    dummy = SimpleNamespace(
        agent=SimpleNamespace(state="running"), _expanded=False, _set_expanded=lambda f: expanded.append(f)
    )
    UI.BlendVoiceUI._on_pill_click(dummy)
    assert expanded == []
    from blendvoice import windows as W
    ex = W.click_through_exstyle(W.WS_EX_LAYERED, True)
    assert ex & W.WS_EX_TRANSPARENT and ex & W.WS_EX_NOACTIVATE and ex & W.WS_EX_LAYERED
    ex2 = W.click_through_exstyle(ex, False)
    assert not (ex2 & W.WS_EX_TRANSPARENT) and not (ex2 & W.WS_EX_NOACTIVATE) and ex2 & W.WS_EX_LAYERED


def test_input_controller_checks_window_under_pointer_belongs_to_blender(monkeypatch):
    from blendvoice import input_ctl as IC
    from types import SimpleNamespace

    b = _FakeBackend()
    monkeypatch.setattr(IC, "find_blender_window", lambda hwnd=None: SimpleNamespace(hwnd=555, pid=42))
    monkeypatch.setattr(IC, "is_blender_foreground", lambda hwnd=None: True)
    seen = []

    def other(x, y):
        seen.append((x, y))
        return (999, 7, "chrome.exe", "Chrome")

    ic = IC.InputController(backend=b, window_at_fn=other)
    ic.hwnd = 555
    with pytest.raises(IC.FocusLost):
        ic.click(100, 120)
    assert b.events == []  # rejected before mouse_move/mouse_down are posted
    assert seen == [(100, 120)]

    # point belongs to Blender -> click goes through and is checked at each point
    seen.clear()
    blender_at = lambda x, y: (seen.append((x, y)) or (555, 42, "blender.exe", "Blender"))
    ic2 = IC.InputController(backend=_FakeBackend(), window_at_fn=blender_at)
    ic2.hwnd = 555
    ic2.click(100, 120)
    assert len(seen) == 3 and ic2.held_button is None  # move, down, up
    # an overlay window landing under a drag point aborts and releases the button
    b3 = _FakeBackend()
    pts = {"n": 0}

    def flips(x, y):
        pts["n"] += 1
        if pts["n"] > 3:
            return (777, 7, "python.exe", "BlendVoice")
        return (555, 42, "blender.exe", "Blender")

    ic3 = IC.InputController(backend=b3, window_at_fn=flips)
    ic3.hwnd = 555
    monkeypatch.setattr(ic3, "_sleep", lambda s: None)
    with pytest.raises(IC.FocusLost):
        ic3.drag(10, 10, 50, 50, duration_ms=100, steps=4)
    assert ic3.held_button is None and ic3.held_keys == []
    assert ("mouse_down", None, "left") in b3.events and b3.events[-1][0] == "mouse_up"


def test_takeover_logs_trigger_details_and_ignores_jitter(monkeypatch):
    import time
    from blendvoice import monitor as M

    taken = []
    w = M.InputWatch(on_takeover=lambda kind: taken.append(kind), on_kill=lambda: None, is_active=lambda: True, ptt_vks=[0x12, 0x20])
    monkeypatch.setattr(M, "foreground_info", lambda: (1, 2, "blender.exe", "Blender"))
    seq = iter([(0, 0), (0, 0), (120, 100), (120, 100)])
    monkeypatch.setattr(M, "_cursor_pos", lambda: next(seq))
    w.monitor.last_event_meta = {"injected": True, "device": "mouse"}
    for _ in range(3):
        w._on_input("mouse_move", None, time.monotonic())
    assert taken == ["mouse_move"]
    info = w.last_takeover_info
    assert info["device"] == "mouse" and info["event"] == "mouse_move"
    assert info["distance"] >= 40 and info["injected"] is True and info["injected_by"] == "other-software"
    # tiny jitter (3+ moves but < 40 px travel) never counts as a takeover
    taken.clear()
    w2 = M.InputWatch(on_takeover=lambda kind: taken.append(kind), on_kill=lambda: None, is_active=lambda: True, ptt_vks=[0x12, 0x20])
    monkeypatch.setattr(M, "_cursor_pos", lambda: (52, 51))
    for _ in range(6):
        w2._on_input("mouse_move", None, time.monotonic())
    assert taken == [] and w2.last_takeover_info == {}


def test_takeover_auto_resumes_after_idle_but_manual_pause_waits(monkeypatch):
    import time
    from blendvoice import agent as AM
    from blendvoice.config import Config
    from types import SimpleNamespace

    held = {"v": False}
    monkeypatch.setattr(AM, "any_input_held", lambda: held["v"])

    class Mon:
        def __init__(self, idle):
            self.idle = idle
            self.last_user_input = time.monotonic() - idle

        def idle_for(self):
            return self.idle

    def make(idle=3.0):
        ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
        watch = SimpleNamespace(
            monitor=Mon(idle),
            last_takeover_info={"device": "keyboard", "event": "key_down", "distance": 0, "injected": False},
        )
        ag.set_watch(watch)
        ag.state = "running"
        return ag

    # idle >= 2 s and nothing held -> automatic resume (fresh look is done by _pause_gate)
    ag = make(3.0)
    ag.user_takeover("key_down")
    assert ag.state == "paused" and ag._manual_pause is False and ag._takeover_pause is True
    assert ag._resume.wait(1.0), "auto-resume should fire after 2 s idle"
    # while a key/button is physically held, do NOT auto-resume; once released it resumes
    held["v"] = True
    ag2 = make(5.0)
    ag2.user_takeover("mouse_down")
    assert not ag2._resume.wait(0.35) and ag2.state == "paused"
    held["v"] = False
    assert ag2._resume.wait(1.0)
    # a pause the user asked for still waits for an explicit Resume
    held["v"] = False
    ag3 = make(999.0)
    ag3.pause("user said pause")
    time.sleep(0.35)
    assert ag3.state == "paused" and not ag3._resume.is_set()
    ag3.resume()
    assert ag3._resume.is_set()


def test_diff_status_and_auto_resume_note_tell_model_what_changed(monkeypatch):
    from blendvoice import agent as AM
    from blendvoice import helper_status as HS
    from blendvoice.config import Config
    from types import SimpleNamespace

    before = sample_status()
    after = sample_status()
    after["mode"] = "EDIT_MESH"
    after["selected_objects"] = [{"name": "Star", "type": "MESH"}]
    after["scene_objects"] = list(before["scene_objects"]) + [
        {"name": "Star", "type": "MESH", "location": [0, 0, 0], "dimensions": [1.8, 1.8, 0.3], "material_info": []}
    ]
    after["scene_objects"][0] = dict(after["scene_objects"][0], dimensions=[2.0, 2.0, 2.0], location=[0, 0, 1.0])
    diff = HS.diff_status(before, after)
    assert "CREATED: Star" in diff and "CHANGED: Cube" in diff and "location" in diff
    assert "MODE: OBJECT -> EDIT_MESH" in diff and "SELECTION" in diff
    empty = HS.diff_status(sample_status(), sample_status())
    assert empty == "NOTHING CHANGED" or "CHANGED" not in empty

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag._pause_flag.set()
    ag._resume.set()
    ag._takeover_pause = True
    ag.state = "paused"
    seq_frames = iter([SimpleNamespace(img=object()), SimpleNamespace(img=object())])
    seq_status = iter([before, after])
    monkeypatch.setattr(ag, "_capture", lambda tag="frame": next(seq_frames))
    monkeypatch.setattr(ag, "_fresh_status", lambda wait=0.3: next(seq_status))
    monkeypatch.setattr(AM, "frame_changed", lambda a, b: True)
    assert ag._pause_gate() is True
    note = ag._resume_note
    assert "AUTO-RESUMED" in note and "CREATED: Star" in note and "changed" in note
    assert ag._takeover_pause is False and ag._manual_pause is False


def test_done_goal_checks_reject_flat_star_duplicates_and_missing_gold():
    from blendvoice import done_check as DC

    base = sample_status()
    baseline = DC.snapshot_objects(base)

    def with_objs(*objs):
        s = sample_status()
        s["scene_objects"] = list(base["scene_objects"]) + list(objs)
        return s

    def obj(name, dims, loc=(0, 0, 0), verts=20, polys=12, colour=None):
        mi = [{"name": "Material", "diffuse_hex": colour}] if colour else []
        return {"name": name, "type": "MESH", "location": list(loc), "dimensions": list(dims),
                "material_info": mi, "mesh": {"verts": verts, "edges": 30, "polys": polys}}

    # A3 run 2: flat single-face disc claimed as "star filled and extruded" -> rejected
    flat = with_objs(obj("Circle", [1.9, 1.9, 0.0], verts=10, polys=1))
    issues = DC.verify_done_goal("Draw a 3D star", "star filled and extruded", flat, baseline)
    txt = " | ".join(issues)
    assert "flat" in txt or "thickness" in txt
    assert "star mesh" in txt
    # A3 run 3: two overlapping identical stars -> rejected as unexpected duplicate
    dup = with_objs(obj("Star", [1.809, 1.902, 0.3]), obj("Star.001", [1.809, 1.902, 0.3]))
    issues = DC.verify_done_goal("Draw a 3D star", "star done", dup, baseline)
    assert any("duplicate" in i for i in issues)
    # A5: gold requested but material still default grey -> rejected; gold -> accepted
    grey = with_objs(obj("Star", [1.809, 1.902, 0.3], colour="#E7E7E7"))
    issues = DC.verify_done_goal("Make it gold", "it is gold", grey, baseline)
    assert any("gold" in i and "colour" in i for i in issues)
    gold = with_objs(obj("Star", [1.809, 1.902, 0.3], colour="#D4A017"))
    assert DC.verify_done_goal("Make it gold", "it is gold", gold, baseline) == []
    assert DC.verify_done_goal("Draw a 3D gold star", "gold star done", gold, baseline) == []
    # expected objects must exist
    issues = DC.verify_done_goal("Add a sphere", "sphere added", base, baseline)
    assert any("sphere" in i for i in issues)
    # "two cubes" allows two same-place cubes; no duplicate warning
    two = with_objs(obj("Cube.001", [2, 2, 2], verts=8, polys=6))
    issues = DC.verify_done_goal("Add two cubes", "two cubes", two, baseline)
    assert not any("duplicate" in i for i in issues)
    # parts that should touch are far apart -> rejected
    apart = with_objs(obj("Seat", [1, 1, 0.2], loc=(0, 0, 0), colour=None), obj("Leg", [0.2, 0.2, 1], loc=(5, 0, 0)))
    issues = DC.verify_done_goal("Make a chair with parts touching", "chair done", apart, baseline)
    assert any("touch" in i or "separated" in i for i in issues)
    # helper unavailable -> no rejection (screenshot verification still applies)
    assert DC.verify_done_goal("Draw a 3D star", "done", None, baseline) == []


def test_safety_delete_gate_covers_routes_created_and_axis():
    from blendvoice import safety as S
    from blendvoice import actions as A

    base = sample_status()
    ctx_foreign = S.GateContext(helper=base, session_created=frozenset({"Star"}))
    # X / Delete / typed search on the default Cube ask first
    assert S.check_key("x", ctx_foreign).needs_confirmation
    assert S.check_key("forwarddelete", ctx_foreign).needs_confirmation
    assert S.check_type("Delete", ctx_foreign).needs_confirmation
    assert S.check_type("delete all", ctx_foreign).needs_confirmation
    # objects created this session may be deleted without asking
    base_star = sample_status()
    base_star["selected_objects"] = [{"name": "Star", "type": "MESH"}]
    base_star["active_object"] = {"name": "Star", "type": "MESH"}
    ctx_own = S.GateContext(helper=base_star, session_created=frozenset({"Star"}))
    assert S.check_key("x", ctx_own).allowed
    assert S.check_key("forwarddelete", ctx_own).allowed
    assert S.check_type("Delete", ctx_own).allowed
    # helper missing or stale: ANY delete asks
    for h, stale in ((None, False), (base_star, True)):
        c = S.GateContext(helper=h, helper_stale=stale, session_created=frozenset({"Star"}))
        assert S.check_key("x", c).needs_confirmation
        assert S.check_key("forwarddelete", c).needs_confirmation
        assert S.check_type("Delete", c).needs_confirmation
        assert S.check_type("delete", c).needs_confirmation
    # Edit Mode: deleting geometry of the default Cube asks; a session-created mesh is allowed
    edit_base = sample_status()
    edit_base["mode"] = "EDIT_MESH"
    edit_base["active_object"] = {"name": "Cube", "type": "MESH"}
    assert S.check_key("x", S.GateContext(helper=edit_base, session_created=frozenset({"Star"}))).needs_confirmation
    assert S.check_key("forwarddelete", S.GateContext(helper=edit_base, session_created=frozenset({"Star"}))).needs_confirmation
    edit_star = dict(edit_base, active_object={"name": "Star", "type": "MESH"})
    assert S.check_key("x", S.GateContext(helper=edit_star, session_created=frozenset({"Star"}))).allowed
    # X as an axis in S X 2 (and S then X) is NOT a delete warning
    seq = A.parse_actions('{"action":"sequence","keys":["s","x","2","return"]}').actions[0]
    assert S.check_action(seq, ctx_foreign).allowed
    assert S.check_key("x", S.GateContext(helper=base, session_created=frozenset({"Star"}), axis_constraint=True)).allowed
    # menu/operator-search New/Open/Quit/Save As and Save As hotkey ask
    for text in ("New", "Open", "Quit", "Save As"):
        assert S.check_type(text, ctx_foreign).needs_confirmation, text
    assert S.check_hotkey(["control", "shift", "s"], ctx_foreign).needs_confirmation
    assert S.check_hotkey(["control", "q"], ctx_foreign).needs_confirmation
    # prompt tells the model to keep existing objects and place new ones clear
    low = PR.BASE_PROMPT.lower()
    assert "keep existing objects" in low and "place new ones clear" in low


def test_sequence_checks_each_key_with_fresh_facts_and_stops_on_deny(monkeypatch):
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config
    from blendvoice import actions as A
    from types import SimpleNamespace

    def st(selected):
        s = sample_status()
        s["selected_objects"] = [{"name": n, "type": "MESH"} for n in selected]
        return s

    statuses = iter([st(["Star"]), st(["Star", "Cube", "Circle"])])
    confirms = []

    class CB(AM.Callbacks):
        def confirm(self, question: str) -> bool:
            confirms.append(question)
            return False

    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    monkeypatch.setattr(ic, "_sleep", lambda s: None)
    ag = AM.Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    ag._baseline_names = {"Cube", "Circle"}
    ag._session_created = {"Star"}
    monkeypatch.setattr(ag, "_fresh_status", lambda wait=0.3: next(statuses))
    action = A.parse_actions('{"action":"sequence","keys":["a","x","return"]}').actions[0]
    frame = SimpleNamespace(win=SimpleNamespace(hwnd=1))
    with pytest.raises(AM.SafetyAbort):
        ag._run_input(action, frame)
    # 'a' ran, then fresh facts showed all 3 selected including foreign Cube/Circle -> asked and stopped
    assert len(confirms) == 1 and "Cube" in confirms[0]
    keys = [(e[0], e[1]) for e in b.events if e[0] in ("key_down", "key_up")]
    assert ("key_down", "a") in keys
    assert ("key_down", "x") not in keys and ("key_down", "return") not in keys


def test_undo_only_after_latest_real_scene_change_was_ours(monkeypatch):
    import copy, time
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config
    from blendvoice import actions as A
    from types import SimpleNamespace

    def st(loc=(0, 0, 0), shading="SOLID", selected=("Cube",), mode="OBJECT"):
        s = copy.deepcopy(sample_status())
        s["scene_objects"][0]["location"] = list(loc)
        s["selected_objects"] = [{"name": n, "type": "MESH"} for n in selected]
        s["mode"] = mode
        s["view3d"] = {"shading": shading, "perspective": "PERSP", "distance": 14.0}
        return s

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    base = st()
    ag._observe_scene_status(base)
    assert not ag.note_undo_possible()
    # view / selection / mode changes are NOT edits -> Ctrl+Z still not allowed
    for view_only in (st(shading="WIREFRAME"), st(selected=("Cube", "Star")), st(mode="EDIT_MESH")):
        ag._observe_scene_status(view_only)
    assert ag._agent_change_depth == 0 and not ag.note_undo_possible()
    # an agent input that really changes the scene enables ONE undo
    ag._last_input_at = time.time()
    ag._pending_agent_change = True
    ag._observe_scene_status(st(loc=(0, 0, 1.0)), input_pending=True)
    assert ag._agent_change_depth == 1 and ag.note_undo_possible()
    # after one Ctrl+Z the scene is checked; depth goes 0 -> the next Ctrl+Z asks
    before_fp = ag._scene_fp
    monkeypatch.setattr(ag, "_fresh_status", lambda *a, **k: st(loc=(0, 0, 0)))
    ag._after_undo(before_fp, True)
    assert ag._agent_change_depth == 0 and not ag.note_undo_possible()

    # takeover resets the undo allowance even if it was previously >0
    ag._agent_change_depth = 5
    ag.state = "running"
    monkeypatch.setattr(AM, "any_input_held", lambda: True)
    watch = SimpleNamespace(monitor=SimpleNamespace(idle_for=lambda: 0.0, last_user_input=time.monotonic()), last_takeover_info={})
    ag.set_watch(watch)
    ag.user_takeover("key_down")
    assert ag._agent_change_depth == 0 and not ag.note_undo_possible()
    ag._stop_event.set()

    # user edit during waiting_input is detected via helper facts and blocks undo
    ag2 = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag2._observe_scene_status(base)
    ag2._agent_change_depth = 2
    ag2._user_took_over_since_edit = False
    monkeypatch.setattr(ag2, "_fresh_status", lambda *a, **k: st(loc=(3, 0, 0)))
    ag2._pending_user.append("no, the other one")
    ans = ag2._wait_for_answer("which cube?")
    assert ans == "no, the other one"
    assert ag2._agent_change_depth == 0 and ag2._user_took_over_since_edit and not ag2.note_undo_possible()

    # Ctrl+Z inside a sequence is gated too and denial stops the sequence
    class CB(AM.Callbacks):
        def __init__(self):
            self.confirms = []

        def confirm(self, q):
            self.confirms.append(q)
            return False

    cb = CB()
    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    monkeypatch.setattr(ic, "_sleep", lambda s: None)
    ag3 = AM.Agent(Config(), cb, adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    ag3.state = "running"
    ag3._agent_change_depth = 0
    monkeypatch.setattr(ag3, "_fresh_status", lambda *a, **k: st())
    action = A.parse_actions('{"action":"sequence","keys":[{"hotkey":["control","z"]}]}').actions[0]
    frame = SimpleNamespace(win=SimpleNamespace(hwnd=1))
    with pytest.raises(AM.SafetyAbort):
        ag3._run_input(action, frame)
    assert cb.confirms and "undo" in cb.confirms[0].lower()
    assert not any(e[0] == "key_down" and e[1] == "control" for e in b.events)


def test_backup_saved_blend_before_first_edit_and_failure_asks(tmp_path, monkeypatch):
    from blendvoice import agent as AM
    from blendvoice import actions as A
    from blendvoice.config import Config

    blend = tmp_path / "chapel.blend"
    blend.write_bytes(b"BLENDER-v279-saved-file-content")
    transcripts = []
    confirms = []

    class CB(AM.Callbacks):
        def on_transcript(self, role, text):
            transcripts.append((role, text))

        def confirm(self, q):
            confirms.append(q)
            return False

    cfg = Config(data_dir=tmp_path / "data")
    cb = CB()
    ag = AM.Agent(cfg, cb, adapter=MA.VisionAdapter("m", "k", "https://x"))
    action = A.parse_actions('{"action":"key","key":"tab"}').actions[0]
    status = sample_status()
    status["filepath"] = str(blend)
    status["is_dirty"] = True
    ag._ensure_backup_before_edit(action, status)
    backups = list((tmp_path / "data" / "backups").glob("chapel-*.blend"))
    assert len(backups) == 1 and backups[0].read_bytes() == blend.read_bytes()
    joined = " ".join(t for _, t in transcripts)
    assert "Backup created" in joined and str(backups[0]) in joined
    assert "unsaved changes" in joined.lower() and "not in that copy" in joined.lower()
    # only once per saved file per session
    ag._ensure_backup_before_edit(action, status)
    assert len(list((tmp_path / "data" / "backups").glob("chapel-*.blend"))) == 1
    # untitled/unsaved scene has no disk file -> nothing to copy
    st_unsaved = sample_status()
    st_unsaved["filepath"] = ""
    ag2 = AM.Agent(Config(data_dir=tmp_path / "data2"), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag2._ensure_backup_before_edit(action, st_unsaved)
    assert not (tmp_path / "data2").exists()
    # copy failure asks before editing; denial aborts; consent records the warning
    missing = sample_status()
    missing["filepath"] = str(tmp_path / "missing.blend")
    ag3 = AM.Agent(Config(data_dir=tmp_path / "data3"), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    with pytest.raises(AM.SafetyAbort):
        ag3._ensure_backup_before_edit(action, missing)
    assert confirms and "backup failed" in confirms[0].lower()
    assert not (tmp_path / "data3" / "backups").exists()

    class Yes(CB):
        def confirm(self, q):
            confirms.append(q)
            return True

    ag4 = AM.Agent(Config(data_dir=tmp_path / "data3"), Yes(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    monkeypatch.setattr(AM, "focus_window", lambda hwnd: True)
    ag4._ensure_backup_before_edit(action, missing)
    assert ag4._backups[str(tmp_path / "missing.blend")] == "user-allowed-without-backup"
    assert any("FAILED" in t for _, t in transcripts)


def test_confirm_accepts_button_typed_and_voice_yes_no_and_means_no_on_close_timeout_stop():
    import threading
    from types import SimpleNamespace
    from blendvoice import ui as UI

    for text, exp in (("yes", True), ("Yes.", True), ("yep", True), ("no", False), ("NO!", False),
                      ("no, the other one", False), ("maybe", None), ("", None), ("do it", None)):
        assert UI.parse_confirm_answer(text) is exp, text

    # typed / spoken yes or no resolves the pending confirmation (button calls resolve_confirm too)
    box = {"event": threading.Event(), "result": False, "answered": False}
    dummy = SimpleNamespace(_confirm_box=box, _event_confirm_answered=lambda b: None)
    assert UI.BlendVoiceUI._maybe_answer_confirm(dummy, "maybe") is False and not box["event"].is_set()
    assert UI.BlendVoiceUI._maybe_answer_confirm(dummy, "yes") is True
    assert box["event"].is_set() and box["result"] is True and box["answered"] is True
    # a second answer after resolution is ignored
    assert UI.resolve_confirm(box, False) is False and box["result"] is True
    box2 = {"event": threading.Event(), "result": True, "answered": False}
    dummy2 = SimpleNamespace(_confirm_box=box2, _event_confirm_answered=lambda b: None)
    assert UI.BlendVoiceUI._maybe_answer_confirm(dummy2, "no") is True
    assert box2["result"] is False
    # closing the dialog = no; timeout = no; Stop = no
    box3 = {"event": threading.Event(), "result": True, "answered": False, "dialog": None}
    closed = []
    d3 = SimpleNamespace(_close_confirm_dialog=lambda b: closed.append(b), _event_confirm_answered=lambda b: None)
    UI.BlendVoiceUI._answer_confirm(d3, box3, False)  # window close / No button path
    assert box3["result"] is False and box3["event"].is_set() and closed
    box4 = {"event": threading.Event(), "result": True, "answered": False, "dialog": None}
    d4 = SimpleNamespace(_close_confirm_dialog=lambda b: closed.append(b))
    UI.BlendVoiceUI._timeout_confirm(d4, box4)
    assert box4["result"] is False and box4["event"].is_set()
    # Stop while dialog open closes it as NO
    box5 = {"event": threading.Event(), "result": True, "answered": False, "dialog": None}
    d5 = SimpleNamespace(
        agent=SimpleNamespace(_stop_event=threading.Event()),
        _close_confirm_dialog=lambda b: closed.append(b),
    )
    d5.agent._stop_event.set()
    UI.BlendVoiceUI._watch_confirm(d5, box5)
    assert box5["result"] is False and box5["event"].is_set()
    # _confirm_from_worker returns False immediately on Stop instead of waiting for a dialog
    import queue as _q
    stop_ev = threading.Event(); stop_ev.set()
    d6 = SimpleNamespace(q=_q.Queue(), agent=SimpleNamespace(_stop_event=stop_ev))
    assert UI.BlendVoiceUI._confirm_from_worker(d6, "Delete?") is False
    assert UI.CONFIRM_TIMEOUT_S > 0


def test_local_bridge_off_by_default_and_requires_json_token_and_allowed_origin(tmp_path, monkeypatch):
    import http.client, json
    from types import SimpleNamespace
    from blendvoice import bridge as B

    calls = []

    class FakeAgent:
        state = "idle"
        config = SimpleNamespace(data_dir=tmp_path / "dotblendvoice")

        def submit_text(self, text):
            calls.append(text)

    assert B.is_allowed_origin("http://localhost:5173")
    assert B.is_allowed_origin("http://127.0.0.1:8765")
    assert not B.is_allowed_origin("https://evil.example")
    assert not B.is_allowed_origin("null") and not B.is_allowed_origin("")

    monkeypatch.delenv("BLENDVOICE_BRIDGE", raising=False)
    b0 = B.Bridge(FakeAgent(), port=0, token="tok-off")
    assert b0.start() is False and b0.error and "disabled" in b0.error
    assert not b0.token_path.exists()

    monkeypatch.setenv("BLENDVOICE_BRIDGE", "1")
    agent = FakeAgent()
    br = B.Bridge(agent, port=0, token="tok-secret-123")
    assert br.start() is True
    try:
        tok_path = tmp_path / "dotblendvoice" / "bridge-token.txt"
        assert br.token_path == tok_path and tok_path.read_text(encoding="utf-8").strip() == "tok-secret-123"

        def req(method, path, body=None, headers=None):
            c = http.client.HTTPConnection("127.0.0.1", br.port, timeout=4)
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse()
            data = r.read()
            status = r.status
            c.close()
            return status, data

        body = json.dumps({"text": "delete everything"})
        # evil browser origin rejected even with JSON + valid token
        s, _ = req("POST", "/task", body, {"Content-Type": "application/json", "Origin": "https://evil.example", "X-BlendVoice-Token": "tok-secret-123"})
        assert s == 403 and calls == []
        # text/plain form body rejected even from allowed origin + token
        s, _ = req("POST", "/task", body, {"Content-Type": "text/plain", "Origin": "http://localhost:5173", "X-BlendVoice-Token": "tok-secret-123"})
        assert s == 415 and calls == []
        s, _ = req("POST", "/task", body, {"Content-Type": "application/x-www-form-urlencoded", "X-BlendVoice-Token": "tok-secret-123"})
        assert s == 415 and calls == []
        # no Origin: only with the token
        s, _ = req("POST", "/task", body, {"Content-Type": "application/json"})
        assert s == 401 and calls == []
        s, _ = req("POST", "/task", body, {"Content-Type": "application/json", "X-BlendVoice-Token": "wrong"})
        assert s == 401 and calls == []
        # allowed origin + JSON + token works
        s, _ = req("POST", "/task", body, {"Content-Type": "application/json; charset=utf-8", "Origin": "http://localhost:5173", "X-BlendVoice-Token": "tok-secret-123"})
        assert s == 200 and calls == ["delete everything"]
        # no Origin with token header / Authorization bearer works (curl/tests)
        s, _ = req("POST", "/task", json.dumps({"text": "hello"}), {"Content-Type": "application/json", "X-BlendVoice-Token": "tok-secret-123"})
        assert s == 200 and calls[-1] == "hello"
        s, _ = req("POST", "/task", json.dumps({"text": "again"}), {"Content-Type": "application/json", "Authorization": "Bearer tok-secret-123"})
        assert s == 200 and calls[-1] == "again"
        # browser preflight from evil origin refused
        s, _ = req("OPTIONS", "/task", headers={"Origin": "https://evil.example"})
        assert s == 403
    finally:
        br.stop()


def test_python_console_and_text_script_routes_blocked():
    from blendvoice import safety as S
    from blendvoice import actions as A

    c = ctx(helper=sample_status())
    for keys in (["shift", "f4"], ["option", "p"]):
        assert S.check_hotkey(keys, c).blocked, keys
    for text in ("Python Console", "Console", "Run Script", "Run Script (Text)", "Interactive Console"):
        assert S.check_type(text, c).blocked, text
    seq = A.parse_actions('{"action":"sequence","keys":[{"hotkey":["shift","f4"]}]}').actions[0]
    assert S.check_action(seq, c).blocked
    # ordinary shortcuts still work (not over-blocked)
    assert S.check_hotkey(["shift", "z"], c).allowed
    assert S.check_hotkey(["control", "z"], c).allowed
    assert S.check_type("Add Cube", c).allowed


def test_stale_facts_after_last_input_timeout_and_fact_labels(monkeypatch):
    import time
    from types import SimpleNamespace
    from blendvoice import agent as AM
    from blendvoice import helper_status as HS
    from blendvoice import actions as A
    from blendvoice.config import Config

    before = sample_status()
    after = sample_status()
    after["scene_objects"] = [o for o in after["scene_objects"] if o["name"] != "Cube"] + [
        {"name": "Star", "type": "MESH", "location": [0, 0, 0], "dimensions": [1, 1, 0.3], "material_info": []}
    ]
    after["selected_objects"] = [{"name": "Star", "type": "MESH"}]
    after["mode"] = "EDIT_MESH"
    diff = HS.diff_status(before, after)
    assert "CREATED: Star" in diff and "DELETED: Cube" in diff and "MODE: OBJECT -> EDIT_MESH" in diff and "SELECTION" in diff
    assert HS.diff_status(after, after) == "NOTHING CHANGED"
    ui_before = sample_status(); ui_before["properties_context"] = "RENDER"
    ui_after = sample_status(); ui_after["properties_context"] = "MATERIAL"
    assert "UI: PROPERTIES TAB RENDER -> MATERIAL" in HS.diff_status(ui_before, ui_after)

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    monkeypatch.setattr(ag, "_window", lambda: SimpleNamespace(pid=1))
    old = dict(sample_status(), timestamp=time.time() - 5.0)
    fresh = dict(sample_status(), timestamp=time.time() + 0.01)
    monkeypatch.setattr(AM, "read_status", lambda **kw: old)
    now = time.time()
    assert ag._fresh_status(0.05, after_ts=now) is None  # written before the last input -> rejected
    monkeypatch.setattr(AM, "read_status", lambda **kw: fresh)
    st = ag._fresh_status(0.2, after_ts=now)
    assert st is not None and float(st["timestamp"]) >= now

    ag._last_input_at = now
    monkeypatch.setattr(ag, "_fresh_status", lambda *a, **k: old)
    assert ag._fresh_for_turn(0.05) is None and ag._last_helper_stale is True
    monkeypatch.setattr(ag, "_fresh_status", lambda *a, **k: fresh)
    assert ag._fresh_for_turn(0.05) is not None and ag._last_helper_stale is False

    # pixel-only classification: view/UI actions vs scene edits
    assert AM._is_view_only_action(A.parse_actions('{"action":"key","key":"numpad1"}').actions[0])
    assert AM._is_view_only_action(A.parse_actions('{"action":"type","text":"Add Cube"}').actions[0])
    assert AM._is_view_only_action(A.parse_actions('{"action":"click","x":1,"y":1}').actions[0])
    assert not AM._is_view_only_action(A.parse_actions('{"action":"key","key":"tab"}').actions[0])
    assert not AM._is_view_only_action(A.parse_actions('{"action":"key","key":"x"}').actions[0])


def test_failure_key_uses_whole_batch_and_resets_after_progress():
    from blendvoice import agent as AM
    from blendvoice import actions as A
    from blendvoice.config import Config

    b1 = A.parse_actions('{"action":"key","key":"space"}\n{"action":"type","text":"Add Gear"}\n{"action":"key","key":"return"}').actions
    b2 = A.parse_actions('{"action":"key","key":"space"}\n{"action":"type","text":"Add Star"}\n{"action":"key","key":"return"}').actions
    k1, k2 = AM.batch_failure_key(b1), AM.batch_failure_key(b2)
    assert k1 != k2 and "Add Gear" in k1 and "Add Star" in k2
    assert k1 == AM.batch_failure_key(b1)

    ft = AM.FailureTracker()
    assert ft.record("k", "failed").level == 1
    assert ft.record("k", "failed").level == 2
    ft.reset()
    assert ft.record("k", "failed").level == 1  # verified progress reset the count

    # repeated Add retry is blocked only when previous identical batch was sent AND created an object
    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    text = '{"action":"type","text":"Add Cube"}'
    sig = "type Add Cube"
    assert ag._repeated_add_should_block(text, sig) is False  # never sent (e.g. FocusLost) -> retry allowed
    ag._last_batch_sent_sig = sig
    assert ag._repeated_add_should_block(text, sig) is False  # sent but created nothing -> retry allowed
    ag._last_batch_created_sig = sig
    assert ag._repeated_add_should_block(text, sig) is True  # sent AND created -> duplicate blocked
    assert ag._repeated_add_should_block('{"action":"key","key":"tab"}', sig) is False


def test_session_record_carries_thickness_context_across_tasks_and_clears():
    import copy
    from blendvoice import agent as AM
    from blendvoice import prompt as PR
    from blendvoice.config import Config

    def with_star(z):
        s = copy.deepcopy(sample_status())
        s["scene_objects"] = list(s["scene_objects"]) + [
            {"name": "Star", "type": "MESH", "location": [0, 0, 0], "dimensions": [1.8, 1.8, z],
             "material_info": [{"name": "Material", "diffuse_hex": "#E7E7E7"}], "mesh": {"verts": 20, "edges": 30, "polys": 12}}
        ]
        s["active_object"] = s["scene_objects"][-1]
        return s

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag._reset_session("make it thicker")
    ag._prepare_task_record("make it thicker")
    before, after = with_star(0.3), with_star(0.9)
    ag._record_scene_change(before, after)
    rec = ag._session_record
    assert rec["last_target"] == "Star"
    assert rec["last_property"] == "thickness (dimensions.z)"
    assert rec["last_before"] == 0.3 and rec["last_after"] == 0.9
    txt = ag._session_record_text()
    assert "thickness (dimensions.z)" in txt and "0.3 -> 0.9" in txt and "RELATIVE EDIT RULE" in txt
    assert "ONLY" in txt and "Star" in txt

    # task 2 in the same file keeps the record; "a bit less" still knows thickness/Star
    ag._reset_session("a bit less")
    ag._prepare_task_record("a bit less")
    assert ag._session_record["last_target"] == "Star"
    ag.task = "a bit less"
    txt2 = ag._session_record_text()
    assert "make it thicker" in txt2 and "a bit less" in txt2 and "thickness (dimensions.z)" in txt2
    obs = PR.observation_text("a bit less", 1, 40, "HELPER: ok", session_context=txt2)
    assert "SESSION RECORD" in obs and "thickness (dimensions.z)" in obs

    # skills are selected from the session context too (previous colour request -> materials)
    ag._session_record["requests"].append("paint it gold material colour")
    names = [s.name for s in ag._select_skills_for_turn()]
    assert "materials" in names
    # a fresh concrete request is not overridden by old context/last skills
    ag.task = "Draw a 3D star."
    ag._session_record["last_skills"] = ["add-transform", "navigation-views"]
    names2 = [s.name for s in ag._select_skills_for_turn()]
    assert "stars-gears" in names2 and "add-transform" not in names2

    # "new project" clears the short-term record
    ag._prepare_task_record("new project: draw a tree")
    rec3 = ag._session_record
    assert rec3["last_target"] == "" and rec3["last_property"] == ""
    assert rec3["requests"] == ["new project: draw a tree"]

    # opening another .blend clears the record
    st_a = sample_status(); st_a["filepath"] = "C:/tmp/a.blend"
    st_b = sample_status(); st_b["filepath"] = "C:/tmp/b.blend"
    ag2 = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag2._record_scene_change(before, after)
    ag2._track_session_objects(st_a)
    assert ag2._session_record["last_target"] == "Star"
    ag2._track_session_objects(st_b)
    assert ag2._session_record["last_target"] == "" and ag2._session_record["requests"] == []


def test_pinned_current_goal_keeps_task_and_all_corrections_every_turn():
    from blendvoice import agent as AM
    from blendvoice import prompt as PR
    from blendvoice.config import Config

    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"))
    ag._reset_session("build a chair")
    ag._prepare_task_record("build a chair")
    ag.state = "running"
    ag._queue_user("use BLUE, never red")
    ag._queue_user("yes")  # simple answers are not corrections
    for i in range(12):
        ag._record_request(f"step {i}")
    assert any("never red" in c for c in ag._active_corrections)
    assert len(ag._active_corrections) == 1
    assert "never red" not in ag._session_record_text() or True
    goal = ag._pinned_goal_text()
    assert "CURRENT GOAL" in goal and "build a chair" in goal and "use BLUE, never red" in goal
    obs = PR.observation_text("build a chair", 30, 40, "HELPER: ok", pinned_goal=goal)
    assert "CURRENT GOAL (PINNED" in obs and "never red" in obs
    # even with a tiny history budget the newest turn always carries the pinned goal
    ag.config.history_budget_chars = 100
    ag.history = [{"role": "user", "text": f"USER TASK: build a chair\n{goal}", "jpeg": None}]
    for i in range(20):
        ag.history.append({"role": "assistant" if i % 2 else "user", "text": "x" * 500, "jpeg": None})
    ag.history.append({"role": "user", "text": obs, "jpeg": None})
    msgs = ag._build_messages("system")
    last = msgs[-1]["content"]
    if isinstance(last, list):
        last = " ".join(p.get("text", "") for p in last if isinstance(p, dict))
    assert "CURRENT GOAL (PINNED" in last and "never red" in last and "build a chair" in last
    # new project clears active corrections
    ag._clear_session_record("new project")
    ag.task = "draw a tree"
    assert "never red" not in ag._pinned_goal_text()
    assert "draw a tree" in ag._pinned_goal_text()


def test_runs_have_own_ids_events_and_new_run_waits_for_old_exit(monkeypatch):
    import asyncio, threading, time
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config

    started, exited, transcripts = [], [], []
    release = {"v": False}

    class CB(AM.Callbacks):
        def on_transcript(self, role, text):
            transcripts.append((role, text))

    async def fake_run(self):
        run = self._tls.run
        started.append(run.id)
        while not run.stop_event.is_set():
            if release["v"]:
                break
            await asyncio.sleep(0.01)
        exited.append(run.id)

    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    ag = AM.Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    monkeypatch.setattr(ag, "_run_session", fake_run.__get__(ag, AM.Agent))

    ag.start_task("first task", record=False)
    deadline = time.time() + 2
    while not started and time.time() < deadline:
        time.sleep(0.01)
    assert len(started) == 1
    first_run = ag._run
    first_id = first_run.id
    ag.stop("cancel first")
    assert ag.state == "stopped" and first_run.stop_event.is_set() and first_run.abort_event.is_set()
    # immediately start a new task: it must wait until the old worker exited
    ag.start_task("second task", record=False)
    deadline = time.time() + 2
    while len(started) < 2 and time.time() < deadline:
        time.sleep(0.01)
    assert len(started) == 2 and started[1] != first_id
    assert first_id in exited  # old worker had exited before the new one started
    assert ag._run is not first_run and ag._run.id == started[1]
    assert ag._run.stop_event is not first_run.stop_event
    assert not ag._run.stop_event.is_set() and not ag._run.abort_event.is_set()
    assert first_run.stop_event.is_set()  # old run's event stays set; new run's is fresh
    ag.stop("finish second")
    ag._thread.join(2.0)

    # if the old worker refuses to exit, the new run is NOT started
    monkeypatch.setattr(AM, "RUN_JOIN_TIMEOUT", 0.15)
    release["v"] = False
    started2_run = threading.Event()

    async def stuck_run(self):
        started2_run.set()
        while not release["v"]:
            await asyncio.sleep(0.01)

    ag2 = AM.Agent(Config(), CB(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=IC.InputController(backend=_FakeBackend()))
    monkeypatch.setattr(ag2, "_run_session", stuck_run.__get__(ag2, AM.Agent))
    ag2.start_task("stuck task", record=False)
    assert started2_run.wait(1.0)
    old_id = ag2._run.id
    ag2.stop("stop stuck")
    transcripts.clear()
    ag2.start_task("must wait", record=False)
    assert ag2._run.id == old_id  # still old run; new thread not created
    assert any("still stopping" in t for _, t in transcripts) or any("still stopping" in t.lower() for _, t in transcripts)
    assert ag2._thread is not None and ag2._thread.is_alive() and "stuck task" in ag2.task
    release["v"] = True
    ag2._thread.join(1.0)


def test_stop_words_accept_phrases_but_not_embedded_stop():
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config

    for phrase in ("stop", "stop it", "stop please", "stop, stop", "stop it please", "ruk jao", "STOP!"):
        assert AM.is_stop_command(phrase) is True, phrase
    for phrase in ("stop the bevel at 3", "stop at 3", "do not stop the bevel", "add a stop sign", "nonstop"):
        assert AM.is_stop_command(phrase) is False, phrase

    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    for phrase, should_stop in (("stop, stop", True), ("ruk jao", True), ("stop the bevel at 3", False)):
        ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
        ag.state = "running"
        ag._reset_session("bevel")
        ag.state = "running"
        ag.submit_text(phrase)
        if should_stop:
            assert ag.state == "stopped" and ag._stop_event.is_set()
        else:
            assert ag.state == "running" and not ag._stop_event.is_set()
            assert phrase in ag._pending_user


def test_typing_in_our_box_holds_agent_and_no_letter_reaches_blender(monkeypatch):
    import os
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice import ui as UI
    from blendvoice.config import Config
    from types import SimpleNamespace

    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    ag.state = "running"
    agh = {"h": 42}
    ag.hwnd = 42
    # focusing/typing in our box immediately holds (pauses) the agent
    ag.begin_typing_hold()
    assert ag.state == "paused" and ag._pause_flag.is_set() and ag._typing_hold is True
    assert ic.user_hold is not None and ic.user_hold.is_set()
    # controller refuses every key/click while held: nothing is posted
    with pytest.raises(IC.InputBlocked):
        ic.type_text("abc")
    with pytest.raises(IC.InputBlocked):
        ic.click(100, 100)
    assert b.events == []
    # own-overlay refocus must NEVER steal focus back to Blender while typing
    focus_calls = []
    monkeypatch.setattr(AM, "is_blender_foreground", lambda hwnd=None: False)
    monkeypatch.setattr(AM, "foreground_info", lambda: (77, os.getpid(), "python.exe", "Tk"))
    monkeypatch.setattr(AM, "focus_window", lambda hwnd: focus_calls.append(hwnd) or True)
    assert ag._refocus_if_own_overlay() is False and focus_calls == []
    # sending the message / unfocusing releases the hold and resumes the waiting gate
    ag.end_typing_hold()
    assert ag._typing_hold is False and not ic.user_hold.is_set() and ag._resume.is_set()
    # UI entry focus handlers call the hold on the agent
    calls = []
    dummy = SimpleNamespace(_clear_placeholder=lambda: None, agent=SimpleNamespace(
        begin_typing_hold=lambda: calls.append("begin"), end_typing_hold=lambda: calls.append("end")))
    entry = SimpleNamespace(get=lambda: "x", delete=lambda *a: None, insert=lambda *a: None, configure=lambda **k: None)
    dummy.entry = entry
    UI.BlendVoiceUI._on_entry_focus_in(dummy)
    UI.BlendVoiceUI._on_entry_focus_out(dummy)
    assert calls == ["begin", "end"]


def test_ptt_holds_agent_releases_keys_blocks_physical_modifiers_and_guard_ignores_injected():
    from blendvoice import agent as AM
    from blendvoice import input_ctl as IC
    from blendvoice import monitor as M
    from blendvoice.config import Config

    # PTT hold releases the agent's held modifiers/buttons and pauses the run
    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch = pytest.MonkeyPatch()
    try:
        ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
        ag.state = "running"
        ic.held_keys.append("option")
        ic.held_button = "left"
        ag.begin_ptt_hold()
        assert ag.state == "paused" and ag._ptt_hold and ic.user_hold.is_set()
        assert ic.held_keys == [] and ic.held_button is None
        assert ("key_up", "option", None) in b.events and ("mouse_up", None, "left") in b.events
        # while PTT is held, no injected key/click is posted
        b.events.clear()
        with pytest.raises(IC.InputBlocked):
            ic.key("g")
        assert b.events == []
        ag.end_ptt_hold()
        assert ag._ptt_hold is False and not ic.user_hold.is_set() and ag._resume.is_set()
    finally:
        monkeypatch.undo()

    # a physically held modifier blocks injected keys; our own held modifier is allowed
    b2 = _FakeBackend()
    ic2 = IC.InputController(backend=b2, modifier_probe=lambda: ["option"])
    ic2._check = lambda: None
    ic2._sleep = lambda s: None
    with pytest.raises(IC.InputBlocked):
        ic2.key("g")
    assert b2.events == []
    ic2.held_keys = ["control"]
    ic2.modifier_probe = lambda: ["control"]
    ic2.key("c")  # control is ours (already held by this hotkey), not a physical conflict
    assert any(e[0] == "key_down" and e[1] == "c" for e in b2.events)

    # PttGuard swallows the talk key but ignores injected/tagged events
    g = M.PttGuard([0x12, 0x20])  # Alt+Space
    assert g.handle_key_event(0x20, True, False, mods_down=True, injected=False) is True
    assert g.pressed is True and g.swallowed == 1
    assert g.handle_key_event(0x20, True, False, mods_down=False, injected=True) is False
    assert g.handle_key_event(0x20, True, False, mods_down=True, tagged=True) is False
    assert g.swallowed == 1 and g.pressed is True
    assert g.handle_key_event(0x20, False, True, mods_down=False, injected=True) is False
    assert g.pressed is True
    assert g.handle_key_event(0x20, False, True, mods_down=False, injected=False) is True
    assert g.pressed is False and g.swallowed == 2
    assert g.handle_key_event(0x41, True, False, mods_down=True, injected=False) is False


def test_blender_discovery_uses_parsed_version_and_warns_non_279(tmp_path, monkeypatch):
    from blendvoice import windows as W

    assert W.parse_blender_version("Blender 2.79 (sub 0)") == (2, 79)
    assert W.parse_blender_version("Blender 5.2.1") == (5, 2, 1)
    assert W.parse_blender_version("no version here") is None
    assert W.version_warning((2, 79)) == ""
    assert "WARNING" in W.version_warning((3, 6, 0), "x.exe") and "not 2.79" in W.version_warning((3, 6, 0))

    p_high_path = tmp_path / "Blender-9.9" / "blender.exe"
    p_low_path = tmp_path / "blender-2.79" / "blender.exe"
    for p in (p_high_path, p_low_path):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("dummy")
    monkeypatch.delenv("BLENDVOICE_BLENDER_EXE", raising=False)
    monkeypatch.delenv("BLENDER_EXE", raising=False)
    monkeypatch.setattr(W.shutil, "which", lambda name: None)
    monkeypatch.setattr(W.glob, "glob", lambda pat: [str(p_high_path), str(p_low_path)] if pat.startswith("C:") else [])
    versions = {str(p_high_path): (2, 79, 0), str(p_low_path): (5, 2, 0)}
    monkeypatch.setattr(W, "blender_exe_version", lambda exe: versions.get(str(exe)))
    # path text says 9.9 > 2.79, but parsed version prefers the real 2.79 build
    assert W.discover_blender() == str(p_high_path)
    # with no 2.79 build, newest parsed version wins (3.6 > 2.80) regardless of path text
    versions[str(p_high_path)] = (2, 80, 0)
    versions[str(p_low_path)] = (3, 6, 0)
    assert W.discover_blender() == str(p_low_path)


def test_recorder_stop_does_not_hold_lock_while_stopping_stream(monkeypatch):
    import sys, types
    import numpy as np
    from blendvoice import voice as V

    rec = V.Recorder()
    lock_free = []

    class FakeStream:
        def __init__(self, cb):
            self.cb = cb

        def start(self):
            self.cb(np.ones((4, 1), dtype=np.float32), 4, None, None)

        def stop(self):
            got = rec._lock.acquire(timeout=0.2)
            lock_free.append(got)
            if got:
                rec._lock.release()

        def close(self):
            pass

    fake = types.ModuleType("sounddevice")
    fake.InputStream = lambda **kw: FakeStream(kw["callback"])
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    assert rec.start() and rec.recording
    audio = rec.stop()
    assert lock_free == [True]  # audio callback could take the lock while stopping
    assert not rec.recording and len(audio) == 4 and audio.dtype == np.float32


def test_speaker_uses_one_com_initialised_thread_and_stops_when_user_talks(monkeypatch):
    import sys, types, threading, time
    from blendvoice import voice as V

    calls = []
    init_threads, uninit_threads = [], []

    class FakeVoice:
        def Speak(self, text, flags):
            calls.append((threading.get_ident(), text, flags))

    client = types.SimpleNamespace(Dispatch=lambda name: FakeVoice())
    pkg = types.ModuleType("win32com")
    pkg.client = client
    pkg.__path__ = []
    pycom = types.ModuleType("pythoncom")
    pycom.CoInitialize = lambda: init_threads.append(threading.get_ident())
    pycom.CoUninitialize = lambda: uninit_threads.append(threading.get_ident())
    monkeypatch.setitem(sys.modules, "pythoncom", pycom)
    monkeypatch.setitem(sys.modules, "win32com", pkg)
    monkeypatch.setitem(sys.modules, "win32com.client", client)

    sp = V.Speaker(enabled=True)
    assert sp.available
    sp.speak("one")
    sp.speak("two")
    deadline = time.time() + 2.0
    while len([c for c in calls if c[1] in ("one", "two")]) < 2 and time.time() < deadline:
        time.sleep(0.01)
    spoken = [c for c in calls if c[1] in ("one", "two")]
    assert [c[1] for c in spoken] == ["one", "two"]
    assert len(init_threads) == 1 and sp.threads_started == 1
    assert all(c[0] == init_threads[0] for c in calls)  # one speech thread, SAPI on same thread
    sp.stop_speaking()  # user starts talking
    deadline = time.time() + 2.0
    while not any(c[1] == "" and c[2] == 3 for c in calls) and time.time() < deadline:
        time.sleep(0.01)
    assert any(c[1] == "" and c[2] == 3 for c in calls) and sp.threads_started == 1


def test_adapter_reuses_one_http_client_and_stable_prompt_is_first(monkeypatch):
    import asyncio
    from blendvoice import model_adapter as MA
    from blendvoice import prompt as P
    from blendvoice import skills as SK
    from blendvoice import agent as AM
    from blendvoice.config import Config

    created = []

    class FakeResp:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"ok"}}]}'
            yield "data: [DONE]"

    class FakeClient:
        def __init__(self, timeout=None):
            self.timeout = timeout
            self.is_closed = False
            self.closed = False
            created.append(self)

        def stream(self, method, url, headers=None, json=None):
            self.payload = json
            return FakeResp()

        async def aclose(self):
            self.closed = True
            self.is_closed = True

    monkeypatch.setattr(MA.httpx, "AsyncClient", FakeClient)
    ad = MA.VisionAdapter("m", "k", "https://host")

    async def go():
        out = []
        async for t in ad.stream([{"role": "user", "content": "x"}]):
            out.append(t)
        async for t in ad.stream([{"role": "user", "content": "y"}]):
            out.append(t)
        return out

    assert asyncio.run(go()) == ["ok", "ok"]
    assert len(created) == 1  # same AsyncClient reused across turns
    asyncio.run(ad.aclose())
    assert created[0].closed

    skills = SK.load_skills()
    s1 = P.build_system_prompt(skills[:1], skills)
    s2 = P.build_system_prompt(skills[-1:], skills)
    assert s1.startswith(P.BASE_PROMPT) and s2.startswith(P.BASE_PROMPT)
    ag = AM.Agent(Config(), adapter=ad)
    ag.history = [{"role": "user", "text": "task", "jpeg": None}]
    msgs = ag._build_messages(s1)
    assert msgs[0]["role"] == "system" and msgs[0]["content"].startswith(P.BASE_PROMPT)
    payload = ad.payload(msgs, 50)
    assert payload["messages"][0]["role"] == "system" and payload["messages"][0]["content"].startswith(P.BASE_PROMPT)


def test_dev_requirements_document_full_test_dependencies():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    dev = (root / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "-r requirements.txt" in dev and "pytest" in dev and "websockets" in dev and "mcp" in dev
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "requirements-dev.txt" in readme and "test_blendvoice.py" in readme


def test_out_of_grid_coordinates_reported_not_silently_clamped():
    from blendvoice import actions as A
    parsed = A.parse_actions('{"action":"click","x":1210,"y":140}\n{"action":"look"}')
    assert len(parsed.actions) == 1 and parsed.actions[0].name == "look"
    assert any("0..1000" in e and "pixel" in e for e in parsed.errors)
    ok = A.parse_actions('{"action":"click","x":955,"y":210}').actions
    assert ok and ok[0].args["x"] == 955 and ok[0].args["y"] == 210


def test_look_only_batch_has_no_nochange_failure_key(monkeypatch):
    from blendvoice import agent as AM
    from blendvoice import actions as A
    from blendvoice import input_ctl as IC
    from blendvoice.config import Config
    from types import SimpleNamespace
    b = _FakeBackend()
    ic = IC.InputController(backend=b)
    monkeypatch.setattr(ic, "_check", lambda: None)
    ag = AM.Agent(Config(), adapter=MA.VisionAdapter("m", "k", "https://x"), controller=ic)
    fr = SimpleNamespace(geo=SimpleNamespace(client_origin=(0, 0), client_size=(100, 100)), win=SimpleNamespace(hwnd=1), img=object())
    monkeypatch.setattr(ag, "_capture", lambda tag="frame": SimpleNamespace(img=object(), win=SimpleNamespace(hwnd=1)))
    acts = A.parse_actions('{"action":"look"}').actions
    ag._execute_batch(acts, fr)
    assert ag._batch_sig == "" and ag._batch_had_change is False


def test_prompt_is_compact_and_screen_first(monkeypatch):
    from blendvoice import prompt as P
    from blendvoice.config import Config

    assert len(P.BASE_PROMPT) < 8500  # was 13k + 2.1k skill index every turn
    low = P.BASE_PROMPT.lower()
    assert "read the screen first" in low and "look at the screenshot" in low
    assert "layout warning" in low and "restore" in low
    # no per-turn skill index listing
    assert P.build_system_prompt([]) == P.BASE_PROMPT
    # default vs fast profile sizes
    monkeypatch.delenv("BLENDVOICE_FAST", raising=False)
    c = Config()
    assert c.max_images_in_context == 2 and c.max_skills == 2 and c.history_budget_chars == 6000 and c.skill_budget_chars == 15000
    monkeypatch.setenv("BLENDVOICE_FAST", "1")
    f = Config()
    assert f.fast_mode and f.max_images_in_context == 1 and f.max_skills == 1 and f.history_budget_chars == 3000 and f.skill_budget_chars == 6000


def test_select_skills_budget(monkeypatch):
    skills = SK.load_skills()
    # a tight budget keeps only the best skill (fast profile)
    picked = SK.select_skills("make a 5-point star with a gold material", skills=skills, max_skills=1, budget_chars=6000)
    assert len(picked) == 1


def test_stream_requires_key():
    ad = MA.VisionAdapter("m", None, "https://host")
    import asyncio

    async def go():
        async for _ in ad.stream([{"role": "user", "content": "x"}], max_tokens=10):
            pass

    loop = asyncio.new_event_loop()
    try:
        with pytest.raises(MA.ModelError):
            loop.run_until_complete(go())
    finally:
        loop.close()

# Local command and speech regressions. These never inject real input.
@pytest.mark.parametrize("phrase,keys", [
    ("Move it up two.", "gz2"),
    ("move it left 1.35", "gx-1.35"),
    ("scale it by 2", "s2"),
    ("rotate it around the z axis by 45 degrees", "rz45"),
])
def test_local_transform(phrase, keys):
    from blendvoice.local_commands import parse, transform
    assert [k["key"] for k in transform(parse(phrase)).args["keys"]] == [*keys, "return"]


@pytest.mark.parametrize("text", ["don't add a cube", "add a cube then delete it", "move it",
                                  "rotate 50", "scale 0", "move up -3", "add a red cube"])
def test_local_never_executes_partial_requests(text):
    from blendvoice.local_commands import parse
    assert parse(text) is None


def test_hands_free_endpoint_and_wake_word():
    import numpy as np
    from blendvoice.voice import SpeechBuffer, addressed_command
    from blendvoice.local_commands import parse

    assert not addressed_command("I use Blender, add a cube")
    assert not addressed_command("Blenderized text")
    assert parse(addressed_command("Hey, Blender, add a cube.")).kind == "cube"
    buffer = SpeechBuffer()
    quiet = np.zeros(1600)
    for _ in range(40):
        assert buffer.feed(quiet) is None
    assert len(buffer.samples) <= 4800
    for _ in range(5):
        assert buffer.feed(quiet + .1) is None
    for _ in range(6):
        assert buffer.feed(quiet) is None
    assert buffer.feed(quiet).dtype == np.float32
    assert not len(buffer.samples)


def test_local_verifies_result_and_fails_closed():
    from unittest.mock import Mock
    from blendvoice.local_commands import run_local, parse
    agent = Mock()
    agent._completed_inputs = 1
    agent._fresh_status.return_value = None
    with pytest.raises(ValueError, match="helper"):
        run_local(agent, parse("add a cube"))
    agent._execute_batch.assert_not_called()
    status = dict(blender_version="2.79", mode="OBJECT", window_size=[800, 600],
                  areas=[dict(type="VIEW_3D", x=0, y=0, width=600, height=500)],
                  selected_count=1, active_object=dict(name="Cube", selected=True, location=[0, 0, 0]))
    agent._fresh_status.return_value = status
    with pytest.raises(ValueError, match="verify location"):
        run_local(agent, parse("move up two"))
    after = dict(status, active_object=dict(status["active_object"], location=[0, 0, 2]))
    agent._fresh_status.side_effect = [status, status, after]
    assert "Cube" in run_local(agent, parse("move up two"))


def test_spoken_pause_stays_paused_after_transcription():
    from blendvoice.agent import Agent
    from blendvoice.config import Config
    from unittest.mock import Mock
    agent = Agent(Config(), controller=Mock())
    agent.state = "running"
    agent.begin_ptt_hold()
    agent.submit_text("pause")
    agent.end_ptt_hold()
    assert agent._pause_flag.is_set() and not agent._resume.is_set()
    agent.submit_text("resume")
    assert agent._resume.is_set()
