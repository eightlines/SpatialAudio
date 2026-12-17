# Spatial Audio

Room-scale spatial sound for a room with real speakers in it. Sound objects (a bird, a river, an
engine ...) move along splines or lines, or sit still, and play when triggered or on a loop.
The engine renders one feed per real speaker from the distance and delay between every object
and that speaker, plus a binaural mix for headphones at the centre.

There are two versions in this repo:

* **TouchDesigner Sound Engine** (`TouchDesigner/`): the live version. Build and edit the scene
  while it plays: add sound objects, drag their points and the speakers, trigger sounds on demand.
* **Unreal bird loop** (the rest of the repo): the original UE 5.9 test scene, which renders eight
  corner microphone recordings offline.

## TouchDesigner Sound Engine

Open `TouchDesigner/SoundEngine.toe` (TouchDesigner 2025.33230) and open the Perform window.
The full guide is [TouchDesigner/README.md](TouchDesigner/README.md).

![Sound Engine, perspective view](Docs/td_perspective.png)

The 3D view shows the room, the speakers with their live levels, every sound object with its path,
points and influence sphere, and the listener with an arrow to the front. Lines run from each
sounding object to every speaker, brighter for the louder ones.

* **Mouse:** left drag moves a point, object or speaker (Shift + drag moves it up or down).
  Right drag or a left drag on empty background orbits, middle drag pans and the wheel zooms.
* **Keys:** 1 / 2 / 3 snap to the Top, Front and Left views, O / P switch between orthographic
  and perspective.
* **Sound objects:** add a spline, line or static object from the Objects page. Each one has its
  own Audio CHOP, gain, trigger or loop mode, lap time, start offset, colour and influence sphere.
* **Speakers:** add or remove speakers and subwoofers, set the room size, and lock them once the
  room is set up. The `spacing_mm` table lists the measurements for setting up the real room.
* **Audio:** the engine runs in its own process (`AudioEngine.tox` in a TouchEngine COMP), so the
  editor can't make it stutter. Mute keeps everything moving while silencing the outputs.

**Plan + Elevations** (Perform View on the View page) shows Top, Front and Left orthographic views
at the same scale. You can click and drag in any of them.

![Sound Engine, plan and elevations](Docs/td_plan_elevations.png)

## Unreal bird loop

An Unreal Engine 5.9 test scene for room-scale spatial sound. A red cube (the "bird") flies a
warped circle (about 22 m across, ±3.8 m up and down) around a listener at the centre of a 12 m
cube and calls every 3 seconds. The loop is bigger than the cube, so the bird passes outside the
speaker array and the corners differ by up to about 16 dB. Eight
virtual microphones sit at the corners of that cube. Each one "records" the bird from its corner
as a mono file, so the eight files can be played on eight real speakers in the corners of a real
room, through TouchDesigner or any multichannel player.

![Centre headphone monitoring](Docs/screenshot_centre_headphones.png)

### Run it

1. Open `VolumetricSound.uproject` (UE 5.9) and the map `Content/SpatialAudio/Maps/BirdLoop`.
2. Press Play. You hear the bird through Unreal's spatial audio, from the centre of the room.
   For the best headphone experience press **9** (or **C**) for the binaural centre render.

| Key | Action |
| --- | --- |
| 1 to 8 | Solo that microphone's recording (mono, synced to the bird) |
| 9 or C | Centre headphones: binaural stereo render at the listener |
| 0 or L | Back to live spatial audio at the listener |
| Tab | Next microphone |
| Right mouse drag, or WASD | Orbit the view (the listener stays at the centre and turns with the view) |
| Mouse wheel | Zoom |
| F | First person view from the listener's head |
| H | Show or hide the sound lines |

The buttons in the left panel do the same as the number keys. The selected mic gets a pulsing
marker with crosshair lines in the 3D view (live and centre modes mark the listener instead).

![Mic 3 selected](Docs/screenshot_mic3_selected.png)

### How the sound works

