# Plan section sync

`docs/plan.md` is the versioned project plan and `claude/plan.md` is the Project document a new
chat reads first. Their section lists are checked without comparing or rewriting any section body.

Run `python3 tools/plan_sync.py` to list headings found in only one plan. Run
`python3 tools/plan_sync.py --check` to fail when a one-sided heading is not declared in
`tools/plan_sync_allow.json`. Each allow-list entry names the exact Markdown heading, including
its level, and gives the reason that the section intentionally remains in only that file. Add an
entry only for intentional drift; otherwise reconcile the plans without rewording the author's
statements. `python3 tools/check.py` runs the check automatically.
