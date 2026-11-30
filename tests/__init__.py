"""Makes tests/ a regular package, not a namespace package.

Why this file exists (JHW #198): the variorum enrichment stack adds
morphseg to requirements.txt, and the morphseg wheel ships its own
top-level ``tests`` package (test_integration.py,
test_morpheme_segmenter.py). With tests/ a namespace package, a venv
with morphseg installed resolves ``import tests`` to
site-packages/tests, so every ``tests.*`` dotted import in a subprocess
(the e2e witness suite and its inner ``python -m unittest`` runs) fails
with ``ModuleNotFoundError: No module named 'tests.test_...'``. As a
regular package, this directory wins by sys.path order (repo root comes
first), so the repo's tests can never be shadowed by an installed
package again. Do not delete this file.
"""
