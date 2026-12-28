#!/bin/bash
# Build and check one family, as OTF and TTF.
# usage: build.sh Sans|Serif [first step: extract|label|parse|choose|strokes|refit|assign|share|train|nest|build|check|renderers]
# Needs a clone of notofonts/noto-cjk in noto-cjk/, and FONTTOOLS and HARFBUZZ (with its build/) if not in the home folder.
# The last step needs a HarfBuzz with FreeType and Fontations.  Set FREETYPE to the folder of a libfreetype to use instead
# of the installed one.
set -e; F=$1; FROM=${2:-extract}; H=$(cd "$(dirname "$0")" && pwd); T=$H/tools; W=${WORKDIR:-$H/work}; mkdir -p "$W" "$H/fonts"
HB=${HARFBUZZ:-$HOME/harfbuzz}; export PYTHONPATH=${FONTTOOLS:-$HOME/fonttools}/Lib:$T OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 FLEXIBLAS_NUM_THREADS=1 CODER=$W/coder.so NEST=$W/nest.so TRAIN=$W/train.so
src() { echo "$H/noto-cjk/$F/Variable/OTF/Noto${F}CJK$1-VF.otf"; }; DST=$H/fonts/Noto${F}CJKjp-VARClaudia-VF; LIGHT=$([ $F = Sans ] && echo 100 || echo 200)
ok() { local what=$1; shift; "$@" || { echo "CHECK FAILED $F $what"; exit 1; }; }
both() { local bad=0; "$1" otf & local p=$!; ("$1" ttf) || bad=1; wait $p || bad=1; return $bad; }
lib() { [ $1 -nt $2 -a $1 -nt $T/coder.cc ] || { g++ -std=c++20 -O3 -march=native -ffast-math -fopenmp -shared -fPIC $2 -o $1.$F; mv $1.$F $1; }; }
coder() { lib $CODER $T/coder.cc; }
build() { python3 $T/build.py $(src jp) $W/$F.pkl $W/$F.plan.pkl $DST.$1 $W/$F.$1.map nest=$W/$F.nest.pkl; }
check() { ok "$1 outlines" $W/compare $(src jp) $DST.$1 $W/$F.$1.map $LIGHT 400 650 900; ok "$1 shaping" $W/shape $(src jp) $DST.$1 $W/$F.$1.map 650; }
# The other renderers must agree with HarfBuzz.  FreeType rounds to 1/64 of a unit.
render() { local r; for r in ft fontations; do echo "$1 through $r"
FUNCS=$r LIMIT=0.04 LD_LIBRARY_PATH=${FREETYPE:+$FREETYPE:}$LD_LIBRARY_PATH ok "$1 $r" $W/compare $DST.$1 $DST.$1 all $LIGHT 350 650 900; done; }
case $FROM in extract) python3 $T/extract.py $(src jp) $W/$F.pkl;&
label) python3 $T/labels.py $W/$F.pkl $W/$F.lab.pkl $(for r in jp kr sc tc hk; do src $r; done);&
parse) python3 $T/parse.py $W/$F.pkl $W/$F.lab.pkl $H/data/ids.txt $W/$F.nodes.pkl;&
choose) coder; nice python3 $T/choose.py $W/$F.pkl $W/$F.nodes.pkl $W/$F.choice.pkl 2;&
strokes) nice python3 $T/strokes.py $F $W/$F.pkl $W/$F.choice.pkl $H/data/stroke-classes.tsv $W/$F.strokes.pkl 2;&
refit) coder; nice python3 $T/refit.py $W/$F.pkl $W/$F.strokes.pkl $W/$F.refit.pkl;&
assign) coder; nice python3 $T/assign.py $W/$F.pkl $W/$F.nodes.pkl $W/$F.refit.pkl $W/$F.parts.pkl;&
share) coder; nice python3 $T/share.py $(src jp) $W/$F.pkl $W/$F.parts.pkl $W/$F.shared.pkl;&
train) coder; lib $TRAIN $T/train.cc; nice python3 $T/train.py $W/$F.pkl $W/$F.shared.pkl $W/$F.plan.pkl;&
nest) lib $NEST $T/nest.cc; OMP_NUM_THREADS=$(nproc) nice python3 $T/nest.py $(src jp) $W/$F.pkl $W/$F.lab.pkl $W/$F.plan.pkl $W/$F.nest.pkl;&
build) both build;&
check|renderers) for x in compare shape draw; do [ $W/$x -nt $T/$x.cc ] || { c++ -O2 -std=c++17 -I$HB/src $T/$x.cc -o $W/$x.$F -L$HB/build/src -lharfbuzz -Wl,-rpath,$HB/build/src -lpthread; mv $W/$x.$F $W/$x; }; done
[ $FROM = renderers ] || both check; both render;;
*) echo "unknown step $FROM"; exit 2;; esac
