import argparse
import signal
import sys

from . import __version__, config
from .actions import Dispatcher
from .daemon import Daemon
from .device import Touchpad
from .gestures import EdgeGestureEngine
from .passthrough import open_lock


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["doctor"]:
        from .doctor import main as doctor
        sys.exit(doctor(argv[1:]))
    if argv[:1] == ["setup"]:
        from .manage import main as setup
        sys.exit(setup(argv[1:]))

    ap = argparse.ArgumentParser(
        prog="touchpadplus", epilog="other commands:  touchpadplus doctor   check what works on this machine")
    ap.add_argument("--version", action="version", version=f"touchpadplus {__version__}")
    ap.add_argument("--device", help="evdev path, e.g. /dev/input/event5")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("--debug", action="store_true", help="print gestures instead of running actions")
    ap.add_argument("--no-lock", action="store_true", help="never grab the touchpad (cursor always moves)")
    ap.add_argument("--seek-test", type=int, metavar="SECONDS",
                    help="seek the playing media player by SECONDS (negative = back) and exit")
    args = ap.parse_args(argv)

    if args.seek_test is not None:
        from . import actions
        players = actions._playing_players()
        print(f"playing players: {players or 'none (start a video first)'}")
        if players:
            actions.seek(args.seek_test)
        return

    try:
        cfg, cfg_device = config.load(args.config)
    except (OSError, ValueError) as e:
        sys.exit(f"touchpadplus: cannot read the config ({e}). Fix it, or delete the file to start over.")
    try:
        pad = Touchpad(args.device or cfg_device)
    except (RuntimeError, OSError) as e:
        sys.exit(f"touchpadplus: {e}")
    print(f"touchpadplus: using {pad.name} ({pad.path})", file=sys.stderr, flush=True)

    trace = (lambda m: print(m, file=sys.stderr, flush=True)) if args.debug else None
    daemon = Daemon(
        EdgeGestureEngine(cfg, trace=trace),
        (pad.min_x, pad.max_x, pad.min_y, pad.max_y),
        dispatch=None if args.debug else Dispatcher(),
        lock_factory=None if args.no_lock else (lambda: open_lock(pad.fd)),
        cfg_path=args.config or config.DEFAULT_PATH,
    )
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # run the finally: below
    try:
        for ev in pad.events():
            daemon.handle(*ev)
    except KeyboardInterrupt:
        pass
    finally:
        daemon.close()  # releases the grab and removes the virtual pad


if __name__ == "__main__":
    main()
