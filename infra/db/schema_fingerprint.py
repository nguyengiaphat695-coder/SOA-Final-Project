"""Compare two PostgreSQL schemas through the system catalogs (P6-00).

    python infra/db/schema_fingerprint.py compare URL_A URL_B     # exit 0 = MATCH, 1 = DIFFERENT
    python infra/db/schema_fingerprint.py show URL                # JSON fingerprint

Covers schema `public`: tables, columns (order, type, NOT NULL, default, identity), constraints (PK, FK, UNIQUE,
CHECK, EXCLUDE), indexes, sequences, triggers, functions, views. Ignores the `alembic_version` table, ownership and
privileges. Expressions are normalised (casts, parentheses, whitespace) because PostgreSQL deparses an equivalent
CHECK differently after dump/restore, e.g. `= ANY ((ARRAY['a'::varchar])::text[])` vs `= ANY (ARRAY[('a'::varchar)::text])`.
"""
import json
import re
import sys

import psycopg

IGNORED_TABLES = {"alembic_version"}
CAST = re.compile(r"::(?:character varying|timestamp with time zone|timestamp without time zone|time with time zone|"
                  r"double precision|bit varying|[a-z_][a-z0-9_]*)(?:\(\d+(?:,\s*\d+)?\))?(?:\[\])?")


def norm(expr):
    if expr is None:
        return None
    return re.sub(r"[()\s\"]", "", CAST.sub("", expr))


def plain_url(url: str) -> str:
    for prefix in ("postgresql+psycopg://", "postgresql+asyncpg://", "postgresql+psycopg2://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix):]
    return url


def fingerprint(url: str) -> dict:
    with psycopg.connect(plain_url(url)) as conn:
        q = lambda sql: conn.execute(sql).fetchall()  # noqa: E731
        tables = sorted(r[0] for r in q("select tablename from pg_tables where schemaname = 'public'") if r[0] not in IGNORED_TABLES)
        cols = [(t, n, typ, nn, norm(d), ident, gen) for t, n, typ, nn, d, ident, gen in q("""
            select c.relname, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid),
                   a.attidentity, a.attgenerated
            from pg_attribute a join pg_class c on c.oid = a.attrelid join pg_namespace s on s.oid = c.relnamespace
            left join pg_attrdef d on d.adrelid = a.attrelid and d.adnum = a.attnum
            where s.nspname = 'public' and c.relkind in ('r', 'p') and a.attnum > 0 and not a.attisdropped
            order by c.relname, a.attnum""") if t not in IGNORED_TABLES]
        cons = sorted((t, n, k, norm(d)) for t, n, k, d in q("""
            select cl.relname, co.conname, co.contype, pg_get_constraintdef(co.oid)
            from pg_constraint co join pg_class cl on cl.oid = co.conrelid join pg_namespace s on s.oid = co.connamespace
            where s.nspname = 'public'""") if t not in IGNORED_TABLES)
        idx = sorted((t, n, norm(d)) for t, n, d in q("select tablename, indexname, indexdef from pg_indexes where schemaname = 'public'")
                     if t not in IGNORED_TABLES)
        seq = sorted(tuple(map(str, r)) for r in q("""
            select s.sequencename, s.data_type, s.start_value, s.increment_by, s.cycle,
                   coalesce((select d.refobjid::regclass::text || '.' || a.attname from pg_depend d
                             join pg_attribute a on a.attrelid = d.refobjid and a.attnum = d.refobjsubid
                             where d.objid = (quote_ident(s.schemaname) || '.' || quote_ident(s.sequencename))::regclass
                               and d.deptype in ('a', 'i') limit 1), '')
            from pg_sequences s where s.schemaname = 'public'"""))
        trg = sorted((t, n, norm(d)) for t, n, d in q("""
            select c.relname, t.tgname, pg_get_triggerdef(t.oid) from pg_trigger t join pg_class c on c.oid = t.tgrelid
            join pg_namespace s on s.oid = c.relnamespace where s.nspname = 'public' and not t.tgisinternal"""))
        fn = sorted((n, a, md5) for n, a, md5 in q("""
            select p.proname, pg_get_function_identity_arguments(p.oid), md5(p.prosrc)
            from pg_proc p join pg_namespace s on s.oid = p.pronamespace where s.nspname = 'public'"""))
        views = sorted((n, norm(d)) for n, d in q("select viewname, definition from pg_views where schemaname = 'public'"))
    return {"tables": tables, "columns": cols, "constraints": cons, "indexes": idx, "sequences": seq,
            "triggers": trg, "functions": fn, "views": views}


def compare(url_a: str, url_b: str) -> list:
    a, b = fingerprint(url_a), fingerprint(url_b)
    diffs = []
    for key in a:
        sa, sb = {json.dumps(x, default=str) for x in a[key]}, {json.dumps(x, default=str) for x in b[key]}
        diffs += [f"{key}: only in A: {x}" for x in sorted(sa - sb)]
        diffs += [f"{key}: only in B: {x}" for x in sorted(sb - sa)]
    if [c[:2] for c in a["columns"]] != [c[:2] for c in b["columns"]] and not diffs:
        diffs.append("columns: same set, different order")
    return diffs


def summary(fp: dict) -> str:
    return ", ".join(f"{k}={len(v)}" for k, v in fp.items())


def main(argv):
    if len(argv) == 3 and argv[0] == "compare":
        diffs = compare(argv[1], argv[2])
        if diffs:
            print("DIFFERENT")
            print("\n".join(diffs))
            return 1
        print("MATCH (" + summary(fingerprint(argv[1])) + ")")
        return 0
    if len(argv) == 2 and argv[0] == "show":
        print(json.dumps(fingerprint(argv[1]), indent=1, default=str))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
