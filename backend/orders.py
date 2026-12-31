import json
from db import DatabaseError, query, transaction

def _respond(status, payload):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }

def handler(event, context):
    if event.get("httpMethod") != "POST":
        return _respond(405, {"error": "Use POST"})
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _respond(400, {"error": "Body must be valid JSON"})
    try:
        product_id = int(body.get("product_id"))
        quantity = int(body.get("quantity", 1))
    except (TypeError, ValueError):
        return _respond(400, {"error": "product_id and quantity must be integers"})
    if quantity < 1:
        return _respond(400, {"error": "quantity must be at least 1"})
    customer_name = str(body.get("customer_name") or "Guest").strip()[:100] or "Guest"
    try:
        rows = query(
            "SELECT id, name, price, stock, active FROM products WHERE id = ?",
            [product_id],
        )
        if not rows:
            return _respond(404, {"error": "Product not found"})
        product = rows[0]
        if not product["active"] or product["stock"] < quantity:
            return _respond(409, {
                "error": "Insufficient stock",
                "available": product["stock"] if product["active"] else 0,
            })
        total = round(product["price"] * quantity, 2)
        results = transaction([
            (
                """INSERT INTO orders (product_id, quantity, total, customer_name, status, created_at)
                   SELECT id, ?, ?, ?, 'placed', CURRENT_TIMESTAMP
                   FROM products
                   WHERE id = ? AND active = 1AND stock >= ?""",
                [quantity, total, customer_name, product_id, quantity],
            ),
            (
                """UPDATE products
                   SET stock = stock - ?
                   WHERE id = ? AND active = 1 AND stock >= ?""",
                [quantity, product_id, quantity],
            ),
        ])
        if results[0]["affected"] == 0:
            return _respond(409, {"error": "Insufficient stock"})
        return _respond(201, {
            "order_id": results[0]["last_insert_id"],
            "product_id": product_id,
            "product_name": product["name"],
            "quantity": quantity,
            "total": total,
            "customer_name": customer_name,
            "status": "placed",
        })
    except DatabaseError as e:
        return _respond(500, {"error": "Database error", "detail": str(e)})
