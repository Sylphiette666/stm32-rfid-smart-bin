#!/usr/bin/env python3
"""Audit separations in EasyEDA Pro's two-layer C1-98 capture using raw mil drill geometry."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
from itertools import combinations
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

OLD = Path(__file__).resolve().parents[2] / 'c1-linked/复核'
MM_PER_MIL = .0254
JLC_CAPABILITIES = 'https://jlcpcb.com/capabilities/Capabilities?type=1'


def load_helper(name, filename):
    spec = importlib.util.spec_from_file_location(name, OLD / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


geo = load_helper('c1_copper_geometry', '核对_C1_铜连通性.py')


def shape_gap(a, b):
    if geo.shapes_touch(a, b):
        return 0.
    return min(geo.segment_distance(p, q, r, s)
               for p, q in a.edges for r, s in b.edges) - a.radius - b.radius


def box_gap(a, b):
    dx = max(a[0] - b[2], b[0] - a[2], 0)
    dy = max(a[1] - b[3], b[1] - a[3], 0)
    return math.hypot(dx, dy)


def hole_type(copper):
    if copper.kind == 'vias':
        return 'via'
    return 'round' if len(copper.hole.points) == 1 else 'slot'


def hole_ring(copper):
    a, b = copper.solids[0], copper.hole
    if len(a.points) <= 2:
        return a.radius - b.radius - max(
            geo.point_segment(p, a.points[0], a.points[-1]) for p in b.points)
    return min(geo.cross(p, q, x) / geo.distance(p, q)
               for p, q in a.edges for x in b.points) - b.radius


def coordinate(p):
    return [round(v * MM_PER_MIL, 5) for v in p]


def midpoint(pts):
    return [(a + b) / 2 for a, b in zip(pts[0], pts[-1])]


def separated(first, second):
    n1, n2 = first[0], second[0]
    return not n1 or not n2 or n1 != n2


def inventory(board):
    layers = frozenset((1, 2))
    issues = []
    entries = geo.pad_inventory(board, issues, verify_capture=True)
    if issues:
        raise ValueError(issues)
    elements = [(net, geo.placed_pad(ref, pad, layers)) for ref, (net, pad) in entries.items()]
    c = board['copper']
    if c['availability']['routing'] != 'available' or c['availability']['vias'] != 'available':
        raise ValueError('Incomplete native copper capture')
    for kind in ('lines', 'arcs', 'vias'):
        elements.extend((geo.net_of(record), geo.route_object(record, kind, layers))
                        for record in c[kind])
    return elements


def audit(board):
    elements = inventory(board)
    minima = {}
    failures = {}
    search_limit = 165

    def check(kind, g, low, names, extra=None):
        g_mm = g * MM_PER_MIL
        if kind in minima and g_mm >= minima[kind]['gap_mm'] and g_mm + 1e-7 >= low:
            return
        witness = dict(gap_mm=round(g_mm, 6), minimum_mm=low, objects=names)
        if extra is not None:
            witness.update(extra)
        if kind not in minima or witness['gap_mm'] < minima[kind]['gap_mm']:
            minima[kind] = witness
        if g_mm < low - 1e-7:
            failures.setdefault(kind, []).append(witness)

    outline = board['outline']['points']
    bx, by = zip(*outline)
    xmin, ymin, xmax, ymax = min(bx), min(by), max(bx), max(by)
    mounting_holes = [(f'MH{i+1}', geo.Shape((tuple(v / MM_PER_MIL for v in xy),), 1.6 / MM_PER_MIL))
                      for i, xy in enumerate(((6, 6), (92, 6), (6, 92), (92, 92)))]
    for n, a in elements:
        if a.width is not None:
            check('trace_width', a.width, .1, [a.name], dict(nets=[n]))
        x0, y0, x1, y1 = a.bounds
        check('copper_to_outline', min(x0 - xmin, y0 - ymin, xmax - x1, ymax - y1), .2, [a.name], dict(nets=[n]))
        for name, hole in mounting_holes:
            if box_gap(a.bounds, hole.bounds) > search_limit:
                continue
            g = min(shape_gap(x, hole) for x in a.solids)
            check('copper_to_npth', g, .2, [a.name, name], dict(nets=[n, '']))

    # X-order bounds discard all distant pairs before the exact convex distances.
    ordered = sorted(elements, key=lambda e: e[1].bounds[0])
    for i, first in enumerate(ordered):
        n1, a = first
        for j in range(i+1, len(ordered)):
            second = ordered[j]
            n2, b = second
            if b.bounds[0] - a.bounds[2] > search_limit:
                break
            if not a.layers & b.layers or not separated(first, second):
                continue
            if box_gap(a.bounds, b.bounds) > search_limit:
                continue
            kind = 'copper_' + '_'.join(sorted((a.kind, b.kind)))
            low = .1
            if a.kind == b.kind == 'pad' and (not a.hole and not b.hole):
                kind = 'copper_smd_smd'
                low = .15
            g = min(shape_gap(x, y) for x in a.solids for y in b.solids)
            check(kind, g, low, [a.name, b.name], dict(nets=[n1, n2]))
            for h, t in ((a, b), (b, a)):
                if h.hole is None or t.kind not in ('lines', 'arcs'):
                    continue
                ht = hole_type(h)
                g = min(shape_gap(h.hole, tr) for tr in t.solids)
                check(f'{ht}_hole_to_track', g, .2 if ht == 'via' else .28,
                      [h.name, t.name], dict(nets=[n1, n2], hole_center_mm=coordinate(midpoint(h.hole.points))))
    drilled = [(net, a) for net, a in elements if a.hole is not None]
    for _, a in drilled:
        ht = hole_type(a)
        check(f'{ht}_annular_ring', hole_ring(a), .05 if ht == 'via' else .18, [a.name],
              dict(hole_center_mm=coordinate(midpoint(a.hole.points))))
    for (_, a), (_, b) in combinations(drilled, 2):
        if box_gap(a.hole.bounds, b.hole.bounds) > search_limit:
            continue
        a_type, b_type = hole_type(a), hole_type(b)
        kind = f'hole_distance_{a_type}_{b_type}' if a_type <= b_type else f'hole_distance_{b_type}_{a_type}'
        minimum = .2 if 'via' in (a_type, b_type) else .45
        check(kind, shape_gap(a.hole, b.hole), minimum, [a.name, b.name],
              dict(centers_mm=[coordinate(midpoint(a.hole.points)), coordinate(midpoint(b.hole.points))]))

    for items in failures.values():
        items.sort(key=lambda x: x['gap_mm'])
    return dict(
        source_project=board['project'], source_semantic_sha256=board['semanticSha256'],
        found_primitives=Counter(a.kind for _, a in elements),
        raw_drills_by_type=Counter(hole_type(a) for _, a in drilled),
        jlc_reference=JLC_CAPABILITIES,
        method='Exact convex pad/track core and sweep, native mil ROUND/SLOT, only different-net copper pairs',
        limitations=[
            'Main sections cover native pads, tracks, vias and arcs. See the separately reported pour audit.',
            'Narrow copper outer edges and drill rings are measured before fab tolerance. Check fab recommendations separately.',
            'Via-to-PTH pairs use 0.20 mm as a screening floor; verify borderline mixed pairs with the fabricator.',
            'Straight segment model is exact for C1 route lines. Arc and noncircular ELLIPSE shapes in helper are inscribed.',
            'Pair searches are capped at 4.191 mm. Values above that cap are witnesses and missing pairs are above the cap.',
        ],
        minima=minima, failure_counts={k: len(v) for k, v in failures.items()},
        failures=failures, pass_all_thresholds=not bool(failures))


def arc_points(start, end, angle):
    theta = math.radians(angle)
    chord = geo.distance(start, end)
    if chord < 1e-9 or abs(theta) < 1e-9:
        return [end]
    offset = chord / (2 * math.tan(theta / 2))
    dx, dy = end[0] - start[0], end[1] - start[1]
    center = ((start[0] + end[0]) / 2 - offset * dy / chord,
              (start[1] + end[1]) / 2 + offset * dx / chord)
    r = geo.distance(start, center)
    phi = math.atan2(start[1] - center[1], start[0] - center[0])
    step = min(math.pi / 4, 4 * math.asin(math.sqrt(min(1., .01 / (2 * r)))))
    n = max(1, math.ceil(abs(theta) / step))
    return [(center[0] + r * math.cos(phi + theta * i / n),
             center[1] + r * math.sin(phi + theta * i / n))
            for i in range(1, n)] + [end]


def path_points(raw, closed=False):
    points = [tuple(raw[:2])]
    i = 2
    while i < len(raw):
        arg = raw[i]
        if arg == 'ARC':
            points.extend(arc_points(points[-1], tuple(raw[i+2:i+4]), raw[i+1]))
            i += 4
        elif arg == 'L':
            i += 1
        elif isinstance(arg, (int, float)) and len(raw) > i + 1:
            points.append(tuple(raw[i:i+2]))
            i += 2
        else:
            raise ValueError(f'Unrecognized complex polygon near {raw[i:i+5]}')
    if closed:
        if geo.distance(points[0], points[-1]) > 1e-4:
            raise ValueError('Not a closed contour')
        points[-1] = points[0]
    return points


def audit_pours(board):
    from shapely.geometry import LineString, Point, Polygon, box
    from shapely import make_valid
    from shapely.strtree import STRtree

    def shape_geometry(shape):
        pts = shape.points
        if len(pts) > 2:
            base = Polygon(pts)
        elif pts[0] == pts[-1]:
            base = Point(pts[0])
        else:
            base = LineString(pts)
        return base.buffer(shape.radius, quad_segs=64) if shape.radius else base

    all_minima = []
    violations = []
    all_elements = inventory(board)
    by_layer = {}
    outline = Polygon(board['outline']['points'])
    for poured in board['copper']['poured']:
        geoms = []
        repaired = 0
        kinds = Counter()
        for entry in poured['fills']:
            if entry['sourceUnits'] != 'mil' or entry['lineWidthUnits'] != 'mil':
                raise ValueError('Unexpected materialized pour capture format')
            kind = entry['geometryKind']
            kinds[kind] += 1
            if kind == 'filled-complex-polygon':
                shell, *holes = [path_points(r, closed=True) for r in entry['source']]
                geom = Polygon(shell, holes)
                if not geom.is_valid:
                    geom = make_valid(geom)
                    repaired += 1
                geoms.append(geom)
            elif kind == 'stroked-thermal-spoke-path':
                for path in entry['source']:
                    geom = LineString(path_points(path)).buffer(entry['lineWidth']/2, quad_segs=64)
                    geoms.append(geom)
            else:
                raise ValueError(f'Unexpected materialized pour capture type {kind}')
        tree = STRtree(geoms)
        layer = poured['layer']
        by_layer[layer] = {'shape_kinds': kinds, 'fragments': len(geoms), 'repaired_polygons': repaired,
                           'net': poured['net'], 'copper_to_outline_mm': round(
                               min(outline.boundary.distance(p) for p in geoms) * MM_PER_MIL, 6)}
        best = None
        for net, item in all_elements:
            if layer not in item.layers or net == poured['net']:
                continue
            for convex_shape in item.solids:
                geom = shape_geometry(convex_shape)
                radius = 25
                x0, y0, x1, y1 = geom.bounds
                candidates = tree.query(box(x0-radius, y0-radius, x1+radius, y1+radius))
                if len(candidates) == 0:
                    continue
                gap = min(geom.distance(geoms[idx]) for idx in candidates) * MM_PER_MIL
                witness = dict(layer=layer, gap_mm=round(gap, 6), object=item.name, net=net)
                if best is None or gap < best['gap_mm']:
                    best = witness
                if gap < .1 - .001:
                    violations.append(witness)
        all_minima.append(best)
    return dict(method='Native processed pour polygons, 0.01 mil sagitta, 0.001 mm comparison tolerance',
                by_layer=by_layer, minima=all_minima, violations=violations,
                pass_0p10mm=not violations)


def gerber_drill_agreement(board, archive):
    helper = load_helper('c1_gerber_geometry', '校验_C1_制造预检.py')
    with ZipFile(archive) as z:
        members = {Path(member).name.lower(): member for member in z.namelist()}
        name = members['drill_pth_through.drl']
        plated, drills, slots = helper.read_excellon(z.read(name).decode('utf-8-sig'))
        if not plated:
            raise ValueError('Expected plated drill file')
        pads, vias = helper.native_round_drills(board)
        helper.check_round_drills(name, drills, pads + vias)
        native_slots = [(p.name, coordinate(midpoint(p.hole.points)), p.hole) for _, p in inventory(board)
                        if p.hole is not None and hole_type(p) == 'slot']
        if len(slots) != len(native_slots):
            raise ValueError('CAM slot count differs from native capture')
        for ref, center, hole in native_slots:
            expected_width = 2 * hole.radius * MM_PER_MIL
            expected_length = expected_width + geo.distance(*hole.points) * MM_PER_MIL
            (x0, y0), (x1, y1) = hole.points
            if abs(x0-x1) > 1e-4 and abs(y0-y1) > 1e-4:
                raise ValueError(f'{ref} diagonal slot direction is outside the CAM comparison scope')
            across_rows = abs(x0-x1) < 1e-4
            matches = [s for s in slots if math.dist(s['center_mm'], center) < .005
                       and abs(s['width_mm'] - expected_width) < .005
                       and abs(s['length_mm'] - expected_length) < .005
                       and s['across_rows'] == across_rows]
            if len(matches) != 1:
                raise ValueError(f'{ref} slot has no unique CAM match: {center}')
    return dict(archive=str(archive), archive_sha256=sha256(archive.read_bytes()).hexdigest(),
                plated_rounds=len(drills), plated_slots=len(slots),
                all_drill_dimensions_and_centers_match=True, all_slot_directions_match=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pours', action='store_true', help='also require and use Shapely for rebuilt copper pours')
    parser.add_argument('--gerber', type=Path, help='optional matching Gerber/Excellon ZIP')
    args = parser.parse_args()
    board = json.loads(args.capture.read_text())
    report = audit(board)
    if args.pours:
        report['pours'] = audit_pours(board)
        report['pass_all_thresholds'] &= report['pours']['pass_0p10mm']
    if args.gerber:
        report['gerber_drill_agreement'] = gerber_drill_agreement(board, args.gerber)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'failures'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
