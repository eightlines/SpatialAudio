"""Script DAT callbacks: instance tables for the 3D view (TD metres, colour per instance).

inst_points   - one sphere per point of every spline / line object, in the complementary
                colour of its curve (the selected object's points brighter and bigger,
                the selected point yellow)
inst_speakers - one box per speaker (orange full range, purple sub, brighter when louder,
                selected yellow)
inst_objects  - one ball per sound object at its current position, in its colour, swelling
                for a moment when it is triggered (geo_objects)
"""
import colorsys
import numpy as np

SEL = (1.0, 0.8, 0.24)


def complement(rgb):
    """The opposite hue at the same saturation and brightness."""
    h, l, sat = colorsys.rgb_to_hls(*rgb)
    return colorsys.hls_to_rgb((h + 0.5) % 1.0, l, sat)


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    s3 = op('scene3d').module
    m = op('spatial').module
    Bp = parent.SoundEngine
    c = Bp.op('null_status')
    g = (lambda n, d=0.0: float(c[n][0]) if c is not None and c.chan(n) is not None else d)
    scriptOp.clear()
    scriptOp.appendRow(['tx', 'ty', 'tz', 's', 'r', 'g', 'b'])
    if scriptOp.name == 'inst_points':
        sel = int(Bp.par.Selpoint)
        cs = m.object_comps()
        so = int(Bp.par.Selobject)
        sname = cs[so - 1].name if 1 <= so <= len(cs) else ''
        for o in m.objects():
            if o['kind'] == 'static':
                continue
            mine = o['name'] == sname
            comp = complement(o['color'])
            for i, p in enumerate(o['points']):
                q = s3.td(p)
                if mine and (i + 1) == sel:
                    col, sc = SEL, 1.4
                elif mine:
                    col, sc = comp, 1.0
                else:
                    col, sc = tuple(0.7 * v for v in comp), 0.8
                scriptOp.appendRow([q[0], q[1], q[2], sc] + list(col))
    elif scriptOp.name == 'inst_speakers':
        sel = int(Bp.par.Selspeaker)
        for i, s in enumerate(m.speakers()):
            q = s3.td(s['pos'])
            lv = g('level_%d' % (i + 1), -100.0)
            k = 0.35 + 0.65 * min(max((lv + 50) / 45.0, 0), 1)
            if (i + 1) == sel:
                col = SEL
            elif s['type'] == 'subwoofer':
                col = (0.73 * k, 0.43 * k, 1.0 * k)
            else:
                col = (1.0 * k, 0.59 * k, 0.24 * k)
            scriptOp.appendRow([q[0], q[1], q[2], 1.6 if s['type'] == 'subwoofer' else 1.0] + list(col))
    else:
        t = g('t')
        cs = m.object_comps()
        so = int(Bp.par.Selobject)
        sname = cs[so - 1].name if 1 <= so <= len(cs) else ''
        for o in m.objects():
            q = s3.td(m.obj_pos(o, t))
            pulse = max(0.0, 1.0 - g('obj_since_%d' % o['index'], 9.0) / 0.6)
            on = g('obj_active_%d' % o['index']) > 0.5
            k = 1.0 if on else 0.55
            col = SEL if (o['name'] == sname and o['kind'] == 'static') else tuple(k * v for v in o['color'])
            sc = (1.3 if o['kind'] == 'static' else 1.0) + 0.8 * pulse
            scriptOp.appendRow([q[0], q[1], q[2], sc] + list(col))
    return
