"""Run inside the Unreal editor (BirdLoop map open):

    py "Tools/spatial_audio/ue_render_mics.py"

1. Reads the bird path, timing and the 8 microphone pawns from the open level.
2. Writes Saved/SpatialAudio/scene.json.
3. Renders one seamless lap per microphone into <project>/Recordings (render_mics.py).
4. Imports the mono files to /Game/SpatialAudio/Recordings (looping) and hands them
   to the SpatialDirector and to each mic pawn, then saves.

Re-run it whenever you move a microphone, reshape the spline or change the timing.
"""
import importlib
import json
import os
import sys

import unreal

PROJECT = os.path.abspath(unreal.Paths.project_dir())
TOOLS = os.path.join(PROJECT, "Tools", "spatial_audio")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import render_mics  # noqa: E402

importlib.reload(render_mics)

EAL = unreal.EditorAssetLibrary
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actors = eas.get_all_level_actors()


def by_class(name):
    return [a for a in actors if a.get_class().get_name() == name]


bird = by_class("BP_BirdPath_C")[0]
director = by_class("BP_SpatialDirector_C")[0]
mics = sorted(by_class("BP_MicPawn_C"), key=lambda a: a.get_editor_property("MicIndex"))
spline = bird.get_component_by_class(unreal.SplineComponent)
att = unreal.load_asset("/Game/SpatialAudio/Audio/ATT_Bird").get_editor_property("attenuation")

lap = float(bird.get_editor_property("LapSeconds"))
interval = float(bird.get_editor_property("CallInterval"))
SAMPLES = 2400  # 100 Hz over a 24 s lap; positions are linearly interpolated between them
npts = spline.get_number_of_spline_points()
path = []
for i in range(SAMPLES):
    t = lap * i / SAMPLES
    p = spline.get_location_at_spline_input_key(t / lap * npts, unreal.SplineCoordinateSpace.WORLD)
    path.append([t, p.x, p.y, p.z])

scene = {
    "sample_rate": 48000,
    "lap_seconds": lap,
    "call_interval": interval,
    "speed_of_sound": float(director.get_editor_property("SpeedOfSound")),
    "ref_distance": 0.02 * float(att.get_editor_property("falloff_distance")),  # UE Inverse model
    "lpf": {
        "radius_min": float(att.get_editor_property("lpf_radius_min")),
        "radius_max": float(att.get_editor_property("lpf_radius_max")),
        "freq_min": float(att.get_editor_property("lpf_frequency_at_min")),
        "freq_max": float(att.get_editor_property("lpf_frequency_at_max")),
    },
    "call_wav": "SourceAudio/BirdCall.wav",
    "path": path,
    "mics": [{"index": int(m.get_editor_property("MicIndex")), "name": str(m.get_editor_property("SpeakerName")),
              "pos": [m.get_actor_location().x, m.get_actor_location().y, m.get_actor_location().z]} for m in mics],
    "listener": [0.0, 0.0, 0.0],
}
os.makedirs(os.path.join(PROJECT, "Saved", "SpatialAudio"), exist_ok=True)
with open(os.path.join(PROJECT, "Saved", "SpatialAudio", "scene.json"), "w") as f:
    json.dump(scene, f)

out_dir = os.path.join(PROJECT, "Recordings")
info = render_mics.render(scene, PROJECT, out_dir)

# import mono mic files
tasks = []
for ch in info["channels"]:
    if not ch["index"]:
        continue
    t = unreal.AssetImportTask()
    t.filename = os.path.join(out_dir, ch["file"])
    t.destination_path = "/Game/SpatialAudio/Recordings"
    t.automated = True; t.replace_existing = True; t.save = False
    tasks.append(t)
t = unreal.AssetImportTask()
t.filename = os.path.join(out_dir, "Center_Binaural.wav")
t.destination_path = "/Game/SpatialAudio/Recordings"
t.automated = True; t.replace_existing = True; t.save = False
tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
waves = []
for t, m in zip(tasks, mics):
    w = unreal.load_asset(t.imported_object_paths[0])
    w.set_editor_property("looping", True)
    EAL.save_loaded_asset(w)
    waves.append(w)
    m.set_editor_property("Recording", w)
center = unreal.load_asset(tasks[-1].imported_object_paths[0])
center.set_editor_property("looping", True)
EAL.save_loaded_asset(center)
waves.append(center)  # Recordings[8] = centre binaural (solo index 9)
director.set_editor_property("Recordings", waves)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
print("Rendered %d recordings (8 mics + centre binaural) to %s (normalised %.1f dB)" % (len(waves), out_dir, info["normalisation_db"]))
for ch in info["channels"]:
    print("  %-22s dist %5.0f-%5.0f cm  gain %6.1f to %5.1f dB  %s" % (
        ch["name"], ch["distance_cm"][0], ch["distance_cm"][1], ch["gain_db"][0], ch["gain_db"][1], ch["file"]))
