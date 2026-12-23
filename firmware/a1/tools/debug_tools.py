"""Locate CubeIDE's native debug tools. 'server' connects to ST-LINK; 'check' does not."""
from pathlib import Path
import os
import shutil
import subprocess
import sys

PLUGINS = Path('/Applications/STM32CubeIDE.app/Contents/Eclipse/plugins')
def locate(pattern, fallback=None):
    candidates = sorted(PLUGINS.glob(pattern))
    found = candidates[-1] if candidates else (Path(shutil.which(fallback)) if fallback and shutil.which(fallback) else None)
    if found is None:
        raise SystemExit('Missing CubeIDE debug tool: ' + pattern)
    return found

def gdb():
    if os.environ.get('ARM_GCC_BIN'):
        return Path(os.environ['ARM_GCC_BIN']) / 'arm-none-eabi-gdb'
    return locate('com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.*/tools/bin/arm-none-eabi-gdb', 'arm-none-eabi-gdb')

def server():
    return locate('com.st.stm32cube.ide.mcu.externaltools.stlink-gdb-server.*/tools/bin/ST-LINK_gdbserver')

def programmer():
    return locate('com.st.stm32cube.ide.mcu.externaltools.cubeprogrammer.*/tools/bin/STM32_Programmer_CLI')

mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
if mode == 'gdb':
    exe = str(gdb())
    os.execv(exe, [exe, *sys.argv[2:]])
elif mode == 'check':
    for exe in (gdb(), server()):
        subprocess.run([str(exe), '--version'], check=True)
    print('CubeProgrammer:', programmer())
    print('Native debug executables available; no hardware accessed.')
elif mode == 'server':
    # Explicitly connects to the board; no firmware is loaded until GDB requests it.
    exe = str(server())
    os.execv(exe, [exe, '-d', '-p', '61234', '-cp', str(programmer().parent),
                  '--frequency', '125', '-s'])
else:
    raise SystemExit('Usage: debug_tools.py [check|server|gdb ...]')
