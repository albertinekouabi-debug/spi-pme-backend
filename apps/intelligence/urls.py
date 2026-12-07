from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views_actions as va
from .views import SuggestionViewSet

router = DefaultRouter()
router.register("suggestions", SuggestionViewSet, basename="suggestion")

urlpatterns = [
    path("intelligence/actions/outils", va.OutilsView.as_view(), name="ia-outils"),
    path("intelligence/actions/proposer", va.ProposerView.as_view(), name="ia-proposer"),
    path("intelligence/actions", va.ListeView.as_view(), name="ia-actions"),
    path("intelligence/actions/<uuid:pk>", va.DetailView.as_view(), name="ia-action"),
    path("intelligence/actions/<uuid:pk>/confirmer", va.ConfirmerView.as_view(), name="ia-confirmer"),
    path("intelligence/actions/<uuid:pk>/annuler", va.AnnulerView.as_view(), name="ia-annuler"),
] + router.urls
