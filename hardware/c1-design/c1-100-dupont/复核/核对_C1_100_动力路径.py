"""Prove the main power paths against a native EasyEDA copper snapshot."""

import argparse
from collections import defaultdict, deque
import json
import math
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'c1-linked/复核'))
import 核对_C1_铜连通性 as copper


MIL_MM = 0.0254
LAYERS = frozenset({1, 2})
PATHS = (
    ('VBAT_SW', 'J1.1', 'J2.1', 2.40, 4),
    ('5V_BUS', 'J2.3', 'J5.2', 2.40, 4),
    ('5V_BUS', 'J2.3', 'M04.L01', 1.30, 2),
    ('GND', 'J2.4', 'J1.2', 2.40, 4),
    # J2.2 returns the converter input current. J2.4 is the 5 V output return.
    ('GND', 'J2.4', 'J2.2', 2.00, 4),
    ('GND', 'J2.4', 'J5.1', 2.40, 4),
    ('GND', 'J2.4', 'M04.L03', 2.00, 2),
    ('GND', 'M04.L03', 'M04.L08', 1.60, 1),
    ('MOTOR_A1', 'M04.L04', 'J3.1', 1.00, 1),
    ('MOTOR_A2', 'M04.L05', 'J3.2', 1.00, 1),
    ('MOTOR_B1', 'M04.L07', 'J4.1', 1.00, 1),
    ('MOTOR_B2', 'M04.L06', 'J4.2', 1.00, 1),
)


def via_groups(tracks, vias, minimum):
    """Retain only via arrays joining the same qualified track geometry on both layers."""
    contacts = {}
    for via, raw in vias:
        contacts[via.name] = (
            {track.name for track in tracks if 1 in track.layers and copper.contact(via, track)},
            {track.name for track in tracks if 2 in track.layers and copper.contact(via, track)},
        )
    result = {}
    for via, raw in vias:
        top, bottom = contacts[via.name]
        nearby = [other.name for other, peer in vias
                  if math.hypot(raw['x'] - peer['x'], raw['y'] - peer['y']) * MIL_MM < 1.8]
        options = [[name for name in nearby if a in contacts[name][0] and b in contacts[name][1]]
                   for a in top for b in bottom]
        group = max(options, key=len, default=[])
        if len(group) >= minimum:
            result[via.name] = group
    return result


def route_witness(board, entries, net, begin, end, width, minimum_parallel):
    assert entries[begin][0] == entries[end][0] == net
    pads = [copper.placed_pad(ref, entries[ref][1], LAYERS) for ref in (begin, end)]
    tracks = [copper.route_object(raw, key, LAYERS)
              for key in ('lines', 'arcs') for raw in board['copper'][key]
              if raw['net'] == net and raw['lineWidth'] * MIL_MM + 0.003 >= width]
    vias = [(copper.route_object(raw, 'vias', LAYERS), raw) for raw in board['copper']['vias']
            if raw['net'] == net and raw['holeDiameter'] * MIL_MM >= 0.399
            and raw['diameter'] * MIL_MM >= 0.796]
    groups = via_groups(tracks, vias, minimum_parallel) if minimum_parallel > 1 else {
        via.name: [via.name] for via, _ in vias}
    elements = pads + tracks + [via for via, _ in vias if via.name in groups]
    edges = defaultdict(list)
    for i, a in enumerate(elements):
        for j, b in enumerate(elements[i + 1:], i + 1):
            if copper.contact(a, b):
                edges[i].append(j)
                edges[j].append(i)
    queue = deque([0])
    parent = {0: None}
    while queue and 1 not in parent:
        current = queue.popleft()
        for next_node in edges[current]:
            if next_node not in parent:
                parent[next_node] = current
                queue.append(next_node)
    path = []
    cursor = 1 if 1 in parent else None
    while cursor is not None:
        path.append(elements[cursor])
        cursor = parent[cursor]
    return {'net': net, 'from': begin, 'to': end, 'target_width_mm': width,
            'via_parallel_floor': minimum_parallel, 'verified': bool(path),
            'minimum_track_width_mm': min((p.width * MIL_MM for p in path if p.width is not None), default=None),
            'via_arrays': {p.name: groups[p.name] for p in path if p.name in groups},
            'witness': [item.name for item in reversed(path)]}


def inspect(board):
    issues = []
    entries = copper.pad_inventory(board, issues, verify_capture=bool(board.get('capture')))
    if issues:
        raise ValueError(issues)
    paths = [route_witness(board, entries, *path) for path in PATHS]
    return {'project': board.get('project'), 'capture_sha256': board.get('semanticSha256'),
            'passed': all(result['verified'] for result in paths), 'paths': paths}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    result = inspect(json.loads(args.snapshot.read_bytes()))
    report = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.out:
        args.out.write_text(report)
    else:
        print(report, end='')
    raise SystemExit(0 if result['passed'] else 1)
