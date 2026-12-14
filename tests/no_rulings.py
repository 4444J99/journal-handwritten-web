"""Run the holds as they work when the author has given no standing ruling.

release/facsimile/rulings.json releases every page. The hold machinery still applies when a ruling
is absent, and these helpers test it against the real repository records."""
from unittest import mock

import facsimile_gate


def patch():
    """A patcher (context manager or decorator) under which no standing ruling exists."""
    return mock.patch.object(facsimile_gate, "load_rulings", return_value={})


def start(case) -> None:
    """Apply the patch for the rest of a test case (call from setUp)."""
    p = patch()
    p.start()
    case.addCleanup(p.stop)
