# Sound Engine, live in TouchDesigner

A live spatial audio scene that started as the Unreal bird loop. Sound objects move along
splines or lines, or sit still, and play their audio when triggered or on a loop. The first
object is the bird, which flies the Unreal spline around the listener and calls every few
seconds. TouchDesigner renders one feed per real speaker as it plays, from the distance
attenuation and propagation delay between every object and that speaker. It also renders a binaural mix for headphones at the
centre. Open `SoundEngine.toe` (TouchDesigner 2025.33230).

![Sound Engine, perspective view](../Docs/td_perspective.png)

Everything lives in `/project1/SoundEngine`. Its Python is in `scripts/`, which the DATs sync to, so
code changes show up as normal diffs.

**The audio runs in its own process.** `AudioEngine.tox` is loaded by the Engine COMP
`/project1/SoundEngine/audio_te` (TouchEngine, independent clock), so the editor and the rest of
the project cannot make the audio stutter. Its inputs are the `objects`, `obj_points` and
`speakers` tables, and its parameters are bound to the Audio page of `SoundEngine`. It sends
back `null_status`, with the time, which objects are sounding and each speaker's level, which
the editor draws. The audio device outputs live inside the tox. Its DATs load
`scripts/*.py` when it starts, so after editing `audio_engine.py` or `spatial.py` pulse
**Initialize** on `audio_te`.

## The 3D view

`/project1/SoundEngine` is a Container COMP and the Perform window. Its background is `out1`,
which shows the 3D view (single, or plan + elevations, see **Perform View**), and the container itself is the
mouse area. The 3D view is a scene like the Unreal level, built
from SOPs and instanced geometry in a Render TOP: the room box, a 1 m floor grid, the spline
(with its shadow on the floor), path points, orange speakers (purple subwoofers, brighter
when louder), a ball for every sound object in its colour (it swells when triggered), lines from every
sounding object to every speaker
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
* The **View** page has the orbit angles and distance, **Projection**, **Pan**, **Reset View**,
  and **Perform View**: **Single View** or **Plan + Elevations**.

**Labels and status text** are Text TOPs composited over the render, so each has its own
font, size and colour: `text_speakers` (number and name), `text_levels` (distance and dB),
`text_points` (P1, P2 ...) and `text_status` (the lines at the top). The label TOPs read
Specification DATs (`labels_*`, filled by `scene_labels.py`) with one row per label, placed
beside its object with the same camera maths as the render.

The scripts are `scene3d.py` (camera maths shared by the render, labels and picking),
`scene_sops.py` (lines), `scene_inst.py` (instance tables), `scene_labels.py` (label
positions) and `edit3d.py` (left click and drag) and `orbit3d.py` (right drag and wheel, from the `mouse3d` Mouse In CHOP; Shift comes from the `keys3d` Keyboard In CHOP).

## Plan + Elevations view

![Plan and elevations](../Docs/td_plan_elevations.png)

With **Perform View** set to **Plan + Elevations**, `switch_render` swaps the single render for
`layout_quad`: Top on the left (straight down, full height), Front top right and Left bottom
right (`layout_elev`). They are orthographic cameras (`cam_top`, `cam_front`, `cam_left`
rendered by `render_top`, `render_front`, `render_left`) looking at the same geometry COMPs,
all at the same scale. The wheel zooms and middle drag (or left drag on empty background) pans
every pane. The labels are the same Text TOPs, with one set of rows per pane, and each pane's
name is in its bottom-left corner. Click and drag work in any pane, using that pane's camera:
in Top an item moves across the floor plane, in Front and Left across and up/down.

Where two objects line up on screen (a floor speaker under a ceiling speaker in Top), only the
one nearest the camera is labelled, in every view (`OVERLAP_PX` in `scene_labels.py`).

The `spacing_mm` DAT has the speaker measurements as a table: distance from the left wall,
from the back wall, height above the floor, distance to the listener, and distance to every
other speaker.

## Sound objects

Every sound object is a Base COMP in `/project1/SoundEngine/sound_objects` with its own
parameters (the **Sound Object** page) and a `points` table. Changing its **Label** renames
the COMP to match (spaces become underscores), and **Selected Object Name** shows the label:

