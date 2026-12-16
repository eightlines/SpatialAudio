# Bird Loop, live in TouchDesigner

A live version of the Unreal bird loop that needs no Unreal and no prerecorded files. The bird
flies a closed spline around the listener and calls every few seconds. TouchDesigner renders
one feed per real speaker as it plays, from the distance attenuation and propagation delay
between the bird and that speaker. It also renders a binaural mix for headphones at the
centre. Open `SoundEngine.toe` (TouchDesigner 2025.33230).

Everything lives in `/project1/SoundEngine`. Its Python is in `scripts/`, which the DATs sync to, so
code changes show up as normal diffs.

**The audio runs in its own process.** `AudioEngine.tox` is loaded by the Engine COMP
`/project1/SoundEngine/audio_te` (TouchEngine, independent clock), so the editor and the rest of
the project cannot make the audio stutter. Its inputs are the `path_points` and `speakers`
tables, and its parameters are bound to the Audio page of `SoundEngine`. It sends back
`null_status`, with the lap time, the bird position and per-speaker distance, gain and level,
which the editor draws. The audio device outputs live inside the tox. Its DATs load
`scripts/*.py` when it starts, so after editing `audio_engine.py` or `spatial.py` pulse
**Initialize** on `audio_te`.

## The 3D view

`/project1/SoundEngine` is a Container COMP and the Perform window. Its background is `out1`,
which shows the 3D view (or the 2D editor, see **Perform View**), and the container itself is the
mouse area. The 3D view is a scene like the Unreal level, built
from SOPs and instanced geometry in a Render TOP: the room box, a 1 m floor grid, the spline
(with its shadow on the floor), white path points, orange speakers (purple subwoofers, brighter
when louder), the red bird (it swells when it calls), lines from the bird to every speaker
(brighter for the louder ones), and the listener with a 3D arrow to the front (SOPs `arrow_shaft` and `arrow_head` -> `null_arrow`,
drawn by `geo_listener` at the listener position; edit those SOPs to restyle it).

* **Right mouse drag**, or **left drag on empty background**, orbits round the centre of the room.
  In a snapped 1/2/3 view a left drag on empty background **pans** instead (the **Pan** offset on
  the View page); a right drag goes back to orbiting round the room centre, and from then on
  left drag orbits too.
* **Middle mouse drag** pans in any view. Orbits then turn round the panned centre (until you
  snap to a 1/2/3 view and orbit out of it, or press **Reset View**, which returns to the Top view). **Wheel** zooms.
  Keys **1 / 2 / 3** snap to the Top, Front (from behind the listener) and Left views; the
  view name shows bottom left (`text_viewname`) until you orbit away.
  Keys **O / P** switch to an orthographic (flat, true to scale) or perspective camera
  (**Projection** on the View page). In a level view such as Front or Left, left drag moves
  the item across and up/down in the view plane.
* **Left click** selects a path point or speaker. **Left drag** moves it across the horizontal
  plane at its height. **Shift + left drag** moves it up or down. Moves snap to **Drag Snap**.
* The **View** page has the orbit angles and distance, **Reset View**, and **Perform View** to
  switch the Perform window between this 3D view and the 2D editor.

**Labels and status text** are Text TOPs composited over the render, so each has its own
font, size and colour: `text_speakers` (number and name), `text_levels` (distance and dB),
`text_points` (P1, P2 ...) and `text_status` (the lines at the top). The label TOPs read
Specification DATs (`labels_*`, filled by `scene_labels.py`) with one row per label, placed
beside its object with the same camera maths as the render.

The scripts are `scene3d.py` (camera maths shared by the render, labels and picking),
`scene_sops.py` (lines), `scene_inst.py` (instance tables), `scene_labels.py` (label
positions) and `edit3d.py` (left click and drag) and `orbit3d.py` (right drag and wheel, from the `mouse3d` Mouse In CHOP; Shift comes from the `keys3d` Keyboard In CHOP).

## The 2D editor

With **Perform View** set to 2D, `switch_view` sends the 2D editor (`null_view`) to `out1`
instead, and the mouse goes to `edit_panel.py`. It has three views and an info panel:

* **Plan**: from above, with x to the right and y to the front.
* **Front**: x across, z up.
* **Side**: y across, z up.

Click a white path point or an orange speaker to select it, then drag it. Dragging in the plan
moves x and y, in the front view x and z, and in the side view y and z. Moves snap to
**Drag Snap** (50 mm by default). A floor speaker and the ceiling speaker above it sit on the
same spot in the plan, so click again to select the other one.

The info panel shows the lap, the time to the next call, the selected item measured from the
walls and floor, and a speaker-to-speaker distance matrix in mm. The `spacing_mm` DAT has the
same numbers as a table: distance from the left wall, from the back wall, height above the
floor, distance to the listener, and distance to every other speaker.

## Parameters on `/project1/SoundEngine`

| Page | What it does |
| --- | --- |
| Room | Room width, depth and height in mm, to match the real room. **Speakers to Corners** moves the first 8 full-range speakers to the corners, minus **Corner Inset**. **Lock Speakers + Room** stops speaker and room edits once the room is set up. **Listener** sets the listener position. |
| Speakers | **New Speaker Type** (full range or subwoofer), then **Add Speaker**. For the selected speaker you can set the name, the type and the position in mm, or **Remove Selected Speaker**. |
| Path | **Lap (s)** sets the time for one trip round the spline. **Constant Speed** is off by default, which matches Unreal: every segment between two points takes the same time, so the bird is faster where the points are far apart. The default path is the Unreal spline's 20 points, and it matches the Unreal path exactly. You can set the selected point's position, add a point after it, remove it, or use **Reset to Original Loop**. **Drag Snap** and the view zoom are here too. |
| Audio | **Play**, **Mute** (silences every output while the bird keeps flying) and **Restart Lap**, the call interval and WAV, the speed of sound, the full-level distance (1 m), air absorption, output gain, the sub crossover, the speaker device output, and the headphone source (centre binaural, solo speaker or off). |

## The audio model

This is the same model as `Tools/spatial_audio/render_mics.py`, run live. For each speaker the
engine computes the following:

* **Propagation delay:** it works out when the sound heard now left the bird, so Doppler shift
  follows from the delay.
* **Inverse-distance gain:** the gain is min(1, 1 m / d).
* **Air absorption:** a one-pole low-pass that falls from 20 kHz at 2 m to 5 kHz at 20 m.

**Subwoofers** play a low-passed sum of the full-range feeds, because low frequencies are not
directional. A bird call has almost nothing below 120 Hz, so a sub adds little here, but it is
supported for other sounds.

**Headphones** hear two ear points 87.5 mm either side of the listener, with a Brown-Duda head
shadow. The head faces +y.

Speaker N is output channel N of `out_speakers` (inside `AudioEngine.tox`), in the order of the
`speakers` table. To use a multichannel interface, open the tox and set that CHOP to ASIO and your device,
save the tox, and turn on **Speaker Device Out**.
