#!/bin/bash
# Build and check one font.  usage: build.sh Sans|Serif [first step: extract|label|parse|choose|build|check]
# Needs a clone of notofonts/noto-cjk in noto-cjk/, and FONTTOOLS and HARFBUZZ (with its build/) if not in the home folder.
set -e; F=$1; FROM=${2:-extract}; H=$(cd "$(dirname "$0")" && pwd); T=$H/tools; W=${WORKDIR:-$H/work}; mkdir -p "$W" "$H/fonts"
HB=${HARFBUZZ:-$HOME/harfbuzz}; export PYTHONPATH=${FONTTOOLS:-$HOME/fonttools}/Lib:$T OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 FLEXIBLAS_NUM_THREADS=1
src() { echo "$H/noto-cjk/$F/Variable/OTF/Noto${F}CJK$1-VF.otf"; }; DST=$H/fonts/Noto${F}CJKjp-VARClaudia-VF.otf
case $FROM in extract) python3 $T/extract.py $(src jp) $W/$F.pkl;&
label) python3 $T/labels.py $W/$F.pkl $W/$F.lab.pkl $(for r in jp kr sc tc hk; do src $r; done);&
parse) python3 $T/parse.py $W/$F.pkl $W/$F.lab.pkl $H/data/ids.txt $W/$F.nodes.pkl;&
choose) nice python3 $T/choose.py $W/$F.pkl $W/$F.nodes.pkl $W/$F.plan.pkl 2;&
build) python3 $T/build.py $(src jp) $W/$F.pkl $W/$F.plan.pkl $DST $W/$F.map;&
check) for x in compare shape; do [ $W/$x -nt $T/$x.cc ] || c++ -O2 -std=c++17 -I$HB/src $T/$x.cc -o $W/$x -L$HB/build/src -lharfbuzz -Wl,-rpath,$HB/build/src -lpthread; done
$W/compare $(src jp) $DST $W/$F.map $([ $F = Sans ] && echo 100 || echo 200) 400 650 900 || { echo "CHECK FAILED $F outlines"; exit 1; }
$W/shape $(src jp) $DST $W/$F.map 650 || { echo "CHECK FAILED $F shaping"; exit 1; };;
*) echo "unknown step $FROM"; exit 2;; esac
