from django.urls import path
from . import views as v
urlpatterns = [
    path("", v.home, name="home"), path("about/", v.about, name="about"), path("gallery/", v.gallery, name="gallery"),
    path("cake/<slug:slug>/", v.product, name="product"),
    path("design/", v.design, name="design"), path("inspo/", v.inspo, name="inspo"), path("cart/", v.cart, name="cart"),
    path("cart/add/", v.cart_add, name="cart_add"), path("cart/remove/<int:i>/", v.cart_remove, name="cart_remove"),
    path("checkout/", v.checkout, name="checkout"),
    path("pay/callback/done/", v.callback, name="callback"), path("pay/webhook/", v.webhook, name="webhook"),
    path("pay/<str:number>/", v.pay, name="pay"),
    path("track/", v.track, name="track"),
]
