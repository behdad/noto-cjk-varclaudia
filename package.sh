#!/usr/bin/env bash
# Check both fonts, compress them, and stage the release files in dist/.
set -euo pipefail
cd "$(dirname "$0")"
./build.sh Sans check & sans=$!
./build.sh Serif check
wait $sans
rm -rf dist && mkdir dist
fonts=(Noto{Sans,Serif}CJKjp-VARClaudia-VF.{otf,ttf})
(cd fonts && cp "${fonts[@]}" ../dist/)
cp OFL.txt dist/
export PYTHONPATH="${FONTTOOLS:-$HOME/fonttools}/Lib"
for f in "${fonts[@]}"; do [[ $f != *.ttf ]] || python3 tools/bounds.py "dist/$f"; done
python3 tools/woff2.py dist "${fonts[@]/#/dist/}"      # also checks that the tables survive
python3 tools/manifest.py dist > dist/verified.json
(cd dist && sha256sum *.otf *.ttf *.woff2 > SHA256SUMS)
ls -l dist
