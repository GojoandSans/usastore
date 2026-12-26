import json
import os
import urllib.request

def run_sql(sql, args=None):
    url = os.environ["TURSO_URL"].replace("libsql://", "https://") + "/v2/pipeline"
    stmt = {"sql": sql}
    if args:
        stmt["args"] = [{"type": "text", "value": str(a)} for a in args]
    body = json.dumps({"requests": [{"type": "execute", "stmt": stmt}, {"type": "close"}]}).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Authorization": f"Bearer {os.environ['TURSO_TOKEN']}",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())["results"][0]["response"]["result"]

def handler(event, context):
    params = event.get("queryStringParameters") or {}
    include_oos = params.get("include_out_of_stock") == "true"
    sql = "SELECT id, name, price, stock FROM products WHERE active = 1"
    if not include_oos:
        sql += " AND stock > 0"
    result = run_sql(sql)
    cols = [c["name"] for c in result["cols"]]
    rows = [dict(zip(cols, [cell["value"] for cell in row])) for row in result["rows"]]
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(rows),
    }
