#!/usr/bin/env bash
# Check both fonts, compress them, and stage the release files in dist/.
set -euo pipefail
cd "$(dirname "$0")"
./build.sh Sans check
./build.sh Serif check
mkdir -p dist
fonts=(NotoSansCJKjp-VARClaudia-VF.otf NotoSerifCJKjp-VARClaudia-VF.otf)
(cd fonts && cp "${fonts[@]}" ../dist/)
cp OFL.txt dist/
export PYTHONPATH="${FONTTOOLS:-$HOME/fonttools}/Lib"
python3 tools/woff2.py dist "${fonts[@]/#/dist/}"      # also checks that the tables survive
python3 tools/manifest.py dist > dist/verified.json
(cd dist && sha256sum ./*.otf ./*.woff2 > SHA256SUMS)
ls -l dist
