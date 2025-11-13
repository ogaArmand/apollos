"""
URL configuration for eglise_adci project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin 
from django.urls import path, include
from gestion.views import *
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from gestion.views_auth import RegisterView, login_view, RememberLoginView_mobile, RememberLoginView # on crée ce fichier plus bas
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView


from django.urls import path, re_path
from django.views.generic import TemplateView
from django.http import HttpResponse
from django.contrib.staticfiles.storage import staticfiles_storage

from django.urls import re_path
from django.http import HttpResponse
from django.contrib.staticfiles.storage import staticfiles_storage
from api.views import LoginAPIView
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
# def service_worker(request):
#     # IMPORTANT: ouvrir via storage.open (OK même avec S3/Manifest)
#     with staticfiles_storage.open("service-worker.js") as f:
#         content = f.read()
#     resp = HttpResponse(content, content_type="application/javascript; charset=utf-8")
#     # éviter le cache agressif (sinon mise à jour SW compliquée)
#     resp["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
#     return resp
from django.urls import path
from api.views import CustomTokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView
from api.views import LogoutAndBlacklistRefreshTokenForUserView


urlpatterns = [
    path("admin/", admin.site.urls),

    path('login/', LoginAPIView.as_view(), name='api-login'),
    path('api/logout/', LogoutAndBlacklistRefreshTokenForUserView.as_view(), name='auth_logout'),
    # path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    # path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('api/token/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path("pwa/subscribe/", save_subscription, name="pwa_sub"),
    path("pwa/push-test/", send_test_push, name="pwa_push_test"),
    path("versement/", versement, name="versement"),
    path("pwa/offline/", TemplateView.as_view(template_name="pwa/offline.html")),


    # re_path(r"^service-worker\.js$", service_worker, name="service_worker"),
    # path("connexion/", auth_views.LoginView.as_view(template_name="auth/login.html"), name="login"),
    path("deconnexion/", auth_views.LogoutView.as_view(next_page="login"), name="logout"),
    # path("connexion/", RememberLoginView.as_view(), name="login"),
    path("connexion/", login_view, name="login"),
    path("connexion/mobile/", RememberLoginView_mobile.as_view(), name="login_mobile"),
    path("dashboard/", DashboardRouterView.as_view(), name="dashboard_router"),
    path('', tableau_de_bord_president, name='dashboard_president'),
    path("dashboard/assistant-local/", AssistantLocalDashboardView.as_view(), name="dashboard_assistant_local"),
    path("dashboard/protocole-local/", ProtocoleDashboardView.as_view(), name="dashboard_protocole_local"),
    path("dashboard/finance/", TBFinancierView.as_view(), name="dashboard_finance"),
    path("création-compte/", RegisterView.as_view(), name="register"),

    # Mot de passe oublié (password reset flow complet)
    path("mot-de-passe/oubli/", 
         auth_views.PasswordResetView.as_view(
             template_name="auth/password_reset.html",
             email_template_name="auth/password_reset_email.txt",
             subject_template_name="auth/password_reset_subject.txt",
             success_url="/mot-de-passe/envoye/"
         ),
         name="password_reset"),

    path("mot-de-passe/envoye/", 
         auth_views.PasswordResetDoneView.as_view(template_name="auth/password_reset_done.html"),
         name="password_reset_done"),

    path("mot-de-passe/reinitialiser/<uidb64>/<token>/",
         auth_views.PasswordResetConfirmView.as_view(
             template_name="auth/password_reset_confirm.html",
             success_url="/mot-de-passe/termine/"
         ),
         name="password_reset_confirm"),

    path("mot-de-passe/termine/",
         auth_views.PasswordResetCompleteView.as_view(template_name="auth/password_reset_complete.html"),
         name="password_reset_complete"),


    # path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    # path("api/auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    # path("api/", include("api.urls")),  # tes endpoints métier

    path("select2/", include("django_select2.urls")),
    path("carte-ci/", carte_ci, name="carte_ci"),
    path('jet/dashboard/', include('jet.dashboard.urls', namespace='jet-dashboard')),  # Jet Dashboard 3330776
    path('jet/', include('jet.urls', 'jet')),

    path('carte_eglises', carte_eglises, name='carte_eglises'),
    path("decoupage/", decoupage_page, name="decoupage_page"),
    path("decoupage/tree/", decoupage_tree, name="decoupage_tree"),
    path('get_localites/', get_localites, name='get_localites'),
    path('get-eglises-by-region/<int:region_id>/', get_eglises_by_region, name='get_eglises_by_region'),
    path('get_membre_info/', get_membre_info, name='get_membre_info'),
    path("grade_info/<int:grade_id>/", grade_info, name="grade_info"),
    path('membre/add/', membre_add, name='membre_add'),
    path('api/cultes-agregees/', cultes_agrégees_api, name='cultes_agrégees_api'),
    path('document/demande/<int:demande_id>/telecharger/', generer_document, name='document_demande_telecharger'),
    path("api/cultes-agregees/", api_cultes_agregees_local, name="api_cultes_agregees_local"),
    # Eglises locales
    path("egliselocale/", EgliseListView.as_view(), name="egliselocale_list"),
    path("egliselocale/add/", EgliseCreateView.as_view(), name="egliselocale_create"),
    path("egliselocale/<int:pk>/edit/", EgliseUpdateView.as_view(), name="egliselocale_update"),
    path("egliselocale/<int:pk>/delete/", delete_EgliseLocale, name="egliselocale_delete"),
    # Eglise nationale
    path("eglises/nationale/", EglisenationaleListView.as_view(), name="eglisenationale_list"),
    path("eglises/nationale/add/", EglisenationaleCreateView.as_view(), name="eglisenationale_create"),
    path("eglises/<int:pk>/nationale/edit/", EglisenationaleUpdateView.as_view(), name="eglisenationale_update"),
    path("eglises/<int:pk>/nationale/delete/", delete_Eglisenationale, name="eglisenationale_delete"),
    # Région
    path("region/", RegionListView.as_view(), name="region_list"),
    path("region/add/", RegionCreateView.as_view(), name="region_create"),
    path("region/<int:pk>/edit/", RegionUpdateView.as_view(), name="region_update"),
    path("region/<int:pk>/delete/", delete_Region, name="region_delete"),
    # Localite
    path("Localite/", LocaliteListView.as_view(), name="localite_list"),
    path("Localite/add/", LocaliteCreateView.as_view(), name="localite_create"),
    path("Localite/<int:pk>/edit/", LocaliteUpdateView.as_view(), name="localite_update"),
    path("Localite/<int:pk>/delete/", delete_Localite, name="localite_delete"),
    # Localisations
    path("Localisations/", LocalisationsListView.as_view(), name="localisations_list"),
    path("Localisations/add/", LocalisationsCreateView.as_view(), name="localisations_create"),
    path("Localisations/<int:pk>/edit/", LocalisationsUpdateView.as_view(), name="localisations_update"),
    path("Localisations/<int:pk>/delete/", delete_Localisations, name="localisations_delete"),
    # listeresponsabilite
    path("listeresponsabilite/", ListeresponsabiliteListView.as_view(), name="listeresponsabilite_list"),
    path("listeresponsabilite/add/", ListeresponsabiliteCreateView.as_view(), name="listeresponsabilite_create"),
    path("listeresponsabilite/<int:pk>/edit/", ListeresponsabiliteUpdateView.as_view(), name="listeresponsabilite_update"),
    path("listeresponsabilite/<int:pk>/delete/", delete_listeresponsabilite, name="listeresponsabilite_delete"),
    # # responsabilite
    # path('responsabilite/list/<int:membre_id>/', ResponsabiliteListView.as_view(), name='responsabilite_list'),
    # path('responsabilite/add/<int:membre_id>/', ResponsabiliteCreateView.as_view(), name='responsabilite_create'),
    # path('responsabilite/update/<int:pk>/<int:membre_id>/', ResponsabiliteUpdateView.as_view(), name='responsabilite_update'),
    # path("responsabilite/<int:pk>/delete/", delete_responsabilite, name="responsabilite_delete"),
    path(
        "membres/<int:membre_id>/responsabilites/",
        ResponsabiliteListView.as_view(),
        name="responsabilite_list",
    ),

    # Création (garde membre_id dans l’URL)
    path(
        "membres/<int:membre_id>/responsabilites/ajouter/",
        ResponsabiliteCreateView.as_view(),
        name="responsabilite_create",
    ),

    # Modification – OPTION A (avec membre_id dans l’URL → plus simple)
    path(
        "membres/<int:membre_id>/responsabilites/<int:pk>/modifier/",
        ResponsabiliteUpdateView.as_view(),
        name="responsabilite_update",
    ),

    # Suppression (fonction basée)
    path(
        "responsabilites/<int:pk>/supprimer/",
        delete_responsabilite,
        name="responsabilite_delete",
    ),
    # Membre
    path('membre/add/', MembreCreateOrPasteurView.as_view(), name='membre_create'),
    path('membre/<int:pk>/followups/', MembreFollowupsView.as_view(), name='membre_followups'),
    # path('membre/<int:pk>/edit/', MembreWithOptionalIdentificationUpdateView.as_view(), name='membre_edit_with_ident'),
    path("membre/", MembreListView.as_view(), name="membre_list"),
    path("membre/add/mobile/", MembreCreateView.as_view(), name="membre_mobile_create"),
    path("membre/<int:pk>/edit/", MembreUpdateView.as_view(), name="membre_update"),
    path("membre/<int:pk>/delete/", delete_membre, name="membre_delete"),
    path("ajax/structures-membre/", get_structures_pour_membre, name="ajax_structures_membre"),

    # listedepartement
    path("listedepartement/", ListedepartementListView.as_view(), name="listedepartement_list"),
    path("listedepartement/add/", ListedepartementCreateView.as_view(), name="listedepartement_create"),
    path("listedepartement/<int:pk>/edit/", ListedepartementUpdateView.as_view(), name="listedepartement_update"),
    path("listedepartement/<int:pk>/delete/", delete_Listedepartement, name="listedepartement_delete"),
    
    # mesdepartements
    path("mesdepartements/", MesdepartementsListView.as_view(), name="mesdepartements_list"),
    path("mesdepartements/add/", MesdepartementsCreateView.as_view(), name="mesdepartements_create"),
    path("mesdepartements/<int:pk>/edit/", MesdepartementsUpdateView.as_view(), name="mesdepartements_update"),
    path("mesdepartements/<int:pk>/delete/", delete_Mesdepartements, name="mesdepartements_delete"),
    # mespostes
    path("mespostes/", MespostesListView.as_view(), name="mespostes_list"),
    path("mespostes/add/", MespostesCreateView.as_view(), name="mespostes_create"),
    path("mespostes/<int:pk>/edit/", MespostesUpdateView.as_view(), name="mespostes_update"),
    path("mespostes/<int:pk>/delete/", delete_mespostes, name="mespostes_delete"),
    # culte
    path("culte/", CulteListView.as_view(), name="culte_list"),
    path("culte/add/", CulteCreateView.as_view(), name="culte_create"),
    path("culte/<int:pk>/edit/", CulteUpdateView.as_view(), name="culte_update"),
    path("culte/<int:pk>/delete/", delete_Culte, name="culte_delete"),
    # affectation
    path("affectation/", AffectationListView.as_view(), name="affectation_list"),
    path("affectation/add/", AffectationCreateView.as_view(), name="affectation_create"),
    path("affectation/<int:pk>/add/", AffectationCreate_profilView.as_view(), name="affectation_profile_create"),
    path("affectation/<int:pk>/edit/", AffectationUpdateView.as_view(), name="affectation_update"),
    path("affectation/<int:pk>/delete/", delete_affectation, name="affectation_delete"),

    # sanctions
    path("sanctions/", SanctionsListView.as_view(), name="sanctions_list"),
    path("sanctions/add/", SanctionsCreateView.as_view(), name="sanctions_create"),
    path("sanctions/<int:pk>/add/", SanctionsCreateView.as_view(), name="sanctions_profile_create"),
    path("sanctions/<int:pk>/edit/", SanctionsUpdateView.as_view(), name="sanctions_update"),
    path("sanctions/<int:pk>/delete/", delete_Sanctions, name="sanctions_delete"),
    # obseques
    path("obseques/", ObsequesListView.as_view(), name="obseques_list"),
    path("obseques/add/", ObsequesCreateView.as_view(), name="obseques_create"),
    path("obseques/<int:pk>/add/", ObsequesCreateView.as_view(), name="obseques_profile_create"),
    path("obseques/<int:pk>/edit/", ObsequesUpdateView.as_view(), name="obseques_update"),
    path("obseques/<int:pk>/delete/", delete_Obseques, name="obseques_delete"),

    # journal
    path("journal/", JournalListView.as_view(), name="journal_list"),
    path("journal/add/", JournalCreateView.as_view(), name="journal_create"),
    path("journal/<int:pk>/edit/", JournalUpdateView.as_view(), name="journal_update"),
    path("journal/<int:pk>/delete/", delete_journal, name="journal_delete"),
    # dime
    path("dime/", DimeListView.as_view(), name="dime_list"),
    path("dime/add/", DimeCreateView.as_view(), name="dime_create"),
    path("dime/<int:pk>/edit/", DimeUpdateView.as_view(), name="dime_update"),
    path("dime/<int:pk>/delete/", delete_dime, name="dime_delete"),
    path("ajax/load-pasteurs/", load_pasteurs, name="ajax_load_pasteurs"),
    # identificationpasteur

    path("listpasteur/", PasteurListView.as_view(), name="pasteur_list"),
    path("identificationpasteur/", IdentificationPasteurListView.as_view(), name="identificationpasteur_list"),
    path("identificationpasteur/add/", IdentificationPasteurCreateView.as_view(), name="identificationpasteur_create"),
    path("identificationpasteur/<int:pk>/edit/", IdentificationPasteurUpdateView.as_view(), name="identificationpasteur_update"),
    path("profilepasteur/<int:pk>/profil/", profilepasteur, name="profilepasteur_list"),
    path("identificationpasteur/<int:pk>/delete/", delete_identificationpasteur, name="identificationpasteur_delete"),

    # Identificationprestagiaire
    path("listprestagiaire/", PrestagiaireListView.as_view(), name="prestagiaire_list"),
    path("identificationprestagiaire/", IdentificationprestagiaireListView.as_view(), name="identificationprestagiaire_list"),
    path("identificationprestagiaire/add/", IdentificationprestagiaireCreateView.as_view(), name="identificationprestagiaire_create"),
    path("identificationprestagiaire/<int:membre_id>/fiche/", IdentificationprestagiaireeditView.as_view(), name="identificationprestagiaire_fichecreate"),
    path("identificationprestagiaire/<int:pk>/edit/", IdentificationprestagiaireUpdateView.as_view(), name="identificationprestagiaire_update"),
    path("identificationprestagiaire/<int:pk>/delete/", delete_identificationprestagiaire, name="identificationprestagiaire_delete"),
    
    # Identificationmissionnaire
    path("listmissionnaire/", MissionnaireListView.as_view(), name="missionnaire_list"),
    path("identificationprestagiaire/", IdentificationprestagiaireListView.as_view(), name="identificationprestagiaire_list"),
    path("identificationprestagiaire/add/", IdentificationprestagiaireCreateView.as_view(), name="identificationprestagiaire_create"),
    path("identificationprestagiaire/<int:membre_id>/fiche/", IdentificationprestagiaireeditView.as_view(), name="identificationprestagiaire_fichecreate"),
    path("identificationprestagiaire/<int:pk>/edit/", IdentificationprestagiaireUpdateView.as_view(), name="identificationprestagiaire_update"),
    path("identificationprestagiaire/<int:pk>/delete/", delete_identificationprestagiaire, name="identificationprestagiaire_delete"),
    # dossiermariage

    path('dossiermariage/list/<int:membre_id>/', DossierMariageListView.as_view(), name='dossiermariage_list'),
    path('dossiermariage/add/<int:membre_id>/', DossierMariageCreateView.as_view(), name='dossiermariage_create'),
    path('dossiermariage/update/<int:pk>/<int:membre_id>/', DossierMariageUpdateView.as_view(), name='dossiermariage_update'),
    path("dossiermariage/<int:pk>/delete/", delete_DossierMariage, name="dossiermariage_delete"),
    # epousepasteur
    path("epousepasteur/", EpousepasteurListView.as_view(), name="epousepasteur_list"),
    path("epousepasteur/add/", EpousepasteurCreateView.as_view(), name="epousepasteur_create"),
    path("epousepasteur/<int:pk>/edit/", EpousepasteurUpdateView.as_view(), name="epousepasteur_update"),
    path("epousepasteur/<int:pk>/delete/", delete_epousepasteur, name="epousepasteur_delete"),
    # enfant
    path("enfant/", EnfantListView.as_view(), name="enfant_list"),
    path("enfant/add/", EnfantCreateView.as_view(), name="enfant_create"),
    path("enfant/<int:pk>/edit/", EnfantUpdateView.as_view(), name="enfant_update"),
    path("enfant/<int:pk>/delete/", delete_Enfant, name="enfant_delete"),
    # Ecodim
    path("ecodim/", EcodimListView.as_view(), name="ecodim_list"),
    path("ecodim/add/", EcodimCreateView.as_view(), name="ecodim_create"),
    path("ecodim/<int:pk>/edit/", EcodimUpdateView.as_view(), name="ecodim_update"),
    path("ecodim/<int:pk>/delete/", delete_Ecodim, name="ecodim_delete"),
    # document
    path("document/", DocumentListView.as_view(), name="document_list"),
    path("document/add/", DocumentCreateView.as_view(), name="document_create"),
    path("document/<int:pk>/edit/", DocumentUpdateView.as_view(), name="document_update"),
    path("document/<int:pk>/delete/", delete_Document, name="document_delete"),
    # documentdemande
    path("documentdemande/<int:pasteur_id>/list", DocumentDemandeListView.as_view(), name="documentdemande_list"),
    path("documentdemande/<int:pasteur_id>/add/", DocumentDemandeCreateView.as_view(), name="documentdemande_create"),
    path("documentdemande/<int:pasteur_id>/<int:pk>/edit/", DocumentDemandeUpdateView.as_view(), name="documentdemande_update"),
    path("documentdemande/<int:pk>/delete/", delete_DocumentDemande, name="documentdemande_delete"),
    path("document_info/<int:pk>/", document_info, name="document_info"),
    # grade
    path("grade/", GradeListView.as_view(), name="grade_list"),
    path("grade/add/", GradeCreateView.as_view(), name="grade_create"),
    path("grade/<int:pk>/edit/", GradeUpdateView.as_view(), name="grade_update"),
    path("grade/<int:pk>/delete/", delete_grade, name="grade_delete"),
    # institut
    path("institut/", InstitutListView.as_view(), name="institut_list"),
    path("institut/add/", InstitutCreateView.as_view(), name="institut_create"),
    path("institut/<int:pk>/edit/", InstitutUpdateView.as_view(), name="institut_update"),
    path("institut/<int:pk>/delete/", delete_institut, name="institut_delete"),
    path("espaceinstitut/<int:pk>/espace/", espaceinstitut, name="espaceinstitut_list"),
    # postes_institut
    path("postes_institut/", Postes_institutListView.as_view(), name="postes_institut_list"),
    path("postes_institut/add/", Postes_institutCreateView.as_view(), name="postes_institut_create"),
    path("postes_institut/<int:pk>/add/", Postes_institutCreateView.as_view(), name="postes_institut_espace_create"),
    path("postes_institut/<int:pk>/edit/", Postes_institutUpdateView.as_view(), name="postes_institut_update"),
    path("postes_institut/<int:pk>/delete/", delete_Postes_institut, name="postes_institut_delete"),
    # graduation
    path("graduation/", GraduationListView.as_view(), name="graduation_list"),
    path("graduation/add/", GraduationCreateView.as_view(), name="graduation_create"),
    path("graduation/<int:pasteur_id>/add/", GraduationCreateView.as_view(), name="graduation_profil_create"),
    path("graduation/<int:pk>/edit/", GraduationUpdateView.as_view(), name="graduation_update"),
    path("graduation/<int:pk>/delete/", delete_graduation, name="graduation_delete"),
    # stageecole
    path("stageecole/<int:pasteur_id>/list/", StageEcoleListView.as_view(), name="stageecole_list"),
    path("stageecole/add/", StageEcoleCreateView.as_view(), name="stageecole_create"),
    path("stageecole/<int:pasteur_id>/add/", StageEcoleCreateView.as_view(), name="stageecole_profile_create"),
    path("stageecole/<int:pk>/edit/", StageEcoleUpdateView.as_view(), name="stageecole_update"),
    path("stageecole/<int:pk>/delete/", delete_StageEcole, name="stageecole_delete"),
    # rapportstage
    path("rapportstage/<int:stageecole_id>/list/", RapportStageListView.as_view(), name="rapportstage_list"),
    path("rapportstage/<int:stageecole_id>/add/", RapportStageCreateView.as_view(), name="rapportstage_create"),
    path("rapportstage/<int:pk>/edit/", RapportStageUpdateView.as_view(), name="rapportstage_update"),
    path("rapportstage/<int:pk>/delete/", delete_RapportStage, name="rapportstage_delete"),
    path("stageecole/<int:stage_id>/rapport/", telecharger_rapport_stage, name="stageecole_rapport"),

    # rencontre
    path("rencontre/", RencontreListView.as_view(), name="rencontre_list"),
    path("rencontre/add/", RencontreCreateView.as_view(), name="rencontre_create"),
    path("rencontre/<int:pk>/edit/", RencontreUpdateView.as_view(), name="rencontre_update"),
    path("rencontre/<int:pk>/delete/", delete_rencontre, name="rencontre_delete"),
    # inscription
    path("inscription/", InscriptionListView.as_view(), name="inscription_list"),
    path("participant/", ParticipantListView.as_view(), name="participant_list"),
    #token
    path('inscription/<uuid:token>/', InscriptionDetailView.as_view(), name='inscription_detail'),
    path("inscription/add/", InscriptionCreateView.as_view(), name="inscription_create"),
    path("inscription/<int:pk>/edit/", InscriptionUpdateView.as_view(), name="inscription_update"),
    path("inscription/<int:pk>/delete/", delete_inscription, name="inscription_delete"),
    # paiement
    path("paiements/<str:ref>/en-attente/", paiement_en_attente, name="paiement_en_attente"),
    path("paiements/<str:ref>/status/", paiement_status_api, name="paiement_status_api"),
    path("webhooks/paiements/", PaiementWebhookView.as_view(), name="paiement_webhook"),

    # kit
    path("kit/", KitListView.as_view(), name="kit_list"),
    path("kit/add/", KitCreateView.as_view(), name="kit_create"),
    path("kit/<int:pk>/edit/", KitUpdateView.as_view(), name="kit_update"),
    path("kit/<int:pk>/delete/", delete_kit, name="kit_delete"),
    # kit_rencontre
    path('kit_rencontre/list/<int:rencontre_id>/', Kit_rencontreListView.as_view(), name='kit_rencontre_list'),
    path('kit_rencontre/add/<int:rencontre_id>/', Kit_rencontreCreateView.as_view(), name='kit_rencontre_create'),
    path('kit_rencontre/update/<int:pk>/<int:rencontre_id>/', Kit_rencontreUpdateView.as_view(), name='kit_rencontre_update'),
    path("kit_rencontre/<int:pk>/delete/", delete_kit_rencontre, name="kit_rencontre_delete"),
    # assurance
    path("assurance/", AssuranceListView.as_view(), name="assurance_list"),
    path("assurance/add/", AssuranceCreateView.as_view(), name="assurance_create"),
    path("assurance/<int:pk>/edit/", AssuranceUpdateView.as_view(), name="assurance_update"),
    path("assurance/<int:pk>/delete/", delete_assurance, name="assurance_delete"),
    # assure
    path("assure/", AssureListView.as_view(), name="assure_list"),
    path("assure/add/", AssureCreateView.as_view(), name="assure_create"),
    path("assure/<int:pk>/edit/", AssureUpdateView.as_view(), name="assure_update"),
    path("assure/<int:pk>/delete/", delete_assure, name="assure_delete"),
    # ayant_droit
    path('ayant_droit/list/<int:assure_id>/', Ayant_droitListView.as_view(), name='ayant_droit_list'),
    path('ayant_droit/add/<int:assure_id>/', Ayant_droitCreateView.as_view(), name='ayant_droit_create'),
    path('ayant_droit/update/<int:pk>/<int:assure_id>/', Ayant_droitUpdateView.as_view(), name='ayant_droit_update'),
    path("ayant_droit/<int:pk>/delete/", delete_ayant_droit, name="ayant_droit_delete"),
    # repartition_participation
    path("repartition_participation/", Repartition_participationListView.as_view(), name="repartition_participation_list"),
    path("repartition_participation/add/", Repartition_participationCreateView.as_view(), name="repartition_participation_create"),
    path("repartition_participation/<int:pk>/edit/", Repartition_participationUpdateView.as_view(), name="repartition_participation_update"),
    path("repartition_participation/<int:pk>/delete/", delete_repartition_participation, name="repartition_participation_delete"),
    # paiement_assure
    path("paiement_assure/", paiement_assureListView.as_view(), name="paiement_assure_list"),
    path("paiement_assure/add/", paiement_assureCreateView.as_view(), name="paiement_assure_create"),
    path("paiement_assure/<int:pk>/edit/", paiement_assureUpdateView.as_view(), name="paiement_assure_update"),
    path("paiement_assure/<int:pk>/delete/", delete_paiement_assure, name="paiement_assure_delete"),
    # cotisation
    path("cotisation/", CotisationListView.as_view(), name="cotisation_list"),
    path("cotisation/add/", CotisationCreateView.as_view(), name="cotisation_create"),
    path("cotisation/<int:pk>/edit/", CotisationUpdateView.as_view(), name="cotisation_update"),
    path("cotisation/<int:pk>/delete/", delete_Cotisation, name="cotisation_delete"),
    # amadci
    path("amadci/", AmadciListView.as_view(), name="amadci_list"),
    path("amadci/add/", AmadciCreateView.as_view(), name="amadci_create"),
    path("amadci/<int:pk>/edit/", AmadciUpdateView.as_view(), name="amadci_update"),
    path("amadci/<int:pk>/delete/", delete_Amadci, name="amadci_delete"),
    path("ajax/load-membres/", load_membres, name="ajax_load_membres"),
    # cnet
    path("cnet/", CnetListView.as_view(), name="cnet_list"),
    path("cnet/add/", CnetCreateView.as_view(), name="cnet_create"),
    path("cnet/<int:pk>/edit/", CnetUpdateView.as_view(), name="cnet_update"),
    path("cnet/<int:pk>/delete/", delete_Cnet, name="cnet_delete"),
    # projet
    path("projet/", ProjetListView.as_view(), name="projet_list"),
    path("projet/add/", ProjetCreateView.as_view(), name="projet_create"),
    path("projet/<int:pk>/edit/", ProjetUpdateView.as_view(), name="projet_update"),
    path("projet/<int:pk>/delete/", delete_Projet, name="projet_delete"),
    # repartition
    path("repartition/", RepartitionListView.as_view(), name="repartition_list"),
    path("repartition/add/", RepartitionCreateView.as_view(), name="repartition_create"),
    path("repartition/<int:pk>/edit/", RepartitionUpdateView.as_view(), name="repartition_update"),
    path("repartition/<int:pk>/delete/", delete_Repartition, name="repartition_delete"),
    path('repartition/cibles/', repartition_cibles, name='repartition_cibles'),
    path('projet/<int:pk>/type/', projet_type, name='projet_type'),

    # # versementProjet
    path("versementprojet/", VersementProjetListView.as_view(), name="versementprojet_list"),
    path("versementprojet/add/", VersementProjetCreateView.as_view(), name="versementprojet_create"),
    path("versementprojet/<int:pk>/edit/", VersementProjetUpdateView.as_view(), name="versementprojet_update"),
    path("versementprojet/<int:pk>/delete/", delete_VersementProjet, name="versementprojet_delete"),
    path("ajax/get_montant_repartition/", get_montant_repartition, name="get_montant_repartition"),
 

    # montantgrade
    path("montantgrade/", MontantgradeListView.as_view(), name="montantgrade_list"),
    path("montantgrade/add/", MontantgradeCreateView.as_view(), name="montantgrade_create"),
    path("montantgrade/<int:pk>/edit/", MontantgradeUpdateView.as_view(), name="montantgrade_update"),
    path("montantgrade/<int:pk>/delete/", delete_Montantgrade, name="montantgrade_delete"),
    path('ajax/montant_grade/', get_montant_grade, name='ajax_montant_grade'),
    # personnel_eeadci
    path("personnel_eeadci/", Personnel_eeadciListView.as_view(), name="personnel_eeadci_list"),
    path("personnel_eeadci/add/", Personnel_eeadciCreateView.as_view(), name="personnel_eeadci_create"),
    path("personnel_eeadci/<int:pk>/edit/", Personnel_eeadciUpdateView.as_view(), name="personnel_eeadci_update"),
    path("personnel_eeadci/<int:pk>/delete/", delete_Personnel_eeadci, name="personnel_eeadci_delete"),
    path('ajax/fonctions-par-service/', ajax_fonctions_par_service, name='ajax_fonctions_par_service'),
    path('ajax/lieux-de-travail/', lieux_de_travail_api, name='lieux_de_travail_api'),


    # service_eeadci
    path("service_eeadci/", Service_eeadciListView.as_view(), name="service_eeadci_list"),
    path("service_eeadci/add/", Service_eeadciCreateView.as_view(), name="service_eeadci_create"),
    path("service_eeadci/<int:pk>/edit/", Service_eeadciUpdateView.as_view(), name="service_eeadci_update"),
    path("service_eeadci/<int:pk>/delete/", delete_Service_eeadci, name="service_eeadci_delete"),

    # fonctionpersonnel
    path("fonctionpersonnel/", fonctionpersonnelListView.as_view(), name="fonctionpersonnel_list"),
    path("fonctionpersonnel/add/", fonctionpersonnelCreateView.as_view(), name="fonctionpersonnel_create"),
    path("fonctionpersonnel/<int:pk>/edit/", fonctionpersonnelUpdateView.as_view(), name="fonctionpersonnel_update"),
    path("fonctionpersonnel/<int:pk>/delete/", delete_fonctionpersonnel, name="fonctionpersonnel_delete"),

    # lieudetravail
    path("lieudetravail/", LieuDeTravailListView.as_view(), name="lieudetravail_list"),
    path("lieudetravail/add/", LieuDeTravailCreateView.as_view(), name="lieudetravail_create"),
    path("lieudetravail/<int:pk>/edit/", LieuDeTravailUpdateView.as_view(), name="lieudetravail_update"),
    path("lieudetravail/<int:pk>/delete/", delete_LieuDeTravail, name="lieudetravail_delete"),

    # motifmouvement
    path("motifmouvement/", MotifMouvementListView.as_view(), name="motifmouvement_list"),
    path("motifmouvement/add/", MotifMouvementCreateView.as_view(), name="motifmouvement_create"),
    path("motifmouvement/<int:pk>/edit/", MotifMouvementUpdateView.as_view(), name="motifmouvement_update"),
    path("motifmouvement/<int:pk>/delete/", delete_MotifMouvement, name="motifmouvement_delete"),

    # logementpasteur
    path("logementpasteur/", LogementPasteurListView.as_view(), name="logementpasteur_list"),
    path("logementpasteur/add/", LogementPasteurCreateView.as_view(), name="logementpasteur_create"),
    path("logementpasteur/<int:pk>/edit/", LogementPasteurUpdateView.as_view(), name="logementpasteur_update"),
    path("logementpasteur/<int:pk>/delete/", delete_LogementPasteur, name="logementpasteur_delete"),

    # detaillieudetravail
    path("detaillieudetravail/", DetailLieuDeTravailListView.as_view(), name="detaillieudetravail_list"),
    path("detaillieudetravail/add/", DetailLieuDeTravailCreateView.as_view(), name="detaillieudetravail_create"),
    path("detaillieudetravail/<int:pk>/edit/", DetailLieuDeTravailUpdateView.as_view(), name="detaillieudetravail_update"),
    path("detaillieudetravail/<int:pk>/delete/", delete_DetailLieuDeTravail, name="detaillieudetravail_delete"),

    # ville
    path("ville/", VilleListView.as_view(), name="ville_list"),
    path("ville/add/", VilleCreateView.as_view(), name="ville_create"),
    path("ville/<int:pk>/edit/", VilleUpdateView.as_view(), name="ville_update"),
    path("ville/<int:pk>/delete/", delete_Ville, name="ville_delete"),
 
 
    # eglisemissionnaire
    path("eglisemissionnaire/", EgliseMissionnaireListView.as_view(), name="eglisemissionnaire_list"),
    path("eglisemissionnaire/add/", EgliseMissionnaireCreateView.as_view(), name="eglisemissionnaire_create"),
    path("eglisemissionnaire/<int:pk>/edit/", EgliseMissionnaireUpdateView.as_view(), name="eglisemissionnaire_update"),
    path("eglisemissionnaire/<int:pk>/delete/", delete_EgliseMissionnaire, name="eglisemissionnaire_delete"),
 
    # patrimoine
    path("patrimoine/", PatrimoineListView.as_view(), name="patrimoine_list"),
    path("patrimoine/add/", PatrimoineCreateView.as_view(), name="patrimoine_create"),
    path("patrimoine/<int:pk>/edit/", PatrimoineUpdateView.as_view(), name="patrimoine_update"),
    path("patrimoine/<int:pk>/delete/", delete_Patrimoine, name="patrimoine_delete"),
    
    # typebien
    path("typebien/", TypeBienListView.as_view(), name="typebien_list"),
    path("typebien/add/", TypeBienCreateView.as_view(), name="typebien_create"),
    path("typebien/<int:pk>/edit/", TypeBienUpdateView.as_view(), name="typebien_update"),
    path("typebien/<int:pk>/delete/", delete_TypeBien, name="typebien_delete"),
    # ecole
    path("ecole/", EcoleListView.as_view(), name="ecole_list"),
    path("ecole/add/", EcoleCreateView.as_view(), name="ecole_create"),
    path("ecole/<int:pk>/edit/", EcoleUpdateView.as_view(), name="ecole_update"),
    path("ecole/<int:pk>/delete/", delete_Ecole, name="ecole_delete"),
    # niveauetude
    path("niveauetude/", NiveauEtudeListView.as_view(), name="niveauetude_list"),
    path("niveauetude/add/", NiveauEtudeCreateView.as_view(), name="niveauetude_create"),
    path("niveauetude/<int:pk>/edit/", NiveauEtudeUpdateView.as_view(), name="niveauetude_update"),
    path("niveauetude/<int:pk>/delete/", delete_NiveauEtude, name="niveauetude_delete"),
    # scolarite
    path("scolarite/", ScolariteListView.as_view(), name="scolarite_list"),
    path("scolarite/add/", ScolariteCreateView.as_view(), name="scolarite_create"),
    path("scolarite/<int:pk>/edit/", ScolariteUpdateView.as_view(), name="scolarite_update"),
    path("scolarite/<int:pk>/delete/", delete_Scolarite, name="scolarite_delete"),
    # cellule
    path("cellule/", CelluleListView.as_view(), name="cellule_list"),
    path("cellule/add/", CelluleCreateView.as_view(), name="cellule_create"),
    path("cellule/<int:pk>/edit/", CelluleUpdateView.as_view(), name="cellule_update"),
    path("cellule/<int:pk>/delete/", delete_Cellule, name="cellule_delete"),

    # membrecellule
    path("membrecellule/", MembreCelluleListView.as_view(), name="membrecellule_list"),
    path("membrecellule/add/", MembreCelluleCreateView.as_view(), name="membrecellule_create"),
    path("membrecellule/<int:pk>/edit/", MembreCelluleUpdateView.as_view(), name="membrecellule_update"),
    path("membrecellule/<int:pk>/delete/", delete_MembreCellule, name="membrecellule_delete"),
    # mouvementmembre
    # path("mouvementmembre/", MouvementMembreListView.as_view(), name="mouvementmembre_list"),
    # path("mouvementmembre/add/", MouvementMembreCreateView.as_view(), name="mouvementmembre_create"),
    # path("mouvementmembre/<int:pk>/edit/", MouvementMembreUpdateView.as_view(), name="mouvementmembre_update"),
    # path("mouvementmembre/<int:pk>/delete/", delete_MouvementMembre, name="mouvementmembre_delete"),
    path("mouvement/", MouvementListView.as_view(), name="mouvementmembre_list"),
    path("create/", MouvementCreateView.as_view(), name="mouvement_create"),
    path("<int:pk>/", MouvementDetailView.as_view(), name="mouvement_detail"),
    path("<int:pk>/emettre/", EmettreRecommandationView.as_view(), name="mouvement_emettre"),
    path("<int:pk>/accuser/", AccuserReceptionView.as_view(), name="mouvement_accuser"),
    path("<int:pk>/annuler/", AnnulerMouvementView.as_view(), name="mouvement_annuler"),
    path("<int:pk>/rejeter/", RejeterMouvementView.as_view(), name="mouvement_rejeter"),
    path("<int:pk>/demande-transfert/", DemanderTransfertView.as_view(), name="mouvement_demander_transfert"),
    path("<int:pk>/valider-demande/", ValiderDemandeTransfertView.as_view(), name="mouvement_valider_demande"),
    path("search/", MouvementSearchView.as_view(), name="mouvement_search"),
    
    # quote_part
    path("quote_part/", Quote_partListView.as_view(), name="quote_part_list"),
    path("quote_part/add/", Quote_partCreateView.as_view(), name="quote_part_create"),
    path("quote_part/<int:pk>/edit/", Quote_partUpdateView.as_view(), name="quote_part_update"),
    path("quote_part/<int:pk>/delete/", delete_Quote_part, name="quote_part_delete"),
    path('identificationpasteur/<int:pk>/grade-montant/', pasteur_grade_montant, name='pasteur_grade_montant'),

    path(
        "membres/situation/<slug:sit>/",
        MembreSituationListView.as_view(),
        name="membre_situation_list",
    ),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)