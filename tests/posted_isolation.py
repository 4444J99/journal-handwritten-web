"""Pin an empty posting log for tests written against one (journal-handwritten-web #253).

release/facsimile/posted.json is the author's real record: since page 1 went up on 2026-11-30 it
is no longer empty. Tests that build, queue or log packages against the repository were written
for an empty record; they call isolate() from setUpModule (and restore() from tearDownModule) so
that reading the repository's own posted.json gives the empty log, while a temporary root a test
writes keeps its own file. Tests of the real record read the file directly.
"""
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_patches: list = []


def _is_repo(root) -> bool:
    try:
        return Path(root).resolve() == ROOT
    except TypeError:
        return False


def isolate() -> None:
    import deposit
    import facsimile_post as fp
    import posting_log
    real_fp, real_log, real_dep = fp.posted_pages, posting_log.load_posted, deposit.released

    def posted_pages(root=fp.ROOT):
        return {} if _is_repo(root) else real_fp(root)

    def load_posted(root=posting_log.ROOT):
        return {"posted": {}, "packages": {}} if _is_repo(root) else real_log(root)

    def released(root):
        return {} if _is_repo(root) else real_dep(root)

    for target, name, new in ((fp, "posted_pages", posted_pages), (posting_log, "load_posted", load_posted),
                              (deposit, "released", released)):
        p = mock.patch.object(target, name, new)
        p.start()
        _patches.append(p)


def restore() -> None:
    while _patches:
        _patches.pop().stop()
