#!/bin/sh
exec python3 "$(dirname "$0")/debug_tools.py" gdb "$@"
