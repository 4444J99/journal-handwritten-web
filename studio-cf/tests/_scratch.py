"""Where the studio-cf Python tests write scratch files.

STUDIO_CF_SCRATCH wins. Otherwise the author's archive volume is used when it is actually mounted
(a directory of that name on another machine is not enough), else a directory under the system
temporary directory, so a clean container never writes to a machine path. Kept in step with
SCRATCH in helpers/wrangler.mjs.
"""
import os
import tempfile
from pathlib import Path

ARCHIVE_VOLUME = Path("/Volumes/Archive4T")
ARCHIVE_SCRATCH = ARCHIVE_VOLUME / "Temporary" / "versforms-work" / "studio-cf"


def default_scratch():
    if os.environ.get("STUDIO_CF_SCRATCH"):
        return Path(os.environ["STUDIO_CF_SCRATCH"])
    if os.path.ismount(ARCHIVE_VOLUME):
        return ARCHIVE_SCRATCH
    return Path(tempfile.gettempdir()) / "versforms-work" / "studio-cf"
