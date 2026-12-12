import os
from pathlib import Path
import sys
import traceback

from syncshallot.app import main

if "--selftest" in sys.argv and os.environ.get("SYNCSHALLOT_TEST_LOG"):
    try:
        raise SystemExit(main())
    except Exception:
        Path(os.environ["SYNCSHALLOT_TEST_LOG"]).write_text(traceback.format_exc(), encoding="utf-8")
        raise SystemExit(1)

raise SystemExit(main())
