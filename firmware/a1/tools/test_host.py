"""Run the existing fault-injection suite with the macOS/Linux host C compiler."""
from pathlib import Path
import argparse
import json
import os
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--c1', action='store_true', help='Test the C1 100 mm carrier')
args = parser.parse_args()
OUT = ROOT / ('build/host-c1' if args.c1 else 'build/host-posix')
OUT.mkdir(parents=True, exist_ok=True)
(ROOT / 'build/host').mkdir(parents=True, exist_ok=True)
cc = shlex.split(os.environ.get('CC', 'cc'))
if args.c1:
    cc.append('-DBOARD_C1_100=1')
suites = [
    ('storage', ['src/storage.c'], ['']),
    ('app', ['src/storage.c', 'src/app.c', 'src/console.c'], ['', 'buttons', 'ui', 'activity', 'volume', 'audio']),
    ('rfid', ['src/rfid.c'], ['']),
    ('sensors', ['src/devices.c'], ['', 'startup', 'splash', 'card', 'panels', 'volume', 'range']),
    ('nor', ['src/nor.c'], ['']),
]
results = []
for name, sources, cases in suites:
    exe = OUT / name
    subprocess.run([*cc, '-std=c11', '-Wall', '-Wextra', '-g', '-Iinclude',
                    'tests/' + name + '_test.c', *sources, '-o', str(exe)], cwd=ROOT, check=True)
    for case in cases:
        p = subprocess.run([str(exe)] + ([case] if case else []), cwd=ROOT,
                           text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(name + (':' + case if case else '') + ': ' + p.stdout, end='')
        results.append({'test': name, 'case': case or 'default',
                        'passed': p.returncode == 0, 'output': p.stdout})
        (OUT / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
        if p.returncode:
            raise SystemExit(p.returncode)
print(f'{len(results)} host cases passed')
