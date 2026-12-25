"""Planner tests use an in-memory provider and never send input to the desktop."""
import asyncio
import json
from unittest.mock import AsyncMock, Mock

import pytest

from blendvoice import scenes
from blendvoice.agent import Agent, CorrectionRequested
from blendvoice.config import Config
from blendvoice.model_adapter import ModelError, create_adapter
from blendvoice.scene_brain import voice_request


def test_family():
    plan = scenes.local_plan("A mother and boy with trees and a cottage","family")
    assert {"tree","house","boy","mother"} <= {o[0] for o in plan["items"]}
    assert plan["light"] == "sunset"
    assert scenes.local_plan("island map","island")["terrain"] == "island"
    assert not scenes.wanted("don't create a map")
    assert scenes.wanted("Okay, make a forest scene")


@pytest.mark.parametrize("index,bad", [(0,"script"),(1,float("nan")),(2,"1"),(5,-2),(8,"red")])
def test_reject_arbitrary_model_output(index,bad):
    plan = scenes.local_plan("make a house","village")
    plan["items"][0][index] = bad
    with pytest.raises(ValueError):
        scenes.validate(plan)


def test_voice_filter():
    assert not voice_request("I was just talking to my brother")
    assert not voice_request("don't build anything")
    assert not voice_request("I said add a house")
    assert voice_request("Okay, make me a new scene.") == "make me a new scene"
    assert voice_request("actually make it night",True)
    assert voice_request("Stop.") == "Stop"


def agent_for_test(tmp_path):
    config = Config(data_dir=tmp_path, scene_dir=tmp_path, no_open=True,
                    session_key="unit-test-only", base_url="https://tokenharbor.ai")
    agent = Agent(config,controller=Mock())
    agent.adapter = create_adapter(config)
    agent.task = "Build an island map"
    return agent


def test_validation_retry_and_cost(tmp_path):
    ag = agent_for_test(tmp_path)
    plan = scenes.local_plan(ag.task,"island")
    ag._call_model = AsyncMock(side_effect=["invalid",json.dumps(plan)])
    output = asyncio.run(scenes.cloud_plan(ag,ag.task,"island",None))
    assert output == plan and ag.turn == 2
    assert ag._call_model.await_count == 2
    assert "unit-test-only" not in repr(ag.config)


def test_cloud_key_limited_to_expected_host():
    with pytest.raises(ValueError):
        create_adapter(Config(session_key="test",base_url="https://example.org"))


def test_cloud_plan_in_one_turn(tmp_path, monkeypatch):
    ag = agent_for_test(tmp_path)
    plan = scenes.local_plan(ag.task,"island")
    ag._call_model = AsyncMock(return_value=json.dumps(plan))
    compile_mock = AsyncMock(return_value={"meshes":123})
    monkeypatch.setattr(scenes,"compile_scene",compile_mock)
    monkeypatch.setattr(scenes.scene_brain,"classify",lambda *args:"island")
    asyncio.run(ag._run_session())
    assert ag.turn == 1 and ag.state == "done"
    assert compile_mock.await_args.args[-1] == plan


def test_rate_limit_falls_back_locally(tmp_path,monkeypatch):
    ag = agent_for_test(tmp_path)
    ag._call_model = AsyncMock(side_effect=ModelError("Limit",status=429))
    monkeypatch.setattr(scenes,"compile_scene",AsyncMock(return_value={"meshes":12}))
    monkeypatch.setattr(scenes.scene_brain,"classify",lambda *args:"island")
    asyncio.run(ag._run_session())
    assert ag.turn == 1 and ag.state == "done"


def test_correction_replaces_inflight_plan(tmp_path,monkeypatch):
    ag = agent_for_test(tmp_path)
    ag.state = "running"
    calls = []
    async def build(agent,brief,offline):
        calls.append(brief)
        if len(calls)==1:
            agent.submit_text("add trees")
            raise CorrectionRequested()
        return "verified"
    monkeypatch.setattr(scenes,"build",build)
    asyncio.run(ag._run_session())
    assert len(calls)==2 and "add trees" in calls[1]
    assert ag.state=="done" and not ag.building_scene

from blendvoice import scene_memory as memory
from blendvoice import scene_brain, mini


