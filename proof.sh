#!/usr/bin/env bash
# Render sample sheets, light to black, and the README's pictures of parts.  usage: proof.sh [ORIGINALS=1 for the original fonts, into work/]
set -euo pipefail
cd "$(dirname "$0")"
hb_view="${HARFBUZZ:-$HOME/harfbuzz}/build/util/hb-view"
out=proofs; [[ -n "${ORIGINALS:-}" ]] && out=work/proofs
mkdir -p "$out"
for family in Sans Serif; do
    font="fonts/Noto${family}CJKjp-VARClaudia-VF.otf"
    [[ -n "${ORIGINALS:-}" ]] && font="noto-cjk/$family/Variable/OTF/Noto${family}CJKjp-VF.otf"
    lightest=100; [[ $family == Serif ]] && lightest=200
    sheets=()
    for weight in $lightest 400 900; do
        "$hb_view" --draw --font-size=64 --font-extents=72,26,0 --margin=20 \
            --foreground=172936 --background=FCFAF6 --variations="wght=$weight" \
            "$font" $'東京都漢字骨鷹鑑響纜龜\nひらがなカタカナ漢字\n안녕하세요 훈민정음\nNoto CJK VARClaudia' -o "work/sheet-$weight.png"
        sheets+=("work/sheet-$weight.png")
    done
    magick "${sheets[@]}" -background '#FCFAF6' -append "$out/$family.png"
    rm "${sheets[@]}"
done
[[ -n "${ORIGINALS:-}" ]] || PYTHONPATH="${FONTTOOLS:-$HOME/fonttools}/Lib" python3 tools/figures.py fonts "$out"
