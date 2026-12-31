from flask import Flask, Response, request
from admin import handler as admin_handler
from orders import handler as orders_handler
from products import handler as products_handler
app = Flask(__name__)

def _event(req):
    return {
        "httpMethod": req.method,
        "headers": dict(req.headers),
        "queryStringParameters": req.args.to_dict(),
        "body": req.get_data(as_text=True),
    }

def _to_response(result):
    return Response(
        result.get("body", ""),
        status=result.get("statusCode", 200),
        headers=result.get("headers", {}),
    )

@app.get("/")
def health():
    return {"status": "ok"}, 200

@app.get("/api/products")
def api_products():
    return _to_response(products_handler(_event(request), None))

@app.post("/api/orders")
def api_orders():
    return _to_response(orders_handler(_event(request), None))

@app.post("/api/admin")
def api_admin():
    return _to_response(admin_handler(_event(request), None))
