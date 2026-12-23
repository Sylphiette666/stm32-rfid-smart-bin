# CubeIDE external Makefile project and terminal share the same build entry.
PYTHON ?= python3
.PHONY: all clean test
all:
	$(PYTHON) tools/build_gcc.py
clean:
	$(PYTHON) tools/build_gcc.py --clean
test:
	$(PYTHON) tools/test_host.py
