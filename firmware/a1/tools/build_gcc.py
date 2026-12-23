"""Build the existing register-level firmware with GNU Arm; never flash hardware."""
import argparse
import hashlib
import json
import os
import re
import struct
from pathlib import Path
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--toolchain', help='Directory containing arm-none-eabi-gcc')
parser.add_argument('--clean', action='store_true')
parser.add_argument('--c1', action='store_true', help='Build for the C1 100 mm carrier')
args = parser.parse_args()
name = 'SmartBin_C1' if args.c1 else 'SmartBin_A1'
out = ROOT / ('build/gcc-c1' if args.c1 else 'build/gcc')
if args.clean:
    shutil.rmtree(out, ignore_errors=True)
    raise SystemExit(0)
selected = args.toolchain or os.environ.get('ARM_GCC_BIN')
if selected:
    gcc = Path(selected).expanduser() / 'arm-none-eabi-gcc'
else:
    found = shutil.which('arm-none-eabi-gcc')
    candidates = sorted(Path('/Applications/STM32CubeIDE.app/Contents/Eclipse/plugins').glob(
        'com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.*/tools/bin/arm-none-eabi-gcc'))
    gcc = Path(found) if found else (candidates[-1] if candidates else None)
if gcc is None or not gcc.is_file():
    parser.error('Install STM32CubeIDE or pass --toolchain /path/to/bin (or ARM_GCC_BIN)')

def tool(name):
    return str(gcc.with_name('arm-none-eabi-' + name))

out.mkdir(parents=True, exist_ok=True)
log = []
def run(command):
    p = subprocess.run([str(x) for x in command], cwd=ROOT, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.append(shlex.join([str(x) for x in command]) + '\n' + p.stdout)
    (out / 'build.log').write_text('\n'.join(log))
    if p.stdout:
        print(p.stdout, end='')
    if p.returncode:
        raise SystemExit(p.returncode)
    return p.stdout

version = run([gcc, '--version']).splitlines()[0]
common = ['-mcpu=cortex-m3', '-mthumb', '-mfloat-abi=soft', '-g3', '-Os',
          '-ffunction-sections', '-fdata-sections', '-fno-common']
includes = [ROOT / 'include', ROOT / 'vendor/CMSIS5_Core',
            ROOT.parent / 'legacy/SmartBin_F103/CMSIS/Device']
cflags = common + ['-std=c11', '-Wall', '-Wextra', '-Werror',
          # OLED rows intentionally use bounded snprintf truncation, as in Keil.
          '-Wno-format-truncation', '-DSTM32F10X_MD']
if args.c1:
    cflags.append('-DBOARD_C1_100=1')
cflags += ['-I' + str(p) for p in includes]
objects = []
commands = []
for source in sorted((ROOT / 'src').glob('*.c')) + [ROOT / 'GCC/no_heap.c']:
    obj = out / (source.stem + '.o')
    command = [str(gcc), *cflags, '-c', str(source), '-o', str(obj)]
    run(command)
    commands.append({'directory': str(ROOT), 'file': str(source), 'arguments': command})
    objects.append(obj)
startup = out / 'startup.o'
run([gcc, *common, '-c', ROOT / 'GCC/startup_stm32f103xb.S', '-o', startup])
elf = out / (name + '.elf')
run([gcc, *common, '-nostartfiles', '--specs=nano.specs', '--specs=nosys.specs',
     '-T' + str(ROOT / 'GCC/STM32F103C8TX_FLASH.ld'),
     '-Wl,-z,noexecstack,--gc-sections,--print-memory-usage,-Map=' + str(out / (name + '.map')),
     *objects, startup, '-Wl,--start-group', '-lc', '-lm', '-Wl,--end-group', '-o', elf])
for fmt, suffix in [('ihex', 'hex'), ('binary', 'bin')]:
    run([tool('objcopy'), '-O', fmt, elf, out / (name + '.' + suffix)])
size_output = run([tool('size'), elf])
symbols = {}
nm_output = subprocess.check_output([tool('nm'), '--defined-only', str(elf)], text=True)
for line in nm_output.splitlines():
    parts = line.split()
    if len(parts) == 3:
        symbols[parts[2]] = int(parts[0], 16)
# Validate the actual linked vector bytes, including the labeled first entry.
reference = re.findall(r'^\s*(?:__Vectors\s+)?DCD\s+(\S+)',
                       (ROOT / 'src/startup.s').read_text(), re.M)
if len(reference) != 59 or reference[:3] != ['__initial_sp', 'Reset_Handler', 'NMI_Handler']:
    raise SystemExit('Unexpected F103 medium-density reference vector table')
image = (out / (name + '.bin')).read_bytes()
vectors = struct.unpack('<59I', image[:59 * 4])
if vectors[0] != 0x20005000:
    raise SystemExit('Initial stack pointer does not match 20 KiB SRAM')
for handler, value in zip(reference[1:], vectors[1:]):
    expected = 0 if handler == '0' else symbols[handler] | 1
    if value != expected:
        raise SystemExit('Vector mismatch: ' + handler)
if symbols['_stack_limit'] != 0x20004000 or symbols['_estack'] != 0x20005000:
    raise SystemExit('Stack boundaries do not match the F103C8 memory layout')
flash = len(image)
ram = symbols['_ebss'] - 0x20000000
if flash > 65536 or ram + 4096 > 20480:
    raise SystemExit('STM32F103C8 memory limit exceeded')
result = {'compiler': version, 'flash_image_bytes': flash, 'flash_limit_bytes': 65536,
          'ram_static_bytes': ram, 'stack_reserved_bytes': 4096, 'ram_limit_bytes': 20480,
          'hardware_tested': False, 'vector_entries_checked': len(vectors),
          'vector_order_matches_keil': True,
          'files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted(out.glob(name + '.*')) if p.suffix in ('.elf', '.hex', '.bin')}}
(out / 'compile_commands.json').write_text(json.dumps(commands, indent=2))
(out / 'validation.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=2))
