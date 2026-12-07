from django.urls import path

from . import views

urlpatterns = [
    path("secteurs", views.MesSecteursView.as_view(), name="mes-secteurs"),
    path("profils-sectoriels", views.ProfilsSectorielsView.as_view(), name="profils-sectoriels"),
    path("secteurs/<int:pk>/configuration", views.ConfigurationSecteurView.as_view(), name="secteur-configuration"),
    path("secteurs/<int:pk>/cloturer", views.CloturerPeriodeView.as_view(), name="secteur-cloturer"),
    path("secteurs/<int:pk>/rouvrir-periode", views.RouvrirPeriodeView.as_view(), name="secteur-rouvrir-periode"),
]

