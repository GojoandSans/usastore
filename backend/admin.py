import hmac
import json
import os
from db import DatabaseError, query, transaction

def _respond(status, payload):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }

def _int(body, key, default=None, minimum=None):
    value = body.get(key, default)
    value = int(value)
    if minimum is not None and value < minimum:
        raise ValueError(f"{key} must be at least {minimum}")
    return value

def handler(event, context):
    if event.get("httpMethod") != "POST":
        return _respond(405, {"error": "Use POST"})
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    supplied = headers.get("x-owner-key", "")
    expected = os.environ.get("OWNER_KEY", "")
    if not expected or not hmac.compare_digest(supplied.encode(), expected.encode()):
        return _respond(401, {"error": "Unauthorized"})
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _respond(400, {"error": "Body must be valid JSON"})
    action = body.get("action")
    try:
        if action == "add_product":
            name = str(body.get("name", "")).strip()
            if not name:
                return _respond(400, {"error": "name is required"})
            price = float(body.get("price"))
            if price < 0:
                return _respond(400, {"error": "price must be 0 or more"})
            stock = _int(body, "stock", 0, minimum=0)
            active = 1 if body.get("active", True) else 0
            results = transaction([(
                "INSERT INTO products (name, price, stock, active) VALUES (?, ?, ?, ?)",
                [name, price, stock, active],
            )])
            return _respond(201, {
                "message": "Product added",
                "product_id": results[0]["last_insert_id"],
            })
        if action == "restock":
            product_id = _int(body, "product_id", minimum=1)
            quantity = _int(body, "quantity", minimum=1)
            results = transaction([(
                "UPDATE products SET stock = stock + ? WHERE id = ?",
                [quantity, product_id],
            )])
            if results[0]["affected"] == 0:
                return _respond(404, {"error": "Product not found"})
            row = query(
                "SELECT id, name, stock, active FROM products WHERE id = ?",
                [product_id],
            )[0]
            return _respond(200, {"message": "Restocked", "product": row})
        if action in ("deactivate", "activate"):
            product_id = _int(body, "product_id", minimum=1)
            active = 0 if action == "deactivate" else 1
            results = transaction([(
                "UPDATE products SET active = ? WHERE id = ?",
                [active, product_id],
            )])
            if results[0]["affected"] == 0:
                return _respond(404, {"error": "Product not found"})
            return _respond(200, {"message": f"Product {action}d", "product_id": product_id})
        return _respond(400, {
            "error": "Unknown action",
            "allowed_actions": ["add_product", "restock", "deactivate", "activate"],
        })
    except (TypeError, ValueError) as e:
        return _respond(400, {"error": str(e)})
    except DatabaseError as e:
        return _respond(500, {"error": "Database error", "detail": str(e)})
