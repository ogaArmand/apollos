from rest_framework.routers import DefaultRouter
# from .views import ObjetViewSet
from django.urls import path



router = DefaultRouter()
# router.register(r"objets", ObjetViewSet, basename="objet")
urlpatterns = router.urls

