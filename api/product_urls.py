from django.urls import path

from . import products

urlpatterns = [
    path("categories/", products.categories, name="categories"),
    path("products/", products.products, name="products"),
    path("products/<slug:slug>/", products.product_detail, name="product"),
    path("products/<slug:slug>/archive/", products.archive, name="product-archive"),
    path("products/<slug:slug>/activities/<slug:kind>/", products.activity, name="product-activity"),
    path("products/<slug:slug>/updates/", products.updates, name="product-updates"),
    path("products/<slug:slug>/media/", products.upload, name="product-upload"),
    path("media/<int:pk>/", products.media, name="product-media"),
]