def test_saved_edit_scope(tmp_path):
    plan = scenes.local_plan("cottage with pine trees","village")
    folder = tmp_path/"demo"
    folder.mkdir()
    for name in ("scene.blend","verified.json"):
        (folder/name).touch()
    (folder/"plan.json").write_text(json.dumps(plan))
    memory.remember(tmp_path,folder,"modern",None,"cottage")
    saved,engine,items = memory.latest(tmp_path)
    assert saved==folder and engine=="modern"
    cmd=memory.edit_for("Please make the roof blue")
    assert cmd==dict(target="roof",op="color",value="#275eac")
    moved=memory.revise(items,memory.edit_for("move the house left 2"),scenes.validate)
    assert moved["items"][0][1]==-2
    assert memory.latest(tmp_path)[2]["items"][0][1]==0
    with pytest.raises(ValueError):
        memory.revise(plan,memory.edit_for("move the pine right 1"),scenes.validate)
    assert not memory.edit_for("delete everything")
    assert not memory.edit_for("make the house green and remove it")


def test_new_group_and_targeting():
    plan=scenes.local_plan("a castle with a windmill and bridge","custom")
    assert {"castle","windmill","bridge"}=={o[0] for o in plan["items"]}
    changed=memory.revise(plan,memory.edit_for("add a lamp on the left"),scenes.validate)
    assert changed["items"][-1][0]=="lamp" and changed["items"][-1][1]<0


def test_layout_respects_position():
    regions=[dict(kind="house",rect=[.1,.1,.45,.9],area=.25),
             dict(kind="tree",rect=[.6,.12,.83,.8],area=.13)]
    plan=scenes.validate(scene_brain.reference_layout(regions))
    assert plan["items"][0][1]<0<plan["items"][1][1]
    with pytest.raises(ValueError):
        scene_brain.reference_layout([])


def test_local_classifier_output_limited(monkeypatch):
    monkeypatch.setattr(mini,"available",lambda:True)
    proc=Mock(returncode=0,stdout=b"command [end of text]\n")
    monkeypatch.setattr(mini.subprocess,"run",Mock(return_value=proc))
    assert mini.intentional("make a fortress with flags")
    proc.stdout=b"invalid\n"
    assert not mini.intentional("another phrase")
    mini.infer.cache_clear()


def test_legacy_fallback(tmp_path,monkeypatch):
    ag=agent_for_test(tmp_path)
    monkeypatch.setattr(scenes,"MODERN_EXE",tmp_path/"missing")
    assert scenes.engine_for(ag,tmp_path,{"terrain":"garden"})=="legacy"
    ag.config.engine="modern"
    assert scenes.engine_for(ag,tmp_path,{"terrain":"garden"})=="modern"
    assert scenes.engine_for(ag,tmp_path,{"terrain":"reference"})=="modern"


@pytest.mark.parametrize("spoken", [
    "Okay, hi, make me pirate ship.",
    "Hello. Can you make me a pirate ship?",
    "Hey Blender, please create a galleon!",
])
def test_spoken_build_with_intro_never_uses_manual_input(spoken, tmp_path, monkeypatch):
    ag = agent_for_test(tmp_path)
    ag.task = spoken
    ag._call_model = AsyncMock(side_effect=AssertionError("Unexpected model call"))
    ag._launch_or_focus = Mock(side_effect=AssertionError("Unexpected desktop input"))
    assert scenes.wanted(spoken) and scenes.wanted(voice_request(spoken))
    monkeypatch.setattr(scene_brain,"classify",lambda *args:"custom")
    compile_mock=AsyncMock(return_value={"meshes":611})
    monkeypatch.setattr(scenes,"compile_scene",compile_mock)
    asyncio.run(ag._run_session())
    assert ag.state=="done" and ag.turn==0
    plan=compile_mock.await_args.args[-1]
    assert plan["terrain"]=="ocean" and plan["items"][0][0]=="ship"
    ag._call_model.assert_not_called()
    ag._launch_or_focus.assert_not_called()


def test_default_has_no_turn_ceiling(monkeypatch):
    monkeypatch.delenv("BLENDVOICE_MAX_TURNS",raising=False)
    assert Config().max_turns==0
    monkeypatch.setenv("BLENDVOICE_MAX_TURNS","7")
    assert Config().max_turns==7
    assert not scenes.wanted("Okay, hi, don't make a pirate ship.")


