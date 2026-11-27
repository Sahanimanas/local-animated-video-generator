"""End to end through the app's own code: create a project from the sample, narrate it with Kokoro
(af_heart), render the 480p preview, and check the mp4 (video and audio streams, plays in the app).

    .venv-app\\Scripts\\python tests\\e2e.py            (or pythonw, as run.bat starts the app)

The engine Python comes from the app's settings logic (LAVG_ENGINE_PYTHON, .engine-python or
.venv-engine). Writes tests/_work/e2e-report.json and prints it.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
WORK = ROOT / "tests" / "_work"
WORK.mkdir(parents=True, exist_ok=True)
os.environ["LAVG_SETTINGS"] = str(WORK / "e2e-settings.ini")
(WORK / "e2e-settings.ini").unlink(missing_ok=True)

from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtMultimedia import QMediaPlayer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

REPORT = WORK / "e2e-report.json"
PROBE = r"""
import av, json, sys, numpy as np
c = av.open(sys.argv[1])
out = {"streams": [{"type": s.type, "codec": s.codec_context.name} for s in c.streams],
       "duration_s": float(c.duration) / 1e6 if c.duration else None}
v = c.streams.video[0]
out["size"] = [v.codec_context.width, v.codec_context.height]
out["fps"] = float(v.average_rate) if v.average_rate else None
c.close()
c = av.open(sys.argv[1]); out["video_frames"] = sum(1 for _ in c.decode(video=0)); c.close()
c = av.open(sys.argv[1]); peak = 0.0; n = 0
for f in c.decode(audio=0):
    a = f.to_ndarray(); n += 1; peak = max(peak, float(np.abs(a).max()))
out["audio_frames"], out["audio_peak"] = n, peak
print(json.dumps(out))
"""


def pump(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_job(win, timeout_s):
    end = time.monotonic() + timeout_s
    pump(300)
    while win.gen.busy and time.monotonic() < end:
        pump(200)
    return not win.gen.busy


def main() -> int:
    app = QApplication(sys.argv)
    from app.ui.state import AppState
    from app.ui.theme import theme
    state = AppState()
    theme.install(app, "light")
    from app.ui.main_window import MainWindow

    report = {"ok": False, "steps": []}
    folder = WORK / "e2e" / "the-pythagorean-theorem"
    shutil.rmtree(folder.parent, ignore_errors=True)
    win = MainWindow(state, interactive=False)
    win.setAttribute(Qt.WA_DontShowOnScreen)  # the real Windows style, drawn off screen
    win.show()
    report["engine_python"] = state.settings.engine_python
    done = {}
    win.gen.done.connect(lambda kind, ok, failure, result: done.update(
        {kind: {"ok": ok, "failure": failure and f"{failure.title}: {failure.hint}", "result": str(result) if result else None}}))

    def step(name, **kw):
        report["steps"].append({"step": name, **kw})
        print(name, kw, flush=True)

    # 1. a new project from the sample template, voice af_heart picked in the toolbar
    win.create_project(str(folder), "The Pythagorean theorem")
    win.voice.setCurrentIndex(win.voice.findData("bf_emma", Qt.UserRole))
    win.voice.setCurrentIndex(win.voice.findData("af_heart", Qt.UserRole))
    step("create", folder=str(folder), segments=len(state.segments), voice=state.script.get("voice"),
         workspace=win.stack.currentWidget() is win.split)

    # 2. the voice sample (right pane, Play)
    win.side.sample.setText("Hi, I'm Riya!")
    t = time.monotonic()
    win.side.play_sample.click()
    wait_job(win, 300)
    step("voice sample", took_s=round(time.monotonic() - t, 1), **done.get("preview", {}))

    # 3. Render > Narrate (saves the script, runs runner/narrate.py on the engine Python)
    t = time.monotonic()
    win.act["narrate"].trigger()
    wait_job(win, 1200)
    st = state.project.audio_dir
    step("narrate", took_s=round(time.monotonic() - t, 1), wavs=sorted(p.name for p in st.glob("*.wav")),
         side=win.side.narration.text(), **done.get("narrate", {}))
    if not done.get("narrate", {}).get("ok"):
        REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(win.output.log.toPlainText()[-3000:])
        return 1

    # 4. Render > Render Preview (F5)
    t = time.monotonic()
    win.act["preview"].trigger()
    wait_job(win, 3600)
    step("render 480p", took_s=round(time.monotonic() - t, 1), status=win.statusBar().currentMessage(),
         output_lines=win.output.log.blockCount(), **done.get("render", {}))
    out = Path(done.get("render", {}).get("result") or "")
    if not done.get("render", {}).get("ok") or not out.is_file():
        REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(win.output.log.toPlainText()[-3000:])
        return 1

    # 5. the file: streams, duration, every frame decodes, the audio is not silent
    probe = subprocess.run([state.settings.engine_python, "-c", PROBE, str(out)], capture_output=True, text=True)
    info = json.loads(probe.stdout) if probe.returncode == 0 else {"error": probe.stderr[-2000:]}
    step("probe", file=str(out), size_mb=round(out.stat().st_size / 1e6, 2), **info)

    # 6. it plays in the app's player (right pane)
    pv = win.side.player
    step("player lists it", current=pv.pick.currentData())
    pv.show_file(str(out))
    end = time.monotonic() + 20
    while time.monotonic() < end and (pv.player.mediaStatus() not in (QMediaPlayer.BufferedMedia, QMediaPlayer.EndOfMedia,
                                                                       QMediaPlayer.InvalidMedia) or pv.player.position() < 1500):
        pump(200)
    step("play in app", status=str(pv.player.mediaStatus()), duration_ms=pv.player.duration(), position_ms=pv.player.position(),
         has_video=pv.player.hasVideo(), has_audio=pv.player.hasAudio(), error=pv.player.errorString())
    plays = pv.player.duration() > 0 and pv.player.hasVideo() and pv.player.hasAudio() and not pv.player.errorString()
    pv.release()

    kinds = [s["type"] for s in info.get("streams", [])]
    report["ok"] = "video" in kinds and "audio" in kinds and (info.get("audio_peak") or 0) > 0.01 and plays
    report["video"] = str(out)
    report["duration_s"] = info.get("duration_s")
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("ok", "video", "duration_s")}, indent=2))
    state._set_dirty(False)
    win.close()
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
