"""Time drawing all glyphs with hb-draw-all.  usage: bench.py REPEATS FONT-FUNCS WGHT[,WGHT...] FONT.otf...
Runs the fonts in turn on one core (CORE, default 5) and reports the median and the fastest CPU time of each.  WGHT - is the default."""
import sys, os, resource, subprocess, statistics
n, funcs, weights, *fonts = sys.argv[1:]; hb = os.path.join(os.environ.get("HARFBUZZ", os.path.expanduser("~/harfbuzz")), "build/util/hb-draw-all")
def run(font, w):
    a = resource.getrusage(resource.RUSAGE_CHILDREN); subprocess.run(["taskset", "-c", os.environ.get("CORE", "5"), hb, font, funcs] + ([] if w == "-" else [w]), check=True); b = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (b.ru_utime - a.ru_utime + b.ru_stime - a.ru_stime) * 1000
for w in weights.split(","):
    T = {f: [] for f in fonts}
    for f in fonts: run(f, w)                       # warm the file cache
    for _ in range(int(n)):
        for f in fonts: T[f].append(run(f, w))
    for f in fonts: m = statistics.median(T[f]); print("%-10s wght %-4s median %7.1f ms  min %7.1f  %5.2fx  %s" % (funcs, w, m, min(T[f]), m / statistics.median(T[fonts[0]]), os.path.basename(f)), flush=True)
