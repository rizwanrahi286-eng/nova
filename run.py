#!/usr/bin/env python3
"""Nova — entry point.

Usage:
    python run.py            launch the GUI (PyQt6)
    python run.py daily      run due daily jobs (morning brief 08:00,
                             evening summary 19:00, daily tasks runner)
    python run.py greet      print the first-run greeting + capabilities
    python run.py demo       end-to-end core demo (no key, no network)
    python run.py calibrate  first-run calibration experience (PyQt6)
                             [--demo = fake scan data, touches nothing]
                             [--check = print pending/done, no GUI]

The GUI needs PyQt6; the CLI commands work without it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "calibrate":
        if "--check" in args:
            from nova.calibration import calibration_pending
            print("calibration: pending" if calibration_pending()
                  else "calibration: done")
            return 0
        try:
            from nova.gui.calibration_window import run_calibration
        except ImportError as exc:
            print("Calibration needs PyQt6: pip install PyQt6")
            print(f"(import error: {exc})")
            return 2
        return run_calibration(demo="--demo" in args)
    if args and args[0] in ("check-update", "update"):
        from nova import updater
        info = updater.check_for_update()
        if info is None:
            print("Nova up to date hai (ya GitHub tak rasai nahi hui).")
            return 0
        print(updater.notify_text(info))
        if args[0] == "check-update":
            return 0
        answer = input("Update karun? settings/data mehfooz rahen ge "
                       "[y/N] ").strip().lower()
        if answer not in ("y", "yes", "haan"):
            print("Theek hai, update nahi kiya.")
            return 0
        result = updater.download_and_apply(info, updater.install_dir())
        print(f"Nova {result['version']} lag gaya "
              f"({len(result['applied'])} files). "
              "Nova restart karo naya version chalane ke liye.")
        return 0
    if args and args[0] in ("daily", "greet", "demo"):
        from nova.agent import main as agent_main
        return agent_main(args)
    try:
        from nova.gui.window import run_gui
    except ImportError as exc:
        print("The Nova GUI needs PyQt6: pip install PyQt6")
        print(f"(import error: {exc})")
        print("CLI still works: python run.py greet | daily | demo")
        return 2
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