* **Live (the listener):** the bird plays `BirdCall` attached to the cube with the attenuation
  asset `ATT_Bird`: inverse distance (gain 1 at 1 m, minus 6 dB per doubling), plus air absorption
  (low-pass from 20 kHz at 2 m down to 5 kHz at 20 m).
* **Microphones:** `Tools/spatial_audio/render_mics.py` computes what each corner hears over one
  lap of the loop: the same inverse-distance gain and air absorption, plus the propagation delay
  (distance / 343 m/s, so Doppler is included). One lap is 24 s with 8 calls, so every file loops
  seamlessly. All files share one normalisation, so their relative levels are real.

* **Centre headphones:** `Center_Binaural.wav` renders each ear 8.75 cm either side of the centre
  (head facing +X), which gives the time difference between the ears, plus a Brown-Duda
  spherical head-shadow filter per ear for the level and tone difference. There is no pinna model,
  so up/down and front/back are weak; left/right is strong (about ±15 dB at the sides).

![Mic levels over one lap](Docs/recordings_levels.png)

### The recordings

`Recordings/` holds:

* `Mic_1_FloorFrontLeft.wav` … `Mic_8_CeilingBackLeft.wav`: mono, 48 kHz, 16-bit, 24 s loops.
* `Mics_8ch.wav`: the same eight in one file, channel N = Mic N.
* `Center_Binaural.wav`: stereo headphone render at the centre.
* `Listener_Center.wav`: a mono reference of the centre position.
* `recordings.json`: positions, distance and gain ranges, normalisation.

Front is +X, right is +Y (Unreal axes), floor is -6 m and ceiling +6 m from the centre.

| Mic | Corner | Position (m) |
| --- | --- | --- |
| 1 | Floor Front Left | +6, -6, -6 |
| 2 | Floor Front Right | +6, +6, -6 |
| 3 | Floor Back Right | -6, +6, -6 |
| 4 | Floor Back Left | -6, -6, -6 |
| 5 | Ceiling Front Left | +6, -6, +6 |
| 6 | Ceiling Front Right | +6, +6, +6 |
| 7 | Ceiling Back Right | -6, +6, +6 |
| 8 | Ceiling Back Left | -6, -6, +6 |

#### Play the recordings in TouchDesigner

Load `Recordings/Mics_8ch.wav` in an **Audio File In CHOP** (Play Mode: Sequential, Repeat on)
and send it to an **Audio Device Out CHOP** on an 8-output interface, mapping channel N to the
speaker in corner N. To play one corner at a time, put a Select CHOP between them.
For headphones, play `Center_Binaural.wav` on a stereo output instead.

### Change the scene, then re-render

* Path shape: select `BirdPath` and edit the **Path Shape** values (Radius, RadialWarp,
  RadialLobes, VerticalWarp, VerticalLobes, VerticalPhase, NumPoints).
* Timing: `LapSeconds` and `CallInterval` on `BirdPath` (keep the lap a whole multiple of the interval).
* Microphones: move the `Mic_N` actors.

Then re-render the recordings from the editor's Python console (Output Log, Python):

```
py "Tools/spatial_audio/ue_render_mics.py"
```

This writes new WAVs to `Recordings/`, reimports them and hooks them up to the scene.
`Tools/spatial_audio/birdcall.py` synthesises the bird call itself.

### Project layout

| Path | What |
| --- | --- |
| `Content/SpatialAudio/Maps/BirdLoop` | The level |
| `Content/SpatialAudio/Blueprints` | `BP_BirdPath`, `BP_MicPawn`, `BP_ListenerPawn`, `BP_SpatialDirector`, `BP_SpatialGameMode` |
| `Content/SpatialAudio/UI/WBP_SpatialDebug` | The debug UI |
| `Content/SpatialAudio/Audio` | `BirdCall`, `ATT_Bird` |
| `Content/SpatialAudio/Recordings` | The imported mic recordings |
| `Tools/spatial_audio` | Bird call synth, mic renderer, editor re-render script |
