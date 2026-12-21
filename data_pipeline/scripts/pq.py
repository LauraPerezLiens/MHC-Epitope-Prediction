#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
pq.py — look inside a Parquet file or directory without loading it.

WHY THIS EXISTS
---------------
Data Wrangler (the VS Code extension) opens `.parquet`, but it does so by
reading the whole file into a pandas DataFrame. The tables of this pipeline run
to hundreds of millions of rows -- `augmented_w25/human/mhc-I/HLA-A` alone is
208,053,300 -- so that path is not usable for anything but the small ones.

DuckDB reads the footer instead: `COUNT(*)` and the schema come out of the
metadata in well under a second, whatever the size, and a `WHERE` only touches
the row groups it needs.

USE
---
    pq.py <path>                     schema, row count, first rows
    pq.py <path> -n 50               more rows
    pq.py <path> -c familia label    only these columns
    pq.py <path> -w "label = 1"      a filter
    pq.py <path> -q "SELECT familia, count(*) FROM t GROUP BY 1 ORDER BY 2 DESC"

<path> may be one file, a directory (every `*.parquet` under it, recursively) or
a glob. In `-q`, the table is called `t`.
"""

import argparse
import os
import sys

import duckdb


def _source(path: str) -> str:
    """The read_parquet() argument for a file, a directory or a glob."""
    if os.path.isdir(path):
        pattern = os.path.join(path, "**", "*.parquet")
    else:
        pattern = path
    quoted = pattern.replace("'", "''")
    return f"read_parquet('{quoted}', union_by_name = true)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("path", help="file, directory or glob")
    ap.add_argument("-n", "--rows", type=int, default=10, help="rows to show (default 10)")
    ap.add_argument("-c", "--columns", nargs="+", help="columns to show")
    ap.add_argument("-w", "--where", help="SQL filter")
    ap.add_argument("-q", "--query", help="full SQL; the table is called t")
    ap.add_argument("--width", type=int, default=28, help="max column width")
    args = ap.parse_args()

    src = _source(args.path)
    con = duckdb.connect()

    try:
        if args.query:
            sql = args.query.replace(" t ", f" {src} ").replace("FROM t", f"FROM {src}")
            print(con.sql(sql).df().to_string(index=False, max_colwidth=args.width))
            return 0

        print(con.sql(f"DESCRIBE SELECT * FROM {src}").df()[
            ["column_name", "column_type"]].to_string(index=False))
        n = con.sql(f"SELECT count(*) FROM {src}").fetchone()[0]
        print(f"\n{n:,} rows")

        cols = ", ".join(args.columns) if args.columns else "*"
        where = f" WHERE {args.where}" if args.where else ""
        if args.where:
            m = con.sql(f"SELECT count(*) FROM {src}{where}").fetchone()[0]
            print(f"{m:,} match the filter ({100 * m / n:.2f} %)" if n else "")
        print()
        print(con.sql(f"SELECT {cols} FROM {src}{where} LIMIT {args.rows}")
              .df().to_string(index=False, max_colwidth=args.width))
    except duckdb.Error as exc:
        print(f"pq.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
