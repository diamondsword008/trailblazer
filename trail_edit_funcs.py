import re

import pymysql

import db_funcs
from trail_logic import TRAIL_KEYS

SCHEMA = "trailblazer"
_TABLES = ("TrailInfo", "Comments", "TrailSegments")
_SAFE_NAME = re.compile(r"^\w+$")


def _connect():
    return pymysql.connect(host=db_funcs.db_host, database=db_funcs.db_name,
                           user=db_funcs.db_user, password=db_funcs.db_pass)


def _s(value):
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "replace")
    return value


def enum_values(type_text):
    type_text = _s(type_text) or ""
    m = re.match(r"(?i)^enum\((.*)\)$", type_text.strip())
    if not m:
        return None
    return [v.replace("''", "'") for v in re.findall(r"'((?:[^']|'')*)'", m.group(1))]


def max_length(type_text):
    type_text = _s(type_text) or ""
    m = re.match(r"(?i)^(?:var)?char\((\d+)\)", type_text.strip())
    return int(m.group(1)) if m else None


def describe_table(table):
    if table not in _TABLES:
        raise ValueError("Unknown table: %r" % (table,))
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("SHOW COLUMNS FROM %s.%s;" % (SCHEMA, table))
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    return [{"field": _s(r[0]), "type": _s(r[1]), "null": _s(r[2]),
             "key": _s(r[3]), "default": _s(r[4]), "extra": _s(r[5])} for r in rows]


def get_trail_schema():
    columns = describe_table("TrailInfo")
    if len(columns) != len(TRAIL_KEYS):
        raise RuntimeError("TrailInfo has %d columns but Trailblazer expects %d."
                           % (len(columns), len(TRAIL_KEYS)))
    names = [c["field"] for c in columns]
    for n in names:
        if not _SAFE_NAME.match(n):
            raise RuntimeError("Unexpected column name %r" % (n,))
    enums, max_len = {}, {}
    for key, col in zip(TRAIL_KEYS, columns):
        e = enum_values(col["type"])
        if e:
            enums[key] = e
        n = max_length(col["type"])
        if n:
            max_len[key] = n
    return {"names": names,
            "auto_increment": "auto_increment" in (columns[0]["extra"] or "").lower(),
            "enums": enums,
            "max_len": max_len}


def get_comment_limits():
    limits = {}
    for col in describe_table("Comments"):
        n = max_length(col["type"])
        if n and col["field"] in ("name", "comment"):
            limits[col["field"]] = n
    return limits


def add_trail(values):
    schema = get_trail_schema()
    conn = _connect()
    try:
        cur = conn.cursor()
        columns = list(zip(TRAIL_KEYS, schema["names"]))
        params = []
        used = []
        new_id = None
        for key, col in columns:
            if key == "id":
                if schema["auto_increment"]:
                    continue
                cur.execute("SELECT COALESCE(MAX(`%s`), 0) + 1 FROM %s.TrailInfo;" % (col, SCHEMA))
                new_id = cur.fetchone()[0]
                params.append(new_id)
            else:
                params.append(values.get(key))
            used.append(col)
        sql = "INSERT INTO %s.TrailInfo (%s) VALUES (%s);" % (
            SCHEMA, ", ".join("`%s`" % c for c in used), ", ".join(["%s"] * len(used)))
        cur.execute(sql, params)
        if new_id is None:
            new_id = cur.lastrowid
        conn.commit()
        cur.close()
        return new_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_trail(trail_id, values):
    schema = get_trail_schema()
    id_col = schema["names"][0]
    pairs = [(col, values.get(key)) for key, col in zip(TRAIL_KEYS[1:], schema["names"][1:])]
    conn = _connect()
    try:
        cur = conn.cursor()
        sql = "UPDATE %s.TrailInfo SET %s WHERE `%s` = %%s;" % (
            SCHEMA, ", ".join("`%s` = %%s" % c for c, _ in pairs), id_col)
        cur.execute(sql, [v for _, v in pairs] + [trail_id])
        if cur.rowcount == 0:
            cur.execute("SELECT 1 FROM %s.TrailInfo WHERE `%s` = %%s;" % (SCHEMA, id_col), [trail_id])
            if cur.fetchone() is None:
                conn.rollback()
                raise LookupError("That location no longer exists.")
        conn.commit()
        cur.close()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delete_trail(trail_id):
    schema = get_trail_schema()
    id_col = schema["names"][0]
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM %s.Comments WHERE trail_id = %%s;" % SCHEMA, [trail_id])
        cur.execute("DELETE FROM %s.TrailSegments WHERE trail_id = %%s;" % SCHEMA, [trail_id])
        cur.execute("DELETE FROM %s.TrailInfo WHERE `%s` = %%s;" % (SCHEMA, id_col), [trail_id])
        if cur.rowcount == 0:
            conn.rollback()
            raise LookupError("That location no longer exists.")
        conn.commit()
        cur.close()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def add_comment(trail_id, comment, name):
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO %s.Comments (trail_id, comment, name) VALUES (%%s, %%s, %%s);" % SCHEMA,
                    [trail_id, comment, name])
        conn.commit()
        cur.close()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
