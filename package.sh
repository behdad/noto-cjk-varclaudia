#!/usr/bin/env bash
# Check both fonts and stage the release files in dist/.
set -euo pipefail
cd "$(dirname "$0")"
./build.sh Sans check
./build.sh Serif check
mkdir -p dist
fonts=(NotoSansCJKjp-VARClaude-VF.otf NotoSerifCJKjp-VARClaude-VF.otf)
(cd fonts && cp "${fonts[@]}" ../dist/)
cp OFL.txt dist/
(cd dist && sha256sum "${fonts[@]}" > SHA256SUMS)
ls -l dist
