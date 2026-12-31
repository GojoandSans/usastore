import json
import os
import urllib.error
import urllib.request
class DatabaseError(Exception):
    pass

def _pipeline_url():
    url = os.environ["TURSO_URL"].strip()
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url.rstrip("/") + "/v2/pipeline"

def _arg(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}

def _stmt(sql, args=None):
    return {"sql": sql, "args": [_arg(a) for a in (args or [])]}

def _cell(cell):
    kind = cell.get("type")
    if kind == "null":
        return None
    if kind == "integer":
        return int(cell["value"])
    if kind == "float":
        return float(cell["value"])
    return cell.get("value")

def _post(requests):
    body = json.dumps({"requests": requests}).encode("utf-8")
    req = urllib.request.Request(
        _pipeline_url(),
        data=body,
        headers={
            "Authorization": f"Bearer {os.environ['TURSO_TOKEN']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise DatabaseError(f"Turso HTTP {e.code}: {e.read().decode('utf-8', 'replace')}")
    except urllib.error.URLError as e:
        raise DatabaseError(f"Turso unreachable: {e.reason}")

def _rows(result):
    cols = [c["name"] for c in result.get("cols", [])]
    return [dict(zip(cols, [_cell(c) for c in row])) for row in result.get("rows", [])]

def query(sql, args=None):
    """Run one read or single write and return rows as a list of dicts."""
    data = _post([
        {"type": "execute", "stmt": _stmt(sql, args)},
        {"type": "close"},
    ])
    first = data["results"][0]
    if first["type"] == "error":
        raise DatabaseError(first["error"]["message"])
    return _rows(first["response"]["result"])

def transaction(steps):
    """
    Run (sql, args) steps atomically: BEGIN IMMEDIATE, each step only if the
    previous one succeeded, then COMMIT. Any failure triggers ROLLBACK.
    Returns one dict per step with rows, affected, and last_insert_id.
    """
    batch = [{"stmt": _stmt("BEGIN IMMEDIATE")}]
    for i, (sql, args) in enumerate(steps, start=1):
        batch.append({
            "condition": {"type": "ok", "step": i - 1},
            "stmt": _stmt(sql, args),
        })
    commit_idx = len(batch)
    batch.append({
        "condition": {"type": "ok", "step": commit_idx - 1},
        "stmt": _stmt("COMMIT"),
    })
    batch.append({
        "condition": {"type": "not", "cond": {"type": "ok", "step": commit_idx}},
        "stmt": _stmt("ROLLBACK"),
    })
    data = _post([
        {"type": "batch", "batch": {"steps": batch}},
        {"type": "close"},
    ])
    first = data["results"][0]
    if first["type"] == "error":
        raise DatabaseError(first["error"]["message"])
    result = first["response"]["result"]
    for err in result.get("step_errors", []):
        if err:
            raise DatabaseError(err.get("message", "Transaction failed"))
    out = []
    for r in result["step_results"][1:len(steps) + 1]:
        out.append({
            "rows": _rows(r),
            "affected": r.get("affected_row_count", 0),
            "last_insert_id": int(r["last_insert_rowid"]) if r.get("last_insert_rowid") else None,
        })
    return out
