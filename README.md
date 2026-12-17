# printcheck binaries

OrcaSlicer (Linux x86_64, Ubuntu 24.04) built with `printcheck/orca-patch/0001-export-diagnostics.patch`
from upstream commit f6f6d4d86820e617e569c88ddceb9aa37e6da524.
Split to stay under GitHub's file size limit. `printcheck/setup.sh` on main fetches and joins it:

    cat orca-custom.tar.gz.part* > orca-custom.tar.gz && sha256sum -c SHA256SUMS