* **Kind**: **Spline** loops round a closed curve through its points (a new one is a 4-point
  circle, 3 m radius), **Line** moves back and forth along its points (a new one has 2), and
  **Static** stays on its one point.
* **Audio CHOP**: an Audio File In CHOP. The engine plays that CHOP's file itself (WAV, 16/24/32
  bit or float), so a trigger starts it at an exact sample. Drag the CHOP onto the field, or type
  a path relative to `sound_objects` (the bird's is `./audio`, inside the Bird COMP).
* **Gain (dB)**, **Mode**: **Trigger** plays the file once per **Trigger** pulse (and every
  **Auto Repeat** seconds if that is above 0, the bird uses 3 s); **Loop** plays it round and round,
  **Trigger** restarts it and **Stop** stops it. **Stop** also cuts one-shots and auto repeat.
* **Lap (s)** (24 s for a new object), **Start Offset** (where on the path it starts, 0-1 of a
  lap, so objects on the same path don't move together), **Constant Speed** for the movement, **Colour**, **Label**, and **Show Influence
  Sphere**: three circles at the distance where the object's level falls to its own **Sphere Edge
  Level** (-20 dB by default), from its gain and the inverse-distance law.

Trigger an object from anywhere with
`op('/project1/SoundEngine/sound_objects/Bird').par.Trigger.pulse()`, or bind its **Trigger**
parameter to a CHOP. The pulse bumps a counter (`objects_exec.py`) that the `objects` table
carries into the engine.

The **Objects** page on SoundEngine has **Add Spline (circle)**, **Add Line (2 points)** and
**Add Static Object**, the selected object (also picked by clicking one of its points or the
static object itself), **Trigger** / **Stop** / **Open Parameters** / **Remove** for it (Remove
asks first and saves the object to `Backup/removed_objects`; **Ctrl+Z** or **Undo Remove Object**
brings it back), and the
selected point's position, **Add Point After Selected**, **Remove Selected Point** and
**Drag Snap**. **Open Selected Object Parameters** opens the object's own parameters (Audio
CHOP, Gain, Mode ...). Points are drawn in the complementary colour of their curve; the selected
object's points are brighter and bigger, with P1, P2 ... labels, and the selected point is yellow. `objects_table.py` builds the `objects` and `obj_points` tables from
the COMPs.

## Parameters on `/project1/SoundEngine`

| Page | What it does |
| --- | --- |
| Room | Room width, depth and height in mm, to match the real room. **Speakers to Corners** moves the first 8 full-range speakers to the corners, **Corner Inset** mm in from the walls (any other speakers stay put). **Lock Speakers + Room** stops speaker and room edits once the room is set up. **Listener** sets the listener position. |
| Speakers | **New Speaker Type** (full range or subwoofer), then **Add Speaker**. For the selected speaker you can set the name, the type and the position in mm, or **Remove Selected Speaker**. |
| Objects | Add, select, trigger, edit and remove sound objects and their points (see Sound objects), **Drag Snap**. |
| Audio | **Play**, **Mute** (silences every output while the objects keep moving) and **Restart** (time back to 0, sounds stopped), the full-level distance (1 m), output gain, the sub crossover, the speaker device output, and the headphone source (centre binaural, solo speaker or off). |

## The audio model

This is the same model as `Tools/spatial_audio/render_mics.py`, run live. For each speaker the
engine computes the following:

* **Propagation delay:** it works out when the sound heard now left each object (speed of sound
  fixed at 343 m/s), so Doppler shift follows from the delay.
* **Inverse-distance gain:** the gain is min(1, 1 m / d).

**Subwoofers** play a low-passed sum of the full-range feeds, because low frequencies are not
directional. A bird call has almost nothing below 120 Hz, so a sub adds little here, but it is
supported for other sounds.

**Headphones** hear two ear points 87.5 mm either side of the listener, with a Brown-Duda head
shadow. The head faces +y.

Speaker N is output channel N of `out_speakers` (inside `AudioEngine.tox`), in the order of the
`speakers` table. To use a multichannel interface, open the tox and set that CHOP to ASIO and your device,
save the tox, and turn on **Speaker Device Out**.
