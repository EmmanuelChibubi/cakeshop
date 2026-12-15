from django.urls import path
from . import views as v
urlpatterns = [
    path("", v.home, name="home"), path("about/", v.about, name="about"), path("gallery/", v.gallery, name="gallery"),
    path("cake/<slug:slug>/", v.product, name="product"),
    path("design/", v.design, name="design"), path("inspo/", v.inspo, name="inspo"), path("cart/", v.cart, name="cart"),
    path("cart/add/", v.cart_add, name="cart_add"), path("cart/remove/<int:i>/", v.cart_remove, name="cart_remove"),
    path("cart/update/<int:i>/", v.cart_update, name="cart_update"),
    path("checkout/", v.checkout, name="checkout"),
    path("pay/lenco-webhook/", v.lenco_webhook, name="lenco_webhook"),
    path("pay/<str:number>/", v.pay, name="pay"),
    path("track/", v.track, name="track"),
    path("track/cancel/", v.cancel_order, name="cancel_order"),
    path("track/change/", v.change_order, name="change_order"),
    path("production/", v.production, name="production"),
]
