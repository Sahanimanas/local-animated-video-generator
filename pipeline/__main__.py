"""The documentary pipeline from the command line (run it with the engine Python):

    python -m pipeline build    <project> [--quality preview|720p|1080p] [--jobs 2] [--no-narrate] [--only <segment>]
    python -m pipeline timeline <project> [--quality ...] [--estimate]     frames per segment, without rendering
    python -m pipeline plan     <project> [--quality ...]                  the jobs, and which are already rendered
    python -m pipeline tools                                               where Blender and FFmpeg were found
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import plan as P  # noqa: E402
from pipeline import tools  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "timeline", "plan"):
        s = sub.add_parser(name)
        s.add_argument("project", type=Path)
        s.add_argument("--quality", default="preview", choices=list(P.QUALITIES))
        if name == "build":
            s.add_argument("--jobs", type=int, default=2, help="CPU jobs at once (Manim, FFmpeg); Blender always runs alone")
            s.add_argument("--no-narrate", action="store_true", help="use the narration already on disk")
            s.add_argument("--only", help="render just the clip holding this segment, to output/")
        if name == "timeline":
            s.add_argument("--estimate", action="store_true", help="estimate segments that have no narration yet")
    sub.add_parser("tools")
    a = ap.parse_args(argv)

    if a.cmd == "tools":
        for name, fn, flag in (("blender", tools.blender, "--version"), ("ffmpeg", tools.ffmpeg, "-version"),
                               ("ffprobe", tools.ffprobe, "-version")):
            exe = fn()
            print(f"{name:8} {exe or 'NOT FOUND'}" + (f"  ({tools.version(exe, flag)})" if exe else ""))
        return 0

    from pipeline.build import BuildError, Builder  # noqa: E402  (imports the app's core modules)
    b = Builder(a.project, a.quality, getattr(a, "jobs", 2))
    try:
        if a.cmd == "build":
            b.build(narrate=not a.no_narrate, only=a.only)
            return 0
        script = b.project.load()
        tl = b.make_timeline(script, allow_estimate=getattr(a, "estimate", False))
        if a.cmd == "timeline":
            print(json.dumps(tl, indent=1))
            return 0
        cache = P.Cache(b.work / "clips")
        for job in P.jobs(script, tl, a.quality, b.project.folder):
            state = "rendered" if cache.fresh(job) else "to render"
            print(f"{job.id:24} {job.source:8} {job.frames:6} frames  {'+'.join(job.segments):40} {state}")
        return 0
    except KeyboardInterrupt:
        b.stop()
        print("Stopped.", file=sys.stderr)
        return 130
    except BuildError as e:
        print(f"LAVG-ERROR {e}", file=sys.stderr, flush=True)
        return 1
    except Exception as e:  # noqa: BLE001  (timeline errors and the like: one readable line)
        if type(e).__name__ in ("TimelineError", "FFmpegError", "FileNotFoundError", "SystemExit"):
            print(f"LAVG-ERROR {e}", file=sys.stderr, flush=True)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())
