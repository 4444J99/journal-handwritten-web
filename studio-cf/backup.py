#!/usr/bin/env python3
"""Studio backup: everything the author has entered, as one dated file, and its exact restore (stdlib only).

Two commands:

  export   Reads the Studio's documents and writes ONE file,
           versforms-studio-backup-YYYY-MM-DD.json, holding every collection the Studio keeps:
           line verifications and corrections (reviews), sort decisions (decisions, release,
           batches, rconfig), versions, notes, contributions, artifacts, publish records, parts
           and composites. Give exactly one source:

             --from-json FILE    the output of the download command
                                   wrangler d1 execute studio-documents-prod --remote --json \\
                                     --command "SELECT collection, id, data FROM vf_docs ORDER BY collection, id" > FILE
             --local PERSIST_DIR a local wrangler D1 persist directory (opened read-only)
             --dir EXPORT_DIR    a per-document export (COLLECTION/DOCID.json, as export_db.py writes)

           python3 studio-cf/backup.py export --from-json D1_DUMP.json --out-dir BACKUPS
           python3 studio-cf/backup.py export --dir exports/studio-db-2026-11-05 --out FILE.json

  restore  Checks a backup file and restores it exactly. A file from a different studio
           (another database identity) or a damaged file (cut short, edited, checksum wrong,
           a document the Studio would refuse) is refused with a message saying which, and
           nothing is written. Targets (one or more):

             --out DIR        the per-document export layout, byte for byte what export_db.py writes
             --sql-out FILE   the import SQL (import_export.py's statements); add --remote to print the
                              command for the database whose identity was checked; never executed here
             --local DIR      apply to the local wrangler D1 simulation persisted in DIR

           A database restore is exact: the SQL aborts, changing nothing, when the target holds any
           document the backup does not (restore into an empty database, or one holding only the
           backup's own documents).
             --check          verify only, write nothing

           python3 studio-cf/backup.py restore BACKUPS/versforms-studio-backup-2026-12-01.json --check
           python3 studio-cf/backup.py restore BACKUP.json --out RESTORED_EXPORT
           python3 studio-cf/backup.py restore BACKUP.json --sql-out restore.sql --remote

The file is deterministic: the same documents, identity and date give the same bytes. Documents
keep their stored key order; collections follow the Studio's order and documents are sorted by id.
The identity is the D1 database named in wrangler.toml (binding DB; --env preview selects the
preview database). Photos held in R2 are not documents and are not in the file. Nothing here
talks to Cloudflare, and no existing file or directory is ever overwritten.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import export_db  # noqa: E402
import import_export  # noqa: E402
from import_export import COLLECTIONS, IMMUTABLE_COLLECTIONS, NonStandardJSON, loads_strict, valid_revision  # noqa: E402

FORMAT = "versforms-studio-backup"
VERSION = 1
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
MAX_BACKUP_BYTES = 256 * 1024 * 1024
WRANGLER_TOML = HERE / "wrangler.toml"


class BackupError(Exception):
    """A refusal with a message meant for the author."""


def studio_identity(env=None, toml_path=WRANGLER_TOML):
    """The identity a backup belongs to: the studio's name and its D1 database (binding DB)."""
    try:
        import tomllib  # py>=3.11
        with open(toml_path, "rb") as f:
            conf = tomllib.load(f)
        section = conf if env is None else conf.get("env", {}).get(env)
        if section is None:
            raise BackupError(f"wrangler.toml has no environment {env!r}")
        dbs = [d for d in section.get("d1_databases", []) if d.get("binding") == "DB"]
        if len(dbs) != 1 or not dbs[0].get("database_id") or not dbs[0].get("database_name"):
            raise BackupError("wrangler.toml does not name exactly one D1 database bound as DB")
        return {"studio": conf["name"], "database": dbs[0]["database_name"], "databaseId": dbs[0]["database_id"]}
    except ModuleNotFoundError:
        # Offline, stdlib-only fallback for Python <3.11 (no tomllib/tomli on this Mac).
        raw = Path(toml_path).read_text(encoding="utf-8")
        m = re.search(r'(?m)^name\s*=\s*"([^"]+)"\s*$', raw)
        if not m:
            raise BackupError("wrangler.toml is missing a top-level `name = \"...\"`")
        studio = m.group(1)

        want = "d1_databases" if env is None else f"env.{env}.d1_databases"
        # Split into table blocks; collect keys of each [[want]] block independent of order.
        blocks, cur = [], None
        for line in raw.splitlines():
            h = re.match(r'^\s*(\[\[?)\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$', line)
            if h:
                cur = {} if (h.group(1) == "[[" and h.group(2) == want) else None
                if cur is not None:
                    blocks.append(cur)
                continue
            kv = re.match(r'^\s*(\w+)\s*=\s*"([^"]*)"', line)
            if kv and cur is not None:
                cur[kv.group(1)] = kv.group(2)
        dbs = [d for d in blocks if d.get("binding") == "DB"]
        if len(dbs) != 1 or not dbs[0].get("database_id") or not dbs[0].get("database_name"):
            raise BackupError("wrangler.toml does not name exactly one D1 database bound as DB")
        database_name, database_id = dbs[0]["database_name"], dbs[0]["database_id"]
        return {"studio": studio, "database": database_name, "databaseId": database_id}


