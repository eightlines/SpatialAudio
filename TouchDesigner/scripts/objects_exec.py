"""Parameter Execute callbacks on the sound object COMPs (sound_objects/*).

A Trigger or Stop pulse on an object bumps its Trigcount / Stopcount; the 'objects' table
carries the counters into the audio engine, which starts or stops the sound when they change.
Changing an object's Label renames its COMP to match (spaces become underscores).
Trigger from anywhere with  op('/project1/SoundEngine/sound_objects/Bird').par.Trigger.pulse()
"""


def onPulse(par):
    op('spatial').module.count_pulse(par)
    return


def onValueChange(par, prev):
    if par.name == 'Label':
        op('spatial').module.label_changed(par)   # the COMP is renamed after its Label
    return


def onValuesChanged(changes):
    return


def onExpressionChange(par, val, prev):
    return


def onExportChange(par, val, prev):
    return


def onEnableChange(par, val, prev):
    return


def onModeChange(par, val, prev):
    return