def test_duplicate_protected_action_stops_before_second_prompt(tmp_path):
    from blendvoice.agent import RunStopped
    ag = agent_for_test(tmp_path)
    decision=Mock(question="Delete Cube, Lamp, Camera?")
    ag._guard_repeat_confirmation(decision)
    with pytest.raises(RunStopped):
        ag._guard_repeat_confirmation(decision)


def test_live_pacing_does_not_replan(tmp_path):
    agent = agent_for_test(tmp_path)
    agent.state = "running"
    agent.building_scene = True
    for words, expected in [("Blender, slow down.", True), ("Speed up", False)]:
        agent.submit_text(voice_request(words, active=True))
        assert agent.slow_build is expected
        assert not agent._drain_user()


def test_only_explicit_relief_uses_depth(tmp_path, monkeypatch):
    agent = agent_for_test(tmp_path)
    agent.config.reference = tmp_path/"photo.png"
    monkeypatch.setattr(scenes.scene_brain,"reference",lambda *args: "photo")
    monkeypatch.setattr(scenes.scene_brain,"classify",lambda *args: "village")
    monkeypatch.setattr(scenes.scene_brain,"regions",lambda *args: [{"kind":"house","rect":[.1,.2,.5,.8]}])
    run = AsyncMock(return_value={"meshes":1})
    monkeypatch.setattr(scenes,"compile_scene",run)
    monkeypatch.setattr(scenes.scene_memory,"remember",Mock())
    asyncio.run(scenes.build(agent,"recreate this",True))
    assert run.await_args.args[2]["items"][0][0]=="house"
    asyncio.run(scenes.build(agent,"make a relief",True))
    assert run.await_args.args[2]["terrain"]=="reference"


@pytest.mark.parametrize("phrase,num", [
    ("Okay, open the fourth image.",4), ("Select image number two",2),
    ("Use the 1st photo and model it in Blender",1),("Open the first image",1),
    ("Pick picture 5",5), ("open the third one",3)])
def test_reference_selection(phrase,num):
    from blendvoice import references
    spoken=voice_request(phrase)
    assert scene_brain.command_likely(spoken)
    assert references.selection(spoken)==num
    assert references.query(spoken) is None


def test_browser_reference_route(tmp_path,monkeypatch):
    from blendvoice import references
    from PIL import Image
    agent=agent_for_test(tmp_path)
    agent._call_model=AsyncMock(side_effect=AssertionError("Unexpected model call"))
    agent.task=("Okay, I want you to open the Chrome and when you open the Chrome search pirates "
                "of Caribbean ship model and in the image tab, I will let you know which model to select.")
    assert voice_request(agent.task)
    launch=Mock()
    monkeypatch.setattr(references,"search",launch)
    asyncio.run(agent._run_session())
    topic="pirates of caribbean ship model"
    launch.assert_called_once_with(topic)
    assert agent.state=="done"
    agent.task="open the fourth image"
    agent.config.share_reference=True
    pick=Mock(return_value=(Image.new("RGB",(130,100),"#493521"),topic))
    monkeypatch.setattr(references,"pick",pick)
    run=AsyncMock(return_value={"meshes":595})
    monkeypatch.setattr(scenes,"compile_scene",run)
    asyncio.run(agent._run_session())
    pick.assert_called_once_with(4,topic)
    assert agent.state=="done"
    assert (agent.last_scene_path/"reference.png").exists()
    assert run.await_args.args[-1]["ship_style"]["sail"]=="#493521"
    agent._call_model.assert_not_called()


def test_reference_order_and_ignored_speech():
    from blendvoice import references
    rects=[(302,215,135,100),(7,218,160,120),(20,20,130,41),
           (8,220,159,119),(2,440,100,95),(100,590,130,100)]
    assert references.ordered(rects,700,600)==[rects[1],rects[0],rects[4]]
    for phrase in ("don't open the fourth image","I saw the first image","open a cube",
                   "show me the reference","search for a secret token image"):
        assert references.selection(phrase) is None
        assert references.query(phrase) is None