def today_new_york():
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime
        return datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    except Exception:  # no time zone data on this machine
        return time.strftime("%Y-%m-%d", time.gmtime())


def _compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def checksum(identity, date, documents):
    """SHA-256 over the compact JSON of what the file asserts: identity, date and every document."""
    return hashlib.sha256(_compact([FORMAT, VERSION, identity, date, documents]).encode("utf-8")).hexdigest()


def ordered(docs):
    """Every collection in the Studio's order, documents sorted by id, document bodies untouched."""
    return {c: {i: docs.get(c, {})[i] for i in sorted(docs.get(c, {}))} for c in COLLECTIONS}


def build(docs, identity, date):
    if not DATE_RE.fullmatch(date or ""):
        raise BackupError("the date must look like 2026-12-01")
    documents = ordered(docs)
    return {
        "format": FORMAT,
        "version": VERSION,
        "date": date,
        "identity": identity,
        "counts": {c: len(documents[c]) for c in COLLECTIONS},
        "sha256": checksum(identity, date, documents),
        "documents": documents,
    }


def serialize(backup):
    return (json.dumps(backup, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def file_name(date):
    return f"{FORMAT}-{date}.json"


def _rows(documents):
    return [{"collection": c, "id": i, "data": d} for c in documents for i, d in documents[c].items()]


def read_backup(path, identity):
    """Parses and checks a backup file. Returns its documents {collection: {id: data}} or raises BackupError."""
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise BackupError(f"{p}: not a regular file")
    if p.stat().st_size > MAX_BACKUP_BYTES:
        raise BackupError(f"{p}: larger than {MAX_BACKUP_BYTES} bytes; this is not a Studio backup")
    raw = p.read_bytes()
    damaged = f"{p.name} is damaged"
    try:
        backup = loads_strict(raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise BackupError(f"{damaged}: it is not UTF-8 text. Nothing was restored.")
    except NonStandardJSON:
        raise BackupError(f"{damaged}: it contains NaN or Infinity, which a backup never holds. Nothing was restored.")
    except json.JSONDecodeError as e:
        raise BackupError(f"{damaged}: it is not complete JSON ({e.msg} at line {e.lineno}, column {e.colno}); "
                          "it was probably cut short or edited. Nothing was restored.")
    if not isinstance(backup, dict) or backup.get("format") != FORMAT:
        raise BackupError(f"{p.name} is not a Studio backup (no \"format\": \"{FORMAT}\"). Nothing was restored.")
    if backup.get("version") != VERSION:
        raise BackupError(f"{p.name} is a Studio backup of version {backup.get('version')!r}; this tool reads version {VERSION}. Nothing was restored.")
    theirs = backup.get("identity")
    if theirs != identity:
        if isinstance(theirs, dict):
            who = f"{theirs.get('studio')!r}, database {theirs.get('database')!r} ({theirs.get('databaseId')})"
        else:
            who = "no recorded identity"
        raise BackupError(f"{p.name} belongs to a different identity: {who}. This studio is {identity['studio']!r}, "
                          f"database {identity['database']!r} ({identity['databaseId']}). Nothing was restored.")
    date, documents, counts = backup.get("date"), backup.get("documents"), backup.get("counts")
    if not isinstance(date, str) or not DATE_RE.fullmatch(date):
        raise BackupError(f"{damaged}: its date is missing or malformed. Nothing was restored.")
    if not isinstance(documents, dict) or list(documents) != list(COLLECTIONS) or not all(isinstance(documents[c], dict) for c in COLLECTIONS):
        raise BackupError(f"{damaged}: its collections are missing, reordered or unknown. Nothing was restored.")
    try:
        expected = checksum(theirs, date, documents)
    except ValueError:
        raise BackupError(f"{damaged}: it holds a number JSON cannot represent. Nothing was restored.")
    if backup.get("sha256") != expected:
        raise BackupError(f"{damaged}: its contents do not match the checksum it was written with "
                          "(a document was changed, added or removed after export). Nothing was restored.")
    if counts != {c: len(documents[c]) for c in COLLECTIONS}:
        raise BackupError(f"{damaged}: its counts do not match its documents. Nothing was restored.")
    if set(backup) != {"format", "version", "date", "identity", "counts", "sha256", "documents"}:
        raise BackupError(f"{damaged}: it carries fields a backup does not have. Nothing was restored.")
    if not all(isinstance(d, dict) for c in COLLECTIONS for d in documents[c].values()):
        raise BackupError(f"{damaged}: a document is not a JSON object. Nothing was restored.")
    docs, rejects = validate_documents(documents)
    if rejects:
        raise BackupError(f"{damaged}: the Studio would refuse {len(rejects)} document(s): "
                          + "; ".join(str(r) for r in rejects[:5]) + (" ..." if len(rejects) > 5 else "") + ". Nothing was restored.")
    return docs, date


def validate_documents(documents):
    """The same checks export_db.py applies to a download, plus the revision envelope import_export.py requires."""
    docs, rejects = export_db.collect(_rows(documents))
    for c in IMMUTABLE_COLLECTIONS:
        for doc_id in sorted(docs[c]):
            if not valid_revision(c, doc_id, docs[c][doc_id]):
                rejects.append(import_export.Reject(f"{c}/{doc_id}", "invalid immutable revision envelope"))
                del docs[c][doc_id]
    return docs, rejects


def restore_sql(docs, now):
    """import_export.py's SQL for these documents, closed by one fixed-size check: after every backed-up
    document is written, vf_docs must hold exactly that many documents. Any document the backup lacks makes
    the count larger, and a deliberate NOT NULL violation (as build_sql's own preflights) aborts the whole
    transaction, so a restore never quietly becomes a merge. The statement stays a few hundred bytes however
    many documents the backup holds (D1 limits one statement to 100,000 bytes)."""
    sql = import_export.build_sql(docs, now)
    total = sum(len(docs[c]) for c in COLLECTIONS)
    guard = ("INSERT INTO vf_docs(collection,id,data,updated_at,rev) SELECT 'publish','restore-refused',NULL,'',0 "
             f"WHERE (SELECT count(*) FROM vf_docs) != {total};")
    sql = sql + "-- studio backup restore: refuse a target holding documents outside the backup\n" + guard + "\n"
    import_export.sqlguard.check(sql)
    return sql


def load_source(args):
    """Returns (docs, rejects), validated exactly as restore will validate them, so export never
    reports success for a file restore would refuse."""
    if args.from_json:
        p = Path(args.from_json)
        if not p.is_file():
            raise BackupError(f"not a file: {p}")
        docs, rejects = export_db.collect(export_db.rows_from_wrangler_json(p.read_text(encoding="utf-8")))
    elif args.local:
        docs, rejects = export_db.collect(export_db.rows_from_persist_dir(args.local))
    else:
        docs, rejects = import_export.scan(args.dir)
    docs, more = validate_documents(ordered(docs))
    return docs, rejects + more


def write_new(path, data):
    """Creates the file; never replaces one."""
    with open(path, "xb") as f:
        f.write(data)


def cmd_export(args):
    identity = studio_identity(args.env)
    docs, rejects = load_source(args)
    if rejects:
        for r in rejects:
            print(f"  REJECT {r}", file=sys.stderr)
        raise BackupError(f"{len(rejects)} document(s) could not be read; no backup was written")
    date = args.date or today_new_york()
    backup = build(docs, identity, date)
    data = serialize(backup)
    if len(data) > MAX_BACKUP_BYTES:
        raise BackupError(f"the backup would be {len(data)} bytes, over the {MAX_BACKUP_BYTES}-byte limit restore reads; "
                          "no backup was written. Keep the per-document export (export_db.py) for a database this large")
    if args.out:
        out = Path(args.out)
    else:
        folder = Path(args.out_dir)
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / file_name(date)
    try:
        write_new(out, data)
    except FileExistsError:
        raise BackupError(f"refusing to overwrite {out}")
    for c in COLLECTIONS:
        print(f"{c:<14} {backup['counts'][c]}")
    print(f"{'total':<14} {sum(backup['counts'].values())}")
    print(f"wrote {out} ({len(data)} bytes, sha256 {backup['sha256'][:16]})")
    return 0


def cmd_restore(args):
    identity = studio_identity(args.env)
    docs, date = read_backup(args.backup, identity)
    for c in COLLECTIONS:
        print(f"{c:<14} {len(docs[c])}")
    print(f"{'total':<14} {sum(len(docs[c]) for c in COLLECTIONS)}")
    print(f"{Path(args.backup).name}: intact, from {identity['database']} on {date}")
    if args.check:
        return 0
    if args.out and Path(args.out).exists():
        raise BackupError(f"refusing to write into {args.out}: it already exists (restore needs a new directory)")
    if args.sql_out and Path(args.sql_out).exists():
        raise BackupError(f"refusing to overwrite {args.sql_out}")
    if args.out:
        out = Path(args.out)
        export_db.write_export(docs, out, date)
        print(f"restored to {out}")
    if args.sql_out or args.local:
        now = args.now or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            sql = restore_sql(docs, now)
        except (import_export.sqlguard.SqlGuardError, ValueError) as e:
            raise BackupError(f"the restore SQL could not be built: {e}")
        if args.sql_out:
            write_new(args.sql_out, sql.encode("ascii"))
            print(f"wrote {args.sql_out} ({len(sql)} bytes)")
        if args.local:
            persist = Path(args.local).resolve()
            persist.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(suffix=".sql", prefix="studio-restore-", dir=persist.parent)
            os.close(fd)
            try:
                Path(name).write_text(sql, encoding="ascii")
                runner = SimpleNamespace(wrangler=args.wrangler, timeout=args.timeout)
                try:
                    import_export.run_local(runner, Path(name), persist)
                except SystemExit as e:
                    raise BackupError("the local database refused the restore; nothing was changed "
                                      "(it holds documents the backup does not, or a differing revision):\n" + str(e.code))
            finally:
                Path(name).unlink(missing_ok=True)
            print(f"restored into the local D1 simulation in {args.local}")
        if args.remote:
            env = f" --env {args.env}" if args.env else ""
            print("\nNOT executed. Restore needs a database holding no document the backup lacks "
                  "(the SQL aborts, changing nothing, otherwise). When the Access policy is confirmed, run:\n")
            print(f"  wrangler d1 execute {identity['database']} --remote{env} --cwd {HERE} --file={Path(args.sql_out).resolve()}\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    ex = sub.add_parser("export", help="write one dated backup file of every Studio document")
    src = ex.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-json", metavar="FILE", help="output of wrangler d1 execute --json on vf_docs")
    src.add_argument("--local", metavar="PERSIST_DIR", help="local wrangler D1 persist directory")
    src.add_argument("--dir", metavar="EXPORT_DIR", help="per-document export directory")
    dest = ex.add_mutually_exclusive_group(required=True)
    dest.add_argument("--out-dir", metavar="DIR", help="write DIR/versforms-studio-backup-DATE.json")
    dest.add_argument("--out", metavar="FILE", help="write exactly this file")
    ex.add_argument("--date", help="the backup's date (default: today, America/New_York)")
    ex.add_argument("--env", help="wrangler environment whose database identity to record (default: production)")

    rs = sub.add_parser("restore", help="check a backup file and restore it exactly")
    rs.add_argument("backup")
    rs.add_argument("--check", action="store_true", help="verify only; write nothing")
    rs.add_argument("--out", metavar="DIR", help="restore as a per-document export in this new directory")
    rs.add_argument("--sql-out", metavar="FILE", help="write the import SQL (import_export.py)")
    rs.add_argument("--local", metavar="PERSIST_DIR", help="apply to the local wrangler D1 simulation")
    rs.add_argument("--remote", action="store_true", help="with --sql-out: print the command for the real database; never run")
    rs.add_argument("--now", help="updated_at for the SQL (default: current UTC time)")
    rs.add_argument("--wrangler", help="path to wrangler")
    rs.add_argument("--timeout", type=int, default=120, help="seconds to wait for wrangler --local")
    rs.add_argument("--env", help="wrangler environment whose database identity to expect (default: production)")

    args = ap.parse_args(argv)
    if args.command == "restore":
        if not (args.check or args.out or args.sql_out or args.local):
            ap.error("nothing to do: give --check, --out DIR, --sql-out FILE or --local PERSIST_DIR")
        if args.remote and not args.sql_out:
            ap.error("--remote needs --sql-out")
        if args.local and args.env:
            ap.error("--local restores into the local simulation of the production binding; it takes no --env")
    try:
        return cmd_export(args) if args.command == "export" else cmd_restore(args)
    except BackupError as e:
        print(f"backup: {e}", file=sys.stderr)
        return 1
    except SystemExit as e:  # export_db / import_export report bad inputs this way
        if isinstance(e.code, str):
            print(f"backup: {e.code}", file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())
