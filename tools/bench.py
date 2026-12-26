"""Time to draw the glyphs of the original font.  usage: bench.py REPEATS FONT-FUNCS WGHT[,WGHT...] FONT[:MAP]...
Runs work/draw (see draw.cc) for the fonts in turn on one core (CORE, default 5) and reports the median of the processor times.  MAP is written by build.py;
without it, all glyphs of a font are drawn, which is right for the original."""
import sys, os, subprocess, statistics
n, funcs, weights, *fonts = sys.argv[1:]; draw = os.environ.get("DRAW", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../work/draw"))
for w in weights.split(","):
    T = {f: [] for f in fonts}
    for _ in range(int(n)):
        for f in fonts: T[f].append(float(subprocess.run(["taskset", "-c", os.environ.get("CORE", "5"), draw, funcs, w, "1", *f.split(":")], check=True, capture_output=True, text=True).stdout))
    for f in fonts: m = statistics.median(T[f]); print("%-10s wght %-4s median %7.1f ms  min %7.1f  %5.2fx  %s" % (funcs, w, m, min(T[f]), m / statistics.median(T[fonts[0]]), os.path.basename(f.split(":")[0])), flush=True)
