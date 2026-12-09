def cart_count(request):
    return {"cart_count": sum(i["qty"] for i in request.session.get("cart", []))}
