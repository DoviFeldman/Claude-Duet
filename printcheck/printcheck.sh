#!/bin/bash
# Usage: printcheck.sh MODEL.stl [options]   (see --help)
DIR=$(dirname "$(readlink -f "$0")")
exec env PYTHONPATH="$DIR" python3 -m printcheck "$@"
