from django.shortcuts import render, get_object_or_404, redirect, render
from .models import *
from .crud_mixins import *
from .forms import DynamicModelForm
from security.forms import VisibilityFormMixin
from django.db.models.functions import TruncMonth
from django.db.models import Sum, Count
import datetime
from django.utils import timezone
import matplotlib.pyplot as plt
from django import forms
import io
import base64
from django.db.models import Sum, Count, Q
from .models import Region, Pasteurs, EgliseLocale
import matplotlib
import folium
from folium.plugins import MarkerCluster
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
import qrcode
import base64
from io import BytesIO
from django.views.generic import ListView,DetailView
from django.views.generic.detail import SingleObjectMixin
from security.mixins import VisibilityMixin, ScopedPermissionRequiredMixin
import os
from django.conf import settings
from docx import Document as DocxDocument
from django.contrib.auth.decorators import login_required
from .utils.dates import last_sunday, next_sunday

matplotlib.use('Agg')  # ← ajoute ça ici



# views.py
import json
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from pywebpush import webpush, WebPushException
from django.conf import settings
from .models import PushSubscription


from django.http import HttpResponseForbidden
from functools import wraps
from gestion.utils.dashboard import get_dashboard_name, DASHBOARD_NAMES


def permission_denied_view(request, exception=None):
    """
    Vue qui remplace la page 403 par un message lisible.
    """
    context = {
        "message": "Vous n'avez pas les permissions nécessaires pour accéder à cette page."
    }
    return render(request, "403.html", context, status=403)



def require_dashboard(name_key):
    """
    Décorateur: autorise uniquement si get_dashboard_name(user) == DASHBOARD_NAMES[name_key]
    """
    def deco(view):
        @wraps(view)
        def _wrapped(request, *args, **kwargs):
            allowed = get_dashboard_name(request.user) == DASHBOARD_NAMES[name_key]
            return view(request, *args, **kwargs) if allowed else redirect('dashboard_router')
        return _wrapped
    return deco


@csrf_exempt
@login_required
def save_subscription(request):
    if request.method != "POST":
        return HttpResponseBadRequest("POST only")
    data = json.loads(request.body)
    sub = data.get("subscription")
    if not sub: return HttpResponseBadRequest("no subscription")
    obj, _ = PushSubscription.objects.update_or_create(
        endpoint=sub["endpoint"],
        defaults={
            "user": request.user,
            "p256dh": sub["keys"]["p256dh"],
            "auth": sub["keys"]["auth"],
        },
    )
    return JsonResponse({"ok": True})

@login_required
def send_test_push(request):
    payload = {"title": "Hello 👋", "body": "Test push", "data":{"url":"/"}}
    for s in PushSubscription.objects.filter(user=request.user):
        try:
            webpush(
                subscription_info={
                    "endpoint": s.endpoint,
                    "keys": {"p256dh": s.p256dh, "auth": s.auth},
                },
                data=json.dumps(payload),
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims=settings.VAPID_CLAIMS,
            )
        except WebPushException as e:
            print("Push error:", e)
    return JsonResponse({"sent": True})





def generate_bar_chart(labels, values, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(labels, values, color='skyblue')
    ax.set_title(title)
    ax.set_ylabel("Nombre")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha='right')

    buffer = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buffer, format='png')
    plt.close(fig)
    buffer.seek(0)
    image_png = buffer.getvalue()
    buffer.close()

    image_base64 = base64.b64encode(image_png)
    return image_base64.decode('utf-8')

def generate_line_chart(labels, values, title):
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(labels, values, marker='o', linestyle='-', color='green')
    ax.set_title(title)
    ax.set_ylabel("Nombre")
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha='right')

    buffer = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buffer, format='png')
    plt.close(fig)
    buffer.seek(0)
    image_png = buffer.getvalue()
    buffer.close()

    image_base64 = base64.b64encode(image_png)
    return image_base64.decode('utf-8')

def generate_pie_chart(labels, values, title):
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.pie(values, labels=labels, autopct='%1.1f%%', startangle=140)
    ax.set_title(title)

    buffer = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buffer, format='png')
    plt.close(fig)
    buffer.seek(0)
    image_png = buffer.getvalue()
    buffer.close()

    image_base64 = base64.b64encode(image_png)
    return image_base64.decode('utf-8')



@require_dashboard("president")
@login_required
def tableau_de_bord_president(request):
    regions = Region.objects.all()
    membre = Membre.objects.all()
    membres_data = regions.annotate(nb_membres=Sum('egliselocale__nombre_fidel'))

    eglise_ct = ContentType.objects.get_for_model(EgliseLocale)

    pasteurs_data = Region.objects.all().annotate(
        total_pasteurs=Count(
            'egliselocale',
            filter=Q(
                egliselocale__id__in=Membre.objects.filter(
                    content_type=eglise_ct,
                    status__libelle__iexact="Pasteur"
                ).values_list('object_id', flat=True)
            )
        )
    )


    labels = [r.nom for r in regions]
    data_membres = [r.nb_membres or 0 for r in membres_data]
    data_pasteurs = [r.total_pasteurs or 0 for r in pasteurs_data]

    membres_chart = generate_bar_chart(labels, data_membres, "Nombre de membres par région")
    pasteurs_chart = generate_bar_chart(labels, data_pasteurs, "Nombre de pasteurs par région")

        # ----- Culte du dimanche passé -----
    d_last = last_sunday(timezone.localdate())
    total_dimanche = (
        Culte.objects
        .filter(type="dimanche", date=d_last)
        .aggregate(total=Sum("nombre_participants"))
        .get("total") or 0
    )

    evol = (
        Culte.objects
        .annotate(mois=TruncMonth('date'))  # Remplace par un champ date réel si différent
        .values('mois')
        .annotate(total=Sum('nombre_participants'))
        .order_by('mois')
    )
    labels_mois = [e['mois'].strftime('%b %Y') for e in evol]
    data_mois = [e['total'] for e in evol]
    evolution_chart = generate_line_chart(labels_mois, data_mois, "Évolution du nombre de fidèles par mois")

    # 🥧 Camembert par région
    pie_chart = generate_pie_chart(labels, data_membres, "Répartition des fidèles par région")

    total_pasteurs = Membre.objects.filter(
        status__libelle__iexact="Pasteur"
    ).count()
    total_prestagiaire = Membre.objects.filter(
        status__libelle__iexact="Prestagiaire"
    ).count()
    total_missionnaire = Membre.objects.filter(
        status__libelle__iexact="Missionnaire"
    ).count()
    total_membres = EgliseLocale.objects.aggregate(total=Sum('nombre_fidel'))['total'] or 0
    nombre_fidele = Membre.objects.count()
    taux_enregistrement = 0
    if total_membres != 0:
        taux_enregistrement = nombre_fidele/total_membres

    total_hommes = Membre.objects.filter(civilite='monsieur', ecodim=False).count()
    total_femmes = Membre.objects.filter(civilite__in=['madame', 'mademoiselle'], ecodim=False).count()
    total_enfants = Membre.objects.filter(ecodim=True).count()

    total_maries = Membre.objects.filter(situationmatrimoniale='marié', ecodim=False).count()
    total_concubins = Membre.objects.filter(situationmatrimoniale='concubin', ecodim=False).count()
    total_fiance = Membre.objects.filter(situationmatrimoniale='fiancé', ecodim=False).count()
    total_celibataires = Membre.objects.filter(situationmatrimoniale='célibataire', ecodim=False).count()


    context = {
        'dimanche_date': d_last,
        'dimanche_next': next_sunday(d_last),
        'total_dimanche': total_dimanche,   # harmonisé avec ton template
        'membres_chart': membres_chart,
        'pasteurs_chart': pasteurs_chart,
        'evolution_chart': evolution_chart,
        'pie_chart': pie_chart,
        'total_maries': total_maries,
        'total_concubins': total_concubins,
        'total_fiance': total_fiance,
        'total_celibataires': total_celibataires,
        'total_membres': total_membres,
        'total_pasteurs': total_pasteurs,
        'total_prestagiaire': total_prestagiaire,
        'total_missionnaire': total_missionnaire,
        'total_eglises': EgliseLocale.objects.count(),
        'nombre_region': Region.objects.count(),
        'nombre_institut': Institut.objects.count(),
        'nombre_fidele': nombre_fidele,
        'taux_enregistrement': taux_enregistrement,
        'total_hommes': total_hommes,
        'total_femmes': total_femmes,
        'total_enfants': total_enfants,
    }

    return render(request, 'president/index.html', context)


# views.py
from django.http import Http404

# Slugs URL -> (valeur_en_base, libellé_affiché)
SITUATION_MAP = {
    "marie": ("marié", "Marié(e)"),
    "celibataire": ("célibataire", "Célibataire"),
    "fiance": ("fiancé", "Fiancé(e)"),
    "concubin": ("concubin", "Concubin(e)"),
}

class MembreSituationListView(ListView):
    template_name = "crud/situation_matrimoniale_list.html"     # ← ton template fourni
    context_object_name = "object_list"
    paginate_by = 12

    def _resolve_situation(self):
        sit_slug = self.kwargs.get("sit", "").lower().strip()
        if sit_slug not in SITUATION_MAP:
            raise Http404("Situation matrimoniale invalide")
        return sit_slug, SITUATION_MAP[sit_slug]

    def get_queryset(self):
        sit_slug, (db_value, _) = self._resolve_situation()
        q = self.request.GET.get("q", "").strip()

        qs = (Membre.objects
              .filter(situationmatrimoniale=db_value))

        # si besoin de filtrer hors écodim :
        # qs = qs.filter(ecodim=False)

        if q:
            qs = qs.filter(
                Q(nom__icontains=q) |
                Q(cible__nom__icontains=q) |
                Q(cible__region__nom__icontains=q)
            )

        return qs.order_by("nom")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        sit_slug, (db_value, label) = self._resolve_situation()

        # Variables attendues par ton template
        ctx.update({
            "model_name": f"Membres — {label}",
            "add_url_name": "membre_create",
            "change_url_name": "membre_update",
            "delete_url_name": "membre_delete",
            "responsabilite_url_name": "responsabilite_list",
            "is_responsabilite": False,
            "membre_id": None,

            # utiles si tu veux afficher des onglets de navigation
            "situation_slug": sit_slug,
            "situation_label": label,
            "situations_nav": [
                ("marie", "Marié(e)"),
                ("celibataire", "Célibataire"),
                ("fiance", "Fiancé(e)"),
                ("concubin", "Concubin(e)"),
            ],
        })
        return ctx


# views.py
from datetime import date
from dateutil.relativedelta import relativedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.db.models import Q, Count
from django.http import JsonResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView

# ---------- petits helpers robustes ----------
def get_user_eglise(user):
    membre = getattr(user, "membre", None)
    return getattr(membre, "scope_eglise", None) if membre else None

def is_child(m: Membre) -> bool:
    # enfant < 18 ans (si date_naissance connue)
    try:
        if m.date_naissance:
            return (date.today() - m.date_naissance) < relativedelta(years=18)
    except Exception:
        pass
    return False

def guess_gender(m: Membre) -> str:
    # Priorité à 'sexe' si présent, puis 'civilite'
    if hasattr(m, "sexe") and m.sexe:
        v = str(m.sexe).strip().lower()
        if v.startswith("m"): return "H"
        if v.startswith("f"): return "F"
    civ = getattr(m, "civilite", "") or ""
    civ = str(civ).lower()
    if civ in ("monsieur",): return "H"
    if civ in ("madame", "mademoiselle"): return "F"
    return "U"  # inconnu
# views.py
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from django.contrib import messages
from django.db.models import Sum
from django.utils import timezone
from django.urls import reverse

from gestion.utils.dates import last_sunday, next_sunday
from gestion.utils.mouvements import mouvements_par_role  # helper proposé précédemment
# from gestion.utils.visibility import filter_visible  # si besoin ailleurs

class AssistantLocalDashboardView(LoginRequiredMixin, TemplateView):
    template_name = "president/assistant_local.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        eglise = get_user_eglise(self.request.user)

        if not eglise:
            messages.warning(self.request, "Aucune église locale rattachée à votre compte.")
            ctx.update({
                "total_membres": 0,
                "nombre_fidele": 0,
                "total_pasteurs": 0,
                "total_prestagiaire": 0,
                "total_eglises": 0,
                "nombre_region": 0,
                "nombre_institut": 0,
                "total_missionnaire": 0,
                "total_hommes": 0,
                "total_femmes": 0,
                "total_enfants": 0,
                "culte_hommes": 0,
                "culte_femmes": 0,
                "culte_enfants": 0,
                "total_dimanche": 0,
                "dimanche_date": None,
                # Compteurs de mouvements (vides si pas d’église)
                "mv_src_en_attente": 0,
                "mv_src_accuse": 0,
                "mv_dest_en_attente": 0,
                "mv_dest_accuse": 0,
                "mv_url_src_en_attente": "",
                "mv_url_src_accuse": "",
                "mv_url_dest_en_attente": "",
                "mv_url_dest_accuse": "",
                "mv_latest_src_en_attente": [],
                "mv_latest_dest_en_attente": [],
            })
            return ctx

        # ----- Membres de l'église (scopés) -----
        membres_qs = Membre.objects.filter(scope_eglise=eglise)
        total_membres = eglise.nombre_fidel
        nombre_fidele = membres_qs.count()

        # Découpage H/F/Enfants (robuste)
        total_h, total_f, total_e = 0, 0, 0
        for m in membres_qs.only("date_naissance", "civilite"):
            if is_child(m):
                total_e += 1
            else:
                g = guess_gender(m)
                if g == "H": total_h += 1
                elif g == "F": total_f += 1

        # ----- Culte du dimanche passé -----
        d_last = last_sunday(timezone.localdate())
        total_dimanche = (
            Culte.objects
            .filter(eglise=eglise, type="dimanche", date=d_last)
            .aggregate(total=Sum("nombre_participants"))
            .get("total") or 0
        )

        # ⚠️ ne pas réassigner ctx = {...}, on UPDATE pour conserver ce qu’on a déjà mis
        ctx.update({
            "dimanche_date": d_last,
            "dimanche_next": next_sunday(d_last),
            "total_dimanche": total_dimanche,   # harmonisé avec ton template
        })

        # ----- Compteurs & listes des mouvements (émetteur/destinataire) -----
        # Restreints aux églises visibles pour l’utilisateur via mouvements_par_role()
        src_qs, dest_qs = mouvements_par_role(
            self.request.user,
            MouvementMembre=MouvementMembre,
            EgliseLocale=EgliseLocale,
        )

        S = MouvementMembre.Status
        mv_src_en_attente  = src_qs.filter(statut=S.EN_ATTENTE_ACCUSE).count()
        mv_src_accuse      = src_qs.filter(statut=S.ACCUSE_RECEPTION).count()
        mv_dest_en_attente = dest_qs.filter(statut=S.EN_ATTENTE_ACCUSE).count()
        mv_dest_accuse     = dest_qs.filter(statut=S.ACCUSE_RECEPTION).count()

        # Derniers éléments (pour mini-tableaux)
        latest_src_en_attente  = list(src_qs.filter(statut=S.EN_ATTENTE_ACCUSE ).select_related("membre","eglise_source","eglise_destination").order_by("-id")[:8])
        latest_dest_en_attente = list(dest_qs.filter(statut=S.EN_ATTENTE_ACCUSE).select_related("membre","eglise_source","eglise_destination").order_by("-id")[:8])

        # URLs vers la liste filtrée (ta MouvementListView)
        base_list = reverse("mouvementmembre_list")  # adapte si ton nom diffère
        ctx.update({
            "mv_src_en_attente": mv_src_en_attente,
            "mv_src_accuse": mv_src_accuse,
            "mv_dest_en_attente": mv_dest_en_attente,
            "mv_dest_accuse": mv_dest_accuse,
            "mv_url_src_en_attente":  f"{base_list}?role=src&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_src_accuse":      f"{base_list}?role=src&statut={S.ACCUSE_RECEPTION}",
            "mv_url_dest_en_attente": f"{base_list}?role=dest&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_dest_accuse":     f"{base_list}?role=dest&statut={S.ACCUSE_RECEPTION}",
            "mv_latest_src_en_attente": latest_src_en_attente,
            "mv_latest_dest_en_attente": latest_dest_en_attente,
        })

        # ----- Autres tuiles -----
        total_pasteurs      = membres_qs.filter(status__isnull=False, status__libelle__iexact="pasteur").count()
        total_prestagiaire  = membres_qs.filter(status__isnull=False, status__libelle__iexact="prestagiaire").count()
        total_missionnaire  = membres_qs.filter(status__isnull=False, status__libelle__iexact="missionnaire").count()
        total_eglises       = 1
        nombre_region       = 1 if getattr(eglise, "region_id", None) else 0
        nombre_institut     = 0

        ctx.update({
            "total_membres": total_membres,
            "nombre_fidele": nombre_fidele,
            "total_pasteurs": total_pasteurs,
            "total_prestagiaire": total_prestagiaire,
            "total_eglises": total_eglises,
            "nombre_region": nombre_region,
            "nombre_institut": nombre_institut,
            "total_missionnaire": total_missionnaire,
            "total_hommes": total_h,
            "total_femmes": total_f,
            "total_enfants": total_e,
            "culte_hommes": 0,
            "culte_femmes": 0,
            "culte_enfants": 0,
            "mv_src_en_attente": mv_src_en_attente,
            "mv_src_accuse": mv_src_accuse,
            "mv_dest_en_attente": mv_dest_en_attente,
            "mv_dest_accuse": mv_dest_accuse,
            "mv_url_src_en_attente":  f"{base_list}?role=src&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_src_accuse":      f"{base_list}?role=src&statut={S.ACCUSE_RECEPTION}",
            "mv_url_dest_en_attente": f"{base_list}?role=dest&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_dest_accuse":     f"{base_list}?role=dest&statut={S.ACCUSE_RECEPTION}",
            "mv_latest_src_en_attente": latest_src_en_attente,
            "mv_latest_dest_en_attente": latest_dest_en_attente,
        })
        return ctx
    

class ProtocoleDashboardView(LoginRequiredMixin, TemplateView):
    template_name = "president/assistant_local.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        eglise = get_user_eglise(self.request.user)

        if not eglise:
            messages.warning(self.request, "Aucune église locale rattachée à votre compte.")
            ctx.update({
                "total_membres": 0,
                "nombre_fidele": 0,
                "total_pasteurs": 0,
                "total_prestagiaire": 0,
                "total_eglises": 0,
                "nombre_region": 0,
                "nombre_institut": 0,
                "total_missionnaire": 0,
                "total_hommes": 0,
                "total_femmes": 0,
                "total_enfants": 0,
                "culte_hommes": 0,
                "culte_femmes": 0,
                "culte_enfants": 0,
                "total_dimanche": 0,
                "dimanche_date": None,
                # Compteurs de mouvements (vides si pas d’église)
                "mv_src_en_attente": 0,
                "mv_src_accuse": 0,
                "mv_dest_en_attente": 0,
                "mv_dest_accuse": 0,
                "mv_url_src_en_attente": "",
                "mv_url_src_accuse": "",
                "mv_url_dest_en_attente": "",
                "mv_url_dest_accuse": "",
                "mv_latest_src_en_attente": [],
                "mv_latest_dest_en_attente": [],
            })
            return ctx

        # ----- Membres de l'église (scopés) -----
        membres_qs = Membre.objects.filter(scope_eglise=eglise)
        total_membres = eglise.nombre_fidel
        nombre_fidele = membres_qs.count()

        # Découpage H/F/Enfants (robuste)
        total_h, total_f, total_e = 0, 0, 0
        for m in membres_qs.only("date_naissance", "civilite"):
            if is_child(m):
                total_e += 1
            else:
                g = guess_gender(m)
                if g == "H": total_h += 1
                elif g == "F": total_f += 1

        # ----- Culte du dimanche passé -----
        d_last = last_sunday(timezone.localdate())
        total_dimanche = (
            Culte.objects
            .filter(eglise=eglise, type="dimanche", date=d_last)
            .aggregate(total=Sum("nombre_participants"))
            .get("total") or 0
        )

        # ⚠️ ne pas réassigner ctx = {...}, on UPDATE pour conserver ce qu’on a déjà mis
        ctx.update({
            "dimanche_date": d_last,
            "dimanche_next": next_sunday(d_last),
            "total_dimanche": total_dimanche,   # harmonisé avec ton template
        })

        # ----- Compteurs & listes des mouvements (émetteur/destinataire) -----
        # Restreints aux églises visibles pour l’utilisateur via mouvements_par_role()
        src_qs, dest_qs = mouvements_par_role(
            self.request.user,
            MouvementMembre=MouvementMembre,
            EgliseLocale=EgliseLocale,
        )

        S = MouvementMembre.Status
        mv_src_en_attente  = src_qs.filter(statut=S.EN_ATTENTE_ACCUSE).count()
        mv_src_accuse      = src_qs.filter(statut=S.ACCUSE_RECEPTION).count()
        mv_dest_en_attente = dest_qs.filter(statut=S.EN_ATTENTE_ACCUSE).count()
        mv_dest_accuse     = dest_qs.filter(statut=S.ACCUSE_RECEPTION).count()

        # Derniers éléments (pour mini-tableaux)
        latest_src_en_attente  = list(src_qs.filter(statut=S.EN_ATTENTE_ACCUSE ).select_related("membre","eglise_source","eglise_destination").order_by("-id")[:8])
        latest_dest_en_attente = list(dest_qs.filter(statut=S.EN_ATTENTE_ACCUSE).select_related("membre","eglise_source","eglise_destination").order_by("-id")[:8])

        # URLs vers la liste filtrée (ta MouvementListView)
        base_list = reverse("mouvementmembre_list")  # adapte si ton nom diffère
        ctx.update({
            "mv_src_en_attente": mv_src_en_attente,
            "mv_src_accuse": mv_src_accuse,
            "mv_dest_en_attente": mv_dest_en_attente,
            "mv_dest_accuse": mv_dest_accuse,
            "mv_url_src_en_attente":  f"{base_list}?role=src&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_src_accuse":      f"{base_list}?role=src&statut={S.ACCUSE_RECEPTION}",
            "mv_url_dest_en_attente": f"{base_list}?role=dest&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_dest_accuse":     f"{base_list}?role=dest&statut={S.ACCUSE_RECEPTION}",
            "mv_latest_src_en_attente": latest_src_en_attente,
            "mv_latest_dest_en_attente": latest_dest_en_attente,
        })

        # ----- Autres tuiles -----
        total_pasteurs      = membres_qs.filter(status__isnull=False, status__libelle__iexact="pasteur").count()
        total_prestagiaire  = membres_qs.filter(status__isnull=False, status__libelle__iexact="prestagiaire").count()
        total_missionnaire  = membres_qs.filter(status__isnull=False, status__libelle__iexact="missionnaire").count()
        total_eglises       = 1
        nombre_region       = 1 if getattr(eglise, "region_id", None) else 0
        nombre_institut     = 0

        ctx.update({
            "total_membres": total_membres,
            "nombre_fidele": nombre_fidele,
            "total_pasteurs": total_pasteurs,
            "total_prestagiaire": total_prestagiaire,
            "total_eglises": total_eglises,
            "nombre_region": nombre_region,
            "nombre_institut": nombre_institut,
            "total_missionnaire": total_missionnaire,
            "total_hommes": total_h,
            "total_femmes": total_f,
            "total_enfants": total_e,
            "culte_hommes": 0,
            "culte_femmes": 0,
            "culte_enfants": 0,
            "mv_src_en_attente": mv_src_en_attente,
            "mv_src_accuse": mv_src_accuse,
            "mv_dest_en_attente": mv_dest_en_attente,
            "mv_dest_accuse": mv_dest_accuse,
            "mv_url_src_en_attente":  f"{base_list}?role=src&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_src_accuse":      f"{base_list}?role=src&statut={S.ACCUSE_RECEPTION}",
            "mv_url_dest_en_attente": f"{base_list}?role=dest&statut={S.EN_ATTENTE_ACCUSE}",
            "mv_url_dest_accuse":     f"{base_list}?role=dest&statut={S.ACCUSE_RECEPTION}",
            "mv_latest_src_en_attente": latest_src_en_attente,
            "mv_latest_dest_en_attente": latest_dest_en_attente,
        })
        return ctx
    


from django.views.generic import TemplateView
from django.utils import timezone
from django.shortcuts import get_object_or_404
from .queries import split_pasteurs_dime_last_month, split_assures_paiement_last_month
from .models import EgliseLocale, Assurance
from django.utils.functional import cached_property

class TBFinancierView(TemplateView):
    template_name = "president/tb_financier.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        # Filtres optionnels ?eglise=ID & ?assurance=ID & ?ref=YYYY-MM-DD
        eglise_id = self.request.GET.get("eglise")
        assurance_id = self.request.GET.get("assurance")
        ref_str = self.request.GET.get("ref")

        eglise = get_object_or_404(EgliseLocale, pk=eglise_id) if eglise_id else None
        assurance = get_object_or_404(Assurance, pk=assurance_id) if assurance_id else None

        ref_date = None
        if ref_str:
            try:
                ref_date = timezone.datetime.fromisoformat(ref_str).date()
            except Exception:
                ref_date = None

        # Dîmes
        p_ok, p_ko, (dime_start, dime_end_excl) = split_pasteurs_dime_last_month(eglise, ref_date)

        # Assurances
        a_ok, a_ko, (ass_start, ass_end_excl) = split_assures_paiement_last_month(assurance, eglise, ref_date)

        nb_p_ok = p_ok.count()
        nb_p_ko = p_ko.count()
        nb_a_ok = a_ok.count()
        nb_a_ko = a_ko.count()

        total_p = nb_p_ok + nb_p_ko or 1
        total_a = nb_a_ok + nb_a_ko or 1

        ctx.update({
            "eglise": eglise,
            "assurance": assurance,
            "mois_reference_debut": dime_start,  # identique si même ref_date
            "mois_reference_fin_excl": dime_end_excl,

            "pasteurs_ayant_paye_dime": p_ok.order_by("membre__nom" if hasattr(p_ok.model, "membre") else "nom"),
            "pasteurs_nayant_pas_dime": p_ko.order_by("membre__nom" if hasattr(p_ko.model, "membre") else "nom"),

            "assures_ayant_paye": a_ok.order_by("membre__nom"),
            "assures_nayant_pas": a_ko.order_by("membre__nom"),

            "nb_pasteurs_ok": nb_p_ok,
            "nb_pasteurs_ko": nb_p_ko,
            "nb_assures_ok": nb_a_ok,
            "nb_assures_ko": nb_a_ko,

            # Données prêtes pour Chart.js (camemberts)
            "chart_dime": {
                "labels": ["Ayant payé", "N’ayant pas payé"],
                "data": [nb_p_ok, nb_p_ko],
                "percent": [round(nb_p_ok*100/total_p, 2), round(nb_p_ko*100/total_p, 2)],
            },
            "chart_assurance": {
                "labels": ["Ayant payé", "N’ayant pas payé"],
                "data": [nb_a_ok, nb_a_ko],
                "percent": [round(nb_a_ok*100/total_a, 2), round(nb_a_ko*100/total_a, 2)],
            },
        })
        return ctx


# ---------- API pour l'histogramme empilé (scopée local) ----------
def api_cultes_agregees_local(request):
    if not request.user.is_authenticated:
        return HttpResponseBadRequest("Non authentifié")

    eglise = get_user_eglise(request.user)
    if not eglise:
        return JsonResponse({"labels": [], "hommes": [], "femmes": [], "enfants": []})

    period = request.GET.get("period", "mois")
    year = request.GET.get("year")
    month = request.GET.get("month")

    try:
        from .models import Culte  # enlève si déjà importé plus haut
    except Exception:
        # Pas de modèle → renvoie vide, mais API stable
        return JsonResponse({"labels": [], "hommes": [], "femmes": [], "enfants": []})

    qs = Culte.objects.filter(eglise=eglise).order_by("date")

    if period == "mois" and year and month:
        qs = qs.filter(date__year=int(year), date__month=int(month))
        labels = [d.date.strftime("%d/%m") for d in qs]
    else:
        # année entière (ou défaut = année en cours)
        y = int(year) if year else date.today().year
        qs = qs.filter(date__year=y)
        labels = [d.date.strftime("%m/%Y") for d in qs]

    hommes  = [int(getattr(d, "hommes", 0) or 0) for d in qs]
    femmes  = [int(getattr(d, "femmes", 0) or 0) for d in qs]
    enfants = [int(getattr(d, "enfants", 0) or 0) for d in qs]

    return JsonResponse({"labels": labels, "hommes": hommes, "femmes": femmes, "enfants": enfants})


# gestion/views_dashboard.py
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from django.shortcuts import redirect
from .utils.dashboard import resolve_dashboard_url

class DashboardRouterView(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        url = resolve_dashboard_url(request.user)
        return redirect(url)


def cultes_agrégees_api(request):
    """
    API pour retourner les données agrégées pour le graphique
    selon la période choisie : mois ou année.
    Paramètres GET :
      - period = 'mois' ou 'annee'
      - month = 1-12 (si period=mois)
      - year = année (optionnel, défaut année courante)
    """
    period = request.GET.get('period', 'mois')
    year = int(request.GET.get('year', datetime.datetime.now().year))
    
    if period == 'mois':
        month = int(request.GET.get('month', datetime.datetime.now().month))
        # Tous les dimanches du mois
        cultes = Culte.objects.filter(
            date__year=year,
            date__month=month,
            type='dimanche'
        )
        dimanches = sorted(list(set(cultes.values_list('date', flat=True))))
        labels = [d.strftime("%d/%m") for d in dimanches]

        hommes = []
        femmes = []
        enfants = []

        for d in dimanches:
            culte_du_jour = cultes.filter(date=d).aggregate(
                total_hommes=Sum('nombre_hommes'),
                total_femmes=Sum('nombre_femmes'),
                total_enfants=Sum('ecodim_enfants')
            )
            hommes.append(culte_du_jour['total_hommes'] or 0)
            femmes.append(culte_du_jour['total_femmes'] or 0)
            enfants.append(culte_du_jour['total_enfants'] or 0)

        data = {"labels": labels, "hommes": hommes, "femmes": femmes, "enfants": enfants}

    elif period == 'annee':
        # Agréger par mois
        cultes = Culte.objects.filter(date__year=year, type='dimanche')
        labels = [calendar.month_name[m] for m in range(1, 13)]
        hommes, femmes, enfants = [], [], []

        for m in range(1, 13):
            culte_du_mois = cultes.filter(date__month=m).aggregate(
                total_hommes=Sum('nombre_hommes'),
                total_femmes=Sum('nombre_femmes'),
                total_enfants=Sum('ecodim_enfants')
            )
            hommes.append(culte_du_mois['total_hommes'] or 0)
            femmes.append(culte_du_mois['total_femmes'] or 0)
            enfants.append(culte_du_mois['total_enfants'] or 0)

        data = {"labels": labels, "hommes": hommes, "femmes": femmes, "enfants": enfants}

    else:
        data = {"labels": [], "hommes": [], "femmes": [], "enfants": []}

    return JsonResponse(data)



def carte_eglises(request):
    region_filter = request.GET.get('region')
    culte_filter = request.GET.get('culte')

    localisations = Localisations.objects.select_related('eglise', 'eglise__region')

    # Filtrage optionnel
    if region_filter:
        localisations = localisations.filter(eglise__region__id=region_filter)
    if culte_filter:
        localisations = localisations.filter(eglise__culte__type=culte_filter)

    carte = folium.Map(location=[6.54, -5.5471], zoom_start=7)
    # marker_cluster = MarkerCluster().add_to(carte)

    for loc in localisations:
        stats = Culte.objects.filter(eglise=loc.eglise).aggregate(
            nb_cultes=Count('id'),
            nb_participants=Sum('nombre_participants')
        )
        popup = f"""
        <strong>{loc.eglise.nom}</strong><br>
        Région : {loc.eglise.region.nom}<br>
        Adresse : {loc.nom}<br>
        Nombre de cultes : {stats['nb_cultes'] or 0}<br>
        Total participants : {stats['nb_participants'] or 0}
        """
        folium.Marker(
            location=[loc.latitude, loc.longitude],
            popup=popup,
            icon=folium.Icon(color='blue', icon='info-sign')
        ).add_to(carte)

    carte_html = carte._repr_html_()

    context = {
        'carte': carte_html,
        'regions': Region.objects.all(),
        'types_culte': ['mardi', 'jeudi', 'dimanche'],  # ou .distinct() via base
        'region_selected': region_filter,
        'culte_selected': culte_filter,
    }

    return render(request, 'carte_eglises.html', context)



def get_localites(request):
    region_id = request.GET.get('region')
    localites = Localite.objects.filter(region_id=region_id).values('id', 'nom')
    return JsonResponse(list(localites), safe=False)



from faker import Faker
import random

fake = Faker('fr_FR')

def generate_and_insert_data():
    Eglisenationale.objects.all().delete()
    # eglises_nationales = []
    # for _ in range(1):
    #     e = Eglisenationale.objects.create(
    #         nom=fake.company(),
    #         cigle=fake.lexify("???")
    #     )
    #     eglises_nationales.append(e)
    Region.objects.all().delete()
    # regions = []
    # for _ in range(4):
    #     r = Region.objects.create(
    #         eglisenationale=random.choice(eglises_nationales),
    #         code=fake.lexify("??"),
    #         nom=fake.city(),
    #         cigle=fake.lexify("??")
    #     )
    #     regions.append(r)

    Localite.objects.all().delete()
    # localites = []
    # for _ in range(4):
    #     l = Localite.objects.create(nom=fake.city())
    #     localites.append(l)


    EgliseLocale.objects.all().delete()
    # eglises_locales = []
    # for _ in range(6):
    #     el = EgliseLocale.objects.create(
    #         region=random.choice(regions),
    #         localite=random.choice(localites),
    #         nom=fake.company(),
    #         nombre_fidel=random.randint(30, 300)
    #     )
    #     eglises_locales.append(el)
    Localisations.objects.all().delete()
    # for el in eglises_locales:
    #     latitude = round(random.uniform(4.2, 10.7), 6)
    #     longitude = round(random.uniform(-8.6, -2.5), 6)

    #     Localisations.objects.create(
    #         eglise=el,
    #         nom=fake.street_name(),
    #         latitude=latitude,
    #         longitude=longitude
    #     )
    # Listepasteur.objects.all().delete()
    # liste_pasteurs = []
    # for _ in range(5):
    #     p = Listepasteur.objects.create(nom=fake.name())
    #     liste_pasteurs.append(p)
    Grade.objects.all().delete()
    # grades = []
    # for g in ["Pasteur", "Ancien", "Évangéliste"]:
    #     grades.append(Grade.objects.create(grade=g))
    Listefonction.objects.all().delete()
    # fonctions = []
    # for f in ["Pasteur principal", "Pasteur assistant", "Pasteur stagiaire"]:
    #     fonctions.append(Listefonction.objects.create(fonct=f))
    Pasteurs.objects.all().delete()
    # for _ in range(5):
    #     Pasteurs.objects.create(
    #         eglise=random.choice(eglises_locales),
    #         pasteur=random.choice(liste_pasteurs),
    #         grade=random.choice(grades),
    #         fonction=random.choice(fonctions)
    #     )
    Membre.objects.all().delete()
    civilites = ["monsieur", "madame", "mademoiselle"]
    situations = ["marié", "fiancé", "célibataire"]
    statuts = ["nouveau", "neophite", "baptisé(e)"]
    # for _ in range(10):
    #     Membre.objects.create(
    #         eglise=random.choice(eglises_locales),
    #         nom=fake.name(),
    #         domicile=fake.address(),
    #         contact1=fake.phone_number(),
    #         contact2=fake.phone_number(),
    #         ecodim=random.choice([True, False]),
    #         civilite=random.choice(civilites),
    #         situationmatrimoniale=random.choice(situations),
    #         date_naissance=fake.date_of_birth(minimum_age=18, maximum_age=70),
    #         statut=random.choice(statuts)
    #     )
    Culte.objects.all().delete()

    # types_culte = ['mardi', 'jeudi', 'dimanche']
    # for eglise in eglises_locales:
    #     for _ in range(3):  # 3 cultes par église
    #         type_culte = random.choice(types_culte)
    #         Culte.objects.create(
    #             eglise=eglise,
    #             date=fake.date_between(start_date='-30d', end_date='today'),
    #             type=type_culte,
    #             nombre_participants=random.randint(30, 300),
    #             ecodim_enfants=random.randint(5, 100) if random.random() > 0.2 else None
    #         )



# generate_and_insert_data()



# CRUD MODELE EgliseNationale

class EglisenationaleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Eglisenationale
        fields = "__all__"


class EglisenationaleListView(VisibilityMixin, GenericListView):
    model = Eglisenationale
    form_class = EglisenationaleForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "L'Église nationale"
        context['add_url_name'] = "eglisenationale_create"
        context['change_url_name'] = "eglisenationale_update"
        context['delete_url_name'] = "eglisenationale_delete"
        return context


class EglisenationaleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Eglisenationale
    form_class = EglisenationaleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer l'église nationale"
        context['cancel_url'] = reverse("eglisenationale_list")
        return context
    def form_valid(self, form):
        if hasattr(form.instance, 'created_by'):
            form.instance.updated_by = self.request.user
        return super().form_valid(form)

class EglisenationaleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Eglisenationale
    form_class = EglisenationaleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier l'église nationale"
        context['cancel_url'] = reverse("eglisenationale_list")
        return context


def delete_Eglisenationale(request, pk):
    membre = get_object_or_404(Eglisenationale, pk=pk)

    if request.method == 'POST':
        membre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('eglisenationale_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': membre,
        'cancel_url': reverse('eglisenationale_list'),
    })


# CRUD MODELE EgliseLocale

class EgliseLocaleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = EgliseLocale
        fields = "__all__"


    def __init__(self, *args, request=None, **kwargs):
        # ⚠️ IMPORTANT : transmettre request vers VisibilityFormMixin
        kwargs["request"] = request or kwargs.get("request")
        super().__init__(*args, **kwargs)

        user = getattr(request, "user", None)
        if user and user.is_superuser and "scope_eglise" in self.fields:
            # l’admin peut laisser vide
            self.fields["scope_eglise"].required = False


class EgliseListView(VisibilityMixin, GenericListView):
    model = EgliseLocale
    form_class = EgliseLocaleForm
    template_name = "crud/egliselocal.html"
    context_object_name = "egliselocale"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Églises locales"
        context['add_url_name'] = "egliselocale_create"
        context['change_url_name'] = "egliselocale_update"
        context['delete_url_name'] = "egliselocale_delete"
        return context

# views.py
from django.db import transaction
from django.urls import reverse
from django.contrib import messages

# 👉 utilitaire: garantit que la FK pointe vers un objet SAUVÉ
def _ensure_persisted_fk(instance, fk_name, get_or_create_kwargs=None):
    """
    Si instance.<fk_name> est un objet en mémoire non sauvegardé,
    on le remplace par un objet existant get_or_create(...).
    Si c’est déjà un id (fk_name + '_id') ou un objet sauvé, on ne touche pas.
    """
    # ex. "scope_eglise" -> "scope_eglise_id"
    fk_id_name = f"{fk_name}_id"
    fk_obj = getattr(instance, fk_name, None)

    # si déjà un id: rien à faire
    if getattr(instance, fk_id_name, None):
        return

    if fk_obj is None:
        # rien assigné: OK (à condition que le champ soit null=True)
        return

    if getattr(fk_obj, "pk", None):
        # objet déjà sauvé: OK
        return

    # objet non sauvé: sécuriser via get_or_create (si on a des critères)
    if not get_or_create_kwargs:
        # par défaut on lève pour éviter un état silencieux
        raise ValueError(
            f"{fk_name} non sauvegardé. Fournis get_or_create_kwargs pour le normaliser."
        )

    model_cls = fk_obj.__class__
    obj, _ = model_cls.objects.get_or_create(**get_or_create_kwargs)
    setattr(instance, fk_name, obj)


class EgliseCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = EgliseLocale
    form_class = EgliseLocaleForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form_title"] = "Enregistrer une église"
        ctx["cancel_url"] = reverse("egliselocale_list")
        return ctx

    @transaction.atomic
    def form_valid(self, form):
        obj = form.save(commit=False)

        # created_by si présent
        if hasattr(obj, "created_by") and self.request.user.is_authenticated:
            obj.created_by = self.request.user

        # ⚠️ Bypass pour l’admin/superuser : on ne force PAS le scope
        if not self.request.user.is_superuser:
            # 1) Si ton formulaire a laissé un objet Scope en mémoire, on le normalise:
            #    >>> adapte les critères de recherche à TON modèle ScopeEglise
            try:
                _ensure_persisted_fk(
                    obj,
                    "scope_eglise",
                    get_or_create_kwargs={
                        # EXEMPLES de critères uniques (à ADAPTER !)
                        # "type": "local",
                        # "eglise": obj,
                        # ou un "code" par défaut national, etc.
                        "code": "NAT",  # <-- mets un critère réel existant chez toi
                    },
                )
            except ValueError:
                # Si le champ FK n’est pas nullable, il faut garantir un scope.
                # Dernier filet de sécurité (à adapter à ton domaine) :
                from .models import ScopeEglise
                scope, _ = ScopeEglise.objects.get_or_create(code="NAT")
                obj.scope_eglise = scope

        obj.save()
        form.save_m2m()
        messages.success(self.request, "Création effectuée avec succès.")
        return super().form_valid(form)


class EgliseUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = EgliseLocale
    form_class = EgliseLocaleForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form_title"] = "Modifier une église"
        ctx["cancel_url"] = reverse("egliselocale_list")
        return ctx

    @transaction.atomic
    def form_valid(self, form):
        obj = form.save(commit=False)

        # created_by ne change pas en update en général (optionnel)
        # if hasattr(obj, "updated_by") and self.request.user.is_authenticated:
        #     obj.updated_by = self.request.user

        if not self.request.user.is_superuser:
            try:
                _ensure_persisted_fk(
                    obj,
                    "scope_eglise",
                    get_or_create_kwargs={"code": "NAT"},  # <-- adapte
                )
            except ValueError:
                from .models import ScopeEglise
                scope, _ = ScopeEglise.objects.get_or_create(code="NAT")
                obj.scope_eglise = scope

        obj.save()
        form.save_m2m()
        messages.success(self.request, "Mise à jour effectuée avec succès.")
        return super().form_valid(form)


def delete_EgliseLocale(request, pk):
    membre = get_object_or_404(EgliseLocale, pk=pk)

    if request.method == 'POST':
        membre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('egliselocale_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': membre,
        'cancel_url': reverse('egliselocale_list'),
    })


# CRUD MODELE REGION

class RegionForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Region
        fields = "__all__"

class RegionListView(VisibilityMixin, GenericListView):
    model = Region
    form_class = RegionForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des régions"
        context['add_url_name'] = "region_create"
        context['change_url_name'] = "region_update"
        context['delete_url_name'] = "region_delete"
        return context


class RegionCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Region
    form_class = RegionForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une région"
        context['cancel_url'] = reverse("region_list")
        return context

class RegionUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Region
    form_class = RegionForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une région"
        context['cancel_url'] = reverse("region_list")
        return context


def delete_Region(request, pk):
    membre = get_object_or_404(Region, pk=pk)

    if request.method == 'POST':
        membre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('region_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': membre,
        'cancel_url': reverse('region_list'),
    })


# CRUD MODELE LOCALITE

class LocaliteForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Localite
        fields = "__all__"

class LocaliteListView(VisibilityMixin, GenericListView):
    model = Localite
    form_class = LocaliteForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des localités"
        context['add_url_name'] = "localite_create"
        context['change_url_name'] = "localite_update"
        context['delete_url_name'] = "localite_delete"
        return context


class LocaliteCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Localite
    form_class = LocaliteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une localité"
        context['cancel_url'] = reverse("localite_list")
        return context

class LocaliteUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Localite
    form_class = LocaliteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une localité"
        context['cancel_url'] = reverse("localite_list")
        return context

def delete_Localite(request, pk):
    localite = get_object_or_404(Localite, pk=pk)

    if request.method == 'POST':
        localite.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('localite_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': localite,
        'cancel_url': reverse('localite_list'),
    })

# CRUD MODELE Localisations

class LocalisationsForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Localisations
        fields = "__all__"

class LocalisationsListView(VisibilityMixin, GenericListView):
    model = Localisations
    form_class = LocalisationsForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des localisations des églises"
        context['add_url_name'] = "localisations_create"
        context['change_url_name'] = "localisations_update"
        context['delete_url_name'] = "localisations_delete"
        return context


class LocalisationsCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Localisations
    form_class = LocalisationsForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une localisation"
        context['cancel_url'] = reverse("localisations_list")
        return context

class LocalisationsUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Localisations
    form_class = LocalisationsForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une localisation"
        context['cancel_url'] = reverse("localisations_list")
        return context


def delete_Localisations(request, pk):
    localisation = get_object_or_404(Localisations, pk=pk)

    if request.method == 'POST':
        localisation.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('localisations_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': localisation,
        'cancel_url': reverse('localisations_list'),
    })



# CRUD MODELE listeresponsabilite

class ListeresponsabiliteForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Listeresponsabilite
        fields = "__all__"

class ListeresponsabiliteListView(VisibilityMixin, GenericListView):
    model = Listeresponsabilite
    form_class = ListeresponsabiliteForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des responsabilites"
        context['add_url_name'] = "listeresponsabilite_create"
        context['change_url_name'] = "listeresponsabilite_update"
        context['delete_url_name'] = "listeresponsabilite_delete"
        return context


class ListeresponsabiliteCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Listeresponsabilite
    form_class = ListeresponsabiliteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une responsabilite"
        context['cancel_url'] = reverse("listeresponsabilite_list")
        return context

class ListeresponsabiliteUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Listeresponsabilite
    form_class = ListeresponsabiliteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une responsabilite"
        context['cancel_url'] = reverse("listeresponsabilite_list")
        return context


def delete_listeresponsabilite(request, pk):
    listeresponsabilite = get_object_or_404(Listeresponsabilite, pk=pk)

    if request.method == 'POST':
        listeresponsabilite.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('listeresponsabilite_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': listeresponsabilite,
        'cancel_url': reverse('listeresponsabilite_list'),
    })
# CRUD MODELE Listedepartement

class ListedepartementForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Listedepartement
        fields = "__all__"

class ListedepartementListView(VisibilityMixin, GenericListView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des responsabilites"
        context['add_url_name'] = "listedepartement_create"
        context['change_url_name'] = "listedepartement_update"
        context['delete_url_name'] = "listedepartement_delete"
        return context


class ListedepartementCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une responsabilite"
        context['cancel_url'] = reverse("listedepartement_list")
        return context

class ListedepartementUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une responsabilite"
        context['cancel_url'] = reverse("listedepartement_list")
        return context


def delete_Listedepartement(request, pk):
    Listedepartement = get_object_or_404(Listedepartement, pk=pk)

    if request.method == 'POST':
        Listedepartement.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('listedepartement_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Listedepartement,
        'cancel_url': reverse('listedepartement_list'),
    })

# CRUD MODELE responsabilite

class ResponsabiliteForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Responsabilite
        fields = "__all__"
# views.py (extraits corrigés)

class ResponsabiliteListView(VisibilityMixin, GenericListView):
    model = Responsabilite
    form_class = ResponsabiliteForm
    template_name = "crud/responsabilite.html"

    # def get_queryset(self):
    #     membre_id = self.kwargs.get('membre_id')
    #     qs = self.model.objects.select_related("membre").filter(membre_id=membre_id).order_by("-id")
    #     return qs
    def get_queryset(self):
        self.membre = get_object_or_404(Membre, pk=self.kwargs["membre_id"])
        qs = self.model.objects.filter(membre=self.membre).select_related("membre").order_by("-id")
        q = self.request.GET.get("q")
        if q:
            qs = qs.filter(
                Q(responsabilite__libelle__icontains=q) |
                Q(type__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        # Récupère le membre pour l’affichage
        membre = get_object_or_404(Membre, pk=membre_id)
        # Champs à afficher si tu utilises une table générique
        fields = [
            f.name for f in self.model._meta.fields
            if f.name not in ['id','created_by','updated_by','date_creation','date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context.update({
            'fields': fields,
            'model_name': "Liste des responsabilités",
            'add_url_name': "responsabilite_create",
            'responsabilite_url_name': "responsabilite_list",
            'change_url_name': "responsabilite_update",
            'delete_url_name': "responsabilite_delete",
            'is_responsabilite': True,
            'membre_id': membre_id,
            'membre': membre, 
        })
        return context


class ResponsabiliteCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Responsabilite
    form_class = ResponsabiliteForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            initial['membre'] = membre_id
        return initial

    def form_valid(self, form):
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            form.instance.membre_id = membre_id
        messages.success(self.request, "Responsabilité enregistrée avec succès.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        ctx.update({
            'form_title': "Ajouter une responsabilité au membre",
            'cancel_url': reverse('responsabilite_list', kwargs={'membre_id': membre_id}),
            'membre_id': membre_id,
        })
        return ctx

    def get_success_url(self):
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        return reverse('responsabilite_list', kwargs={'membre_id': membre_id})


class ResponsabiliteUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Responsabilite
    form_class = ResponsabiliteForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        if membre_id:
            initial['membre'] = membre_id
        return initial

    def form_valid(self, form):
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        if membre_id:
            form.instance.membre_id = membre_id
        messages.success(self.request, "Responsabilité enregistrée avec succès.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        ctx.update({
            'form_title': "Modifier une responsabilité pour le membre",
            'cancel_url': reverse('responsabilite_list', kwargs={'membre_id': membre_id}),
            'membre_id': membre_id,
        })
        return ctx

    def get_success_url(self):
        membre_id = self.kwargs.get('membre_id')
        if not membre_id and getattr(self, 'object', None):
            membre_id = self.object.membre_id
        return reverse('responsabilite_list', kwargs={'membre_id': membre_id})


def delete_responsabilite(request, pk):
    responsabilite = get_object_or_404(Responsabilite, pk=pk)
    membre_id = responsabilite.membre_id
    if request.method == 'POST':
        responsabilite.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('responsabilite_list', kwargs={'membre_id': membre_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': responsabilite,
        'cancel_url': reverse('responsabilite_list', kwargs={'membre_id': membre_id}),
    })



# CRUD MODELE Membre


# views.py (ajax)
from django.http import JsonResponse
from django.shortcuts import get_object_or_404

def get_structures_pour_membre(request):

    status = request.GET.get("status")
    data = []

    if status == "6":
        data = list(EgliseMissionnaire.objects.values("id", "nom"))

    else:
        data = list(EgliseLocale.objects.values("id", "nom"))


    return JsonResponse(data, safe=False)


class MembreForm(VisibilityFormMixin, DynamicModelForm):
    cible = forms.ModelChoiceField(
        queryset=EgliseLocale.objects.none(),
        required=True,
        label="Eglise",
        widget=forms.Select(attrs={"class": "form-select"})
    )

    class Meta:
        model = Membre
        # Exclure tous les champs système et GenericForeignKey
        
        exclude = ("content_type", "object_id","parent", "created_by", "updated_by", "date_creation", "date_modif",'scope_level','scope_region','scope_eglise','scope_institut','user')
        widgets = {
            "status": forms.Select(attrs={"class": "form-select", "id": "id_status"}),
            "date_naissance": forms.DateInput(attrs={"type": "date", "class": "form-control"}),
            "photo": forms.ClearableFileInput(attrs={"accept": "image/*", "capture": "camera", "class": "form-control"}),
        }

    class Media:
        js = ('js/membre_dynamic.js',)


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Récupérer le choix "status" depuis les données POST ou depuis l'instance
        status = self.data.get("status") or getattr(self.instance, "status", None)
        if status is None:
            status_instance = None
        elif isinstance(status, Statut):
            status_instance = status
        else:
            status_instance = Statut.objects.get(id=status)
        if status:
           
            if status_instance.libelle == "Missionnaire":
                self.fields["cible"].queryset = EgliseMissionnaire.objects.all()
            else:
                self.fields["cible"].queryset = EgliseLocale.objects.all()

            # Préremplissage si l'objet existe déjà
            if self.instance and self.instance.pk and self.instance.content_type:
                model_class = self.instance.content_type.model_class()
                try:
                    cible_obj = model_class.objects.get(pk=self.instance.object_id)
                    self.initial["cible"] = cible_obj
                except model_class.DoesNotExist:
                    pass

    def save(self, commit=True):
        cible_obj = self.cleaned_data.get("cible")
        if cible_obj:
            self.instance.content_type = ContentType.objects.get_for_model(cible_obj)
            self.instance.object_id = cible_obj.pk
        else:
            self.instance.content_type = None
            self.instance.object_id = None

        return super().save(commit)
    
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

# importe tes modèles cibles
from .models import Membre, EgliseLocale  # + EgliseMissionnaire si tu l'utilises

class MembreListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/membres1.html"
    context_object_name = "object_list"

    # -- QR code identique à ton code --
    def generer_qrcode(self, data):
        qr = qrcode.QRCode(version=1, box_size=3, border=1)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode()

    # ---- helper périmètre d'accès ----
    def _scope_q_for_user(self, user):
        """
        Construit un Q(...) filtrant Membre selon les RoleAssignment.
        Règles:
          - national -> aucun filtre (accès total)
          - regional -> toutes les EglisesLocales de la région
          - local    -> uniquement l’EgliseLocale du rôle
        """
        ra_qs = getattr(user, "role_assignments", None)
        if not ra_qs:
            return Q(pk__in=[])  # aucun rôle -> rien

        ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)
        filtres = Q()
        acces_national = False

        # si tu as EgliseMissionnaire, prépare son ContentType:
        # ct_eglise_missionnaire = ContentType.objects.get_for_model(EgliseMissionnaire)

        for ra in ra_qs.select_related("region", "eglise"):
            niveau = getattr(ra, "niveau", None)
            if niveau == "national":
                acces_national = True
                break

            if niveau == "regional" and getattr(ra, "region_id", None):
                ids_eglises = (EgliseLocale.objects
                               .filter(region_id=ra.region_id)
                               .values_list("id", flat=True))
                filtres |= Q(content_type=ct_eglise_locale, object_id__in=ids_eglises)

            if niveau == "local" and getattr(ra, "eglise_id", None):
                filtres |= Q(content_type=ct_eglise_locale, object_id=ra.eglise_id)

            # si tu gères des rôles sur EgliseMissionnaire:
            # if getattr(ra, "eglise_missionnaire_id", None):
            #     filtres |= Q(content_type=ct_eglise_missionnaire, object_id=ra.eglise_missionnaire_id)

        if acces_national:
            return Q()  # pas de filtre

        return filtres if filtres else Q(pk__in=[])

    def get_queryset(self):
        query = self.request.GET.get("q", "").strip()

        # base: applique le périmètre
        scope_q = self._scope_q_for_user(self.request.user)

        # sélection minimaliste des colonnes (évite le sur-fetch)
        qs = (Membre.objects
              .only("id", "nom", "domicile", "contact1", "contact2",
                    "content_type", "object_id", "date_naissance")
              .filter(scope_q))

        if query:
            # 1) filtre direct sur les champs simples
            base_q = (Q(nom__icontains=query) |
                      Q(domicile__icontains=query) |
                      Q(contact1__icontains=query) |
                      Q(contact2__icontains=query))

            # 2) inclure la recherche par nom d’église cible (EgliseLocale)
            ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)
            eglise_ids = list(
                EgliseLocale.objects
                .filter(nom__icontains=query)  # adapte si le champ s’appelle autrement
                .values_list("id", flat=True)
            )
            cible_q = Q(content_type=ct_eglise_locale, object_id__in=eglise_ids)

            qs = qs.filter(base_q | cible_q)

        return qs.order_by("nom")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Champs à afficher
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ('id', 'created_by', 'updated_by',
                                  'date_creation', 'date_modif', 'parent',
                                  'scope_level','scope_region','scope_eglise',
                                  'scope_institut','user')
        ]
        

        # masquer les colonnes techniques de la GFK
        for f in ("content_type", "object_id"):
            if f in fields:
                fields.remove(f)

        # champ virtuel "Eglise"
        if "Eglise" not in fields:
            fields.insert(1, "Eglise")

        context['fields'] = fields

        # Infos pour les liens
        context['model_name'] = "Liste des Membres"
        context['add_url_name'] = "membre_create"
        context['responsabilite_url_name'] = "responsabilite_list"
        context['departement_url_name'] = "responsabilite_list"
        context['is_responsabilite'] = True
        context['Responsabilite_add_url_name'] = "responsabilite_create"
        context['change_url_name'] = "membre_update"
        context['delete_url_name'] = "membre_delete"

        # QR code (formulaire d’ajout)
        lien_formulaire = self.request.build_absolute_uri(reverse("membre_create"))
        context['qr_code'] = self.generer_qrcode(lien_formulaire)

        return context

from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

from .models import Membre, EgliseLocale  # + Statut si besoin


# --- Helper périmètre basé sur RoleAssignment ---
def scope_q_for_user(user):
    ra_qs = getattr(user, "role_assignments", None)
    if not ra_qs:
        return Q(pk__in=[])

    ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)

    filtres = Q()
    acces_national = False

    for ra in ra_qs.select_related("region", "eglise"):
        niveau = getattr(ra, "niveau", None)
        if niveau == "national":
            acces_national = True
            break

        if niveau == "regional" and getattr(ra, "region_id", None):
            eglise_ids = (EgliseLocale.objects
                          .filter(region_id=ra.region_id)
                          .values_list("id", flat=True))
            filtres |= Q(content_type=ct_eglise_locale, object_id__in=eglise_ids)

        if niveau == "local" and getattr(ra, "eglise_id", None):
            filtres |= Q(content_type=ct_eglise_locale, object_id=ra.eglise_id)

    return Q() if acces_national else (filtres if filtres else Q(pk__in=[]))


class PasteurListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/pasteur.html"
    context_object_name = "object_list"

    def get_queryset(self):
        scope_q = scope_q_for_user(self.request.user)

        return (
            Membre.objects
            .select_related("status")  # ← on enlève "user"
            .only(
                "id", "nom", "domicile", "contact1", "contact2",
                "content_type", "object_id", "date_naissance",
                "photo",
                "status", "status__libelle"  # inclure le FK et le champ lié
            )
            .filter(scope_q)
            .filter(status__libelle__iexact="pasteur")
            .filter(photo__isnull=False)
            .order_by("nom")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [
        #     f.name for f in model._meta.fields
        #     if f.name not in ("id", "created_by", "updated_by", "date_creation", "date_modif")
        # ]
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        # masquer colonnes GFK et ajouter “Eglise”
        for f in ("content_type", "object_id"):
            if f in fields:
                fields.remove(f)
        if "Eglise" not in fields:
            fields.insert(1, "Eglise")

        context["fields"] = fields
        context["model_name"] = "Liste des Pasteurs"
        context["add_url_name"] = "membre_create"
        context["change_url_name"] = "membre_update"
        context["delete_url_name"] = "membre_delete"
        return context


class PrestagiaireListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/prestagiaire.html"
    context_object_name = "object_list"

    def get_queryset(self):
        scope_q = scope_q_for_user(self.request.user)

        return (
            Membre.objects
            .select_related("status")
            .only(
                "id", "nom", "domicile", "contact1", "contact2",
                "content_type", "object_id", "date_naissance",
                "photo",
                "status", "status__libelle"
            )
            .filter(scope_q)
            .filter(status__libelle__iexact="Prestagiaire")
            .order_by("nom")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [
        #     f.name for f in model._meta.fields
        #     if f.name not in ("id", "created_by", "updated_by", "date_creation", "date_modif")
        # ]
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        for f in ("content_type", "object_id"):
            if f in fields:
                fields.remove(f)
        if "Eglise" not in fields:
            fields.insert(1, "Eglise")

        context["fields"] = fields
        context["model_name"] = "Liste des Prestagiaires"
        context["add_url_name"] = "membre_create"
        context["change_url_name"] = "membre_update"
        context["delete_url_name"] = "membre_delete"
        return context

    
class MissionnaireListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/missionnaire.html"
    context_object_name = "missionnaires"

    def get_queryset(self):
        # On récupère seulement les pasteurs avec photo
        return Membre.objects.filter(status__libelle__iexact='Missionnaire')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des missionnaires"
        context['add_url_name'] = "membre_create"
        context['change_url_name'] = "membre_update"
        context['delete_url_name'] = "membre_delete"
        return context



class MembreContextMixin:

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        action = "Modifier" if getattr(self, "object", None) else "Enregistrer"
        context['form_title'] = f"{action} un membre"
        context['cancel_url'] = reverse('membre_list')
        return context


class MembreCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/form_membre_mobile.html"
    success_url = reverse_lazy("membre_list")
    

class MembreUpdateView(ScopedPermissionRequiredMixin,MembreContextMixin, GenericUpdateView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/form_membre.html"
    success_url = reverse_lazy("membre_list")


def delete_membre(request, pk):
    membre = get_object_or_404(Membre, pk=pk)

    if request.method == 'POST':
        membre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('membre_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': membre,
        'cancel_url': reverse('membre_list'),
    })



# CRUD MODELE Mespostes

class MespostesForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Mespostes
        fields = "__all__"

class MespostesListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Mespostes
    form_class = MespostesForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Mespostess"
        context['add_url_name'] = "mespostes_create"
        context['change_url_name'] = "mespostes_update"
        context['delete_url_name'] = "mespostes_delete"
        return context


class MespostesCreateView(ScopedPermissionRequiredMixin, GenericCreateView):
    model = Mespostes
    form_class = MespostesForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Mespostes"
        context['cancel_url'] = reverse("mespostes_list")
        return context

class MespostesUpdateView(ScopedPermissionRequiredMixin, GenericUpdateView):
    model = Mespostes
    form_class = MespostesForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Mespostes"
        context['cancel_url'] = reverse("mespostes_list")
        return context


def delete_mespostes(request, pk):
    Mespostes = get_object_or_404(Mespostes, pk=pk)

    if request.method == 'POST':
        Mespostes.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('mespostes_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Mespostes,
        'cancel_url': reverse('mespostes_list'),
    })

# CRUD MODELE Culte


class CulteForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Culte
        fields = "__all__"

    class Media:
        js = ('js/Culte_dynamic.js',)


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

               # rendre nombre_participants readonly
        if 'nombre_participants' in self.fields:
            self.fields['nombre_participants'].widget.attrs['readonly'] = True
        # Personnalisation des widgets
        for field_name, field in self.fields.items():
            if isinstance(field, forms.DateField):
                field.widget = forms.DateInput(attrs={
                    'type': 'date',
                    'class': 'form-control'
                })
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = 'form-select'
            else:
                field.widget.attrs['class'] = 'form-control'

    def clean(self):
        cleaned_data = super().clean()

        eglise = cleaned_data.get("eglise")
        date = cleaned_data.get("date")
        type_culte = cleaned_data.get("type")

        if eglise and date and type_culte:
            qs = Culte.objects.filter(eglise=eglise, date=date, type=type_culte)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(
                    "Un culte pour cette église, cette date et ce type existe déjà."
                )

        return cleaned_data

class CulteListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Culte
    form_class = CulteForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif' and field.name != 'scope_level' and field.name != 'scope_region' and field.name != 'scope_eglise' and field.name != 'scope_institut']# ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Cultes"
        context['add_url_name'] = "culte_create"
        context['change_url_name'] = "culte_update"
        context['delete_url_name'] = "culte_delete"
        return context


class CulteCreateView(ScopedPermissionRequiredMixin, GenericCreateView):
    model = Culte
    form_class = CulteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un culte"
        context['cancel_url'] = reverse("culte_list")
        return context

class CulteUpdateView(ScopedPermissionRequiredMixin, GenericUpdateView):
    model = Culte
    form_class = CulteForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un culte"
        context['cancel_url'] = reverse("culte_list")
        return context


def delete_Culte(request, pk):
    Culte = get_object_or_404(Culte, pk=pk)

    if request.method == 'POST':
        Culte.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('culte_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Culte,
        'cancel_url': reverse('culte_list'),
    })

# CRUD MODELE Affectation
def get_eglises_by_region(request, region_id):
    eglises = EgliseLocale.objects.filter(region_id=region_id).values('id', 'nom')
    for eglise in eglises:
        print(eglise)
    return JsonResponse(list(eglises), safe=False)

def get_grade_pasteur(request):
    membre_id = request.GET.get('membre_id')
    try:
        id_pasteur = IdentificationPasteur.objects.get(membre_id=membre_id)
        return JsonResponse({'grade': id_pasteur.grade.nom})
    except IdentificationPasteur.DoesNotExist:
        return JsonResponse({'grade': ''})
    

class AffectationForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Affectation
        fields = "__all__"

    class Media:
        js = ('js/affection_dynamic.js',)
 

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        pasteurs = Membre.objects.filter(status__libelle__iexact="Pasteur")
        self.fields['pasteur'].queryset = pasteurs
        self.fields['superviseur'].queryset = pasteurs 
        self.fields['superviseur'].required = False

    def clean(self):
        cleaned_data = super().clean()
        pasteur = cleaned_data.get('pasteur')
        superviseur = cleaned_data.get('superviseur')

        if pasteur:
            try:
                id_pasteur = IdentificationPasteur.objects.get(membre=pasteur)
                if id_pasteur.grade.grade.lower() == "STAGIAIRE" and not superviseur:
                    self.add_error('superviseur', "Le champ superviseur est obligatoire pour un pasteur étudiant.")
            except IdentificationPasteur.DoesNotExist:
                self.add_error('pasteur', "Ce pasteur n'a pas encore été identifié.")

    


class AffectationListView(VisibilityMixin, GenericListView):
    model = Affectation
    form_class = AffectationForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Affectations"
        context['add_url_name'] = "affectation_create"
        context['change_url_name'] = "affectation_update"
        context['delete_url_name'] = "affectation_delete"
        return context

class AffectationCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Affectation
    form_class = AffectationForm
    template_name = "crud/form.html"

    def form_valid(self, form):
        pasteur = form.cleaned_data['pasteur']
        nouvelle_eglise = form.cleaned_data['eglise']
    
    
        # Cherche une affectation active du pasteur
        ancienne_affectation = Affectation.objects.filter(
            pasteur=pasteur,
            date_fin__isnull=True
        ).first()

        if ancienne_affectation:
            if ancienne_affectation.eglise == nouvelle_eglise:
                form.add_error('eglise', f"Ce pasteur est déjà affecté à cette église sans date de fin.")
                return self.form_invalid(form)
            # Termine l’ancienne affectation automatiquement
            ancienne_affectation.date_fin = timezone.now().date()
            ancienne_affectation.save()

        # Enregistre la nouvelle affectation
        response = super().form_valid(form)

        # Met à jour l’église actuelle du pasteur
        pasteur.eglise = nouvelle_eglise
        pasteur.save()

        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une Affectation"
        context['cancel_url'] = reverse("affectation_list")
        return context


class AffectationCreate_profilView(GenericCreateView):
    model = Affectation
    form_class = AffectationForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        pasteur_id = self.kwargs.get('pk')  # correspond à l'ID du pasteur dans l'URL
        if pasteur_id:
            initial['pasteur'] = pasteur_id
        return initial

    def form_valid(self, form):
        pasteur = form.cleaned_data['pasteur']
        nouvelle_eglise = form.cleaned_data['eglise']

        # Cherche une affectation active du pasteur
        ancienne_affectation = Affectation.objects.filter(
            pasteur=pasteur,
            date_fin__isnull=True
        ).first()
        
        if ancienne_affectation:
            if ancienne_affectation.eglise == nouvelle_eglise:
                form.add_error('eglise', "Ce pasteur est déjà affecté à cette église sans date de fin.")
                return self.form_invalid(form)
            # Termine l’ancienne affectation automatiquement
            ancienne_affectation.date_fin = timezone.now().date()
            ancienne_affectation.save()

        # Enregistre la nouvelle affectation
        response = super().form_valid(form)

        # Met à jour l’église actuelle du pasteur
        pasteur.eglise = nouvelle_eglise
        pasteur.save()

        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs.get('pk')
        context.update({
            'form_title': "Enregistrer une Affectation",
            'cancel_url': reverse("affectation_list"),
            'pasteur_id': pasteur_id
        })
        return context


class AffectationUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Affectation
    form_class = AffectationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Affectation"
        context['cancel_url'] = reverse("affectation_list")
        return context


def delete_affectation(request, pk):
    affectation = get_object_or_404(Affectation, pk=pk)

    if request.method == 'POST':
        affectation.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('affectation_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': affectation,
        'cancel_url': reverse('affectation_list'),
    })




# CRUD MODELE Journal

class JournalForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Journal
        fields = "__all__"

class JournalListView(VisibilityMixin, GenericListView):
    model = Journal
    form_class = JournalForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Journaux"
        context['add_url_name'] = "journal_create"
        context['change_url_name'] = "journal_update"
        context['delete_url_name'] = "journal_delete"
        return context


class JournalCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Journal
    form_class = JournalForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Journal"
        context['cancel_url'] = reverse("journal_list")
        return context

class JournalUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Journal
    form_class = JournalForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Journal"
        context['cancel_url'] = reverse("journal_list")
        return context


def delete_journal(request, pk):
    Journal = get_object_or_404(Journal, pk=pk)

    if request.method == 'POST':
        Journal.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('journal_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Journal,
        'cancel_url': reverse('journal_list'),
    })



# CRUD MODELE IdentificationPasteur


def get_membre_info(request):
    membre_id = request.GET.get('membre_id')
    try:
        membre = Membre.objects.get(id=membre_id)
        return JsonResponse({
            'date_naissance': membre.date_naissance.strftime('%Y-%m-%d') if membre.date_naissance else ''
        })
    except Membre.DoesNotExist:
        return JsonResponse({'error': 'Membre non trouvé'}, status=404)


class IdentificationPasteurForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = IdentificationPasteur
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Filtrer uniquement les membres ayant le statut "Pasteur"
        self.fields['membre'].queryset = Membre.objects.filter(status__libelle__iexact="Pasteur")

        # Ajout des attributs HTML nécessaires pour le JS
        self.fields['membre'].widget.attrs.update({'class': 'select-membre form-control'})
        self.fields['date_naissance'].widget.attrs.update({'readonly': 'readonly'})
        self.fields['numero_cnps'].widget.attrs.update({'class': 'champ-cnps form-control'})
        self.fields['declare_cnps'].widget.attrs.update({'class': 'form-check-input'})



from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

# Helper périmètre basé sur RoleAssignment et GFK Membre.cible
def scope_q_for_user_membre(user):
    ra_qs = getattr(user, "role_assignments", None)
    if not ra_qs:
        return Q(pk__in=[])

    from .models import EgliseLocale  # adapte l'import si besoin
    ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)

    filtres = Q()
    acces_national = False

    for ra in ra_qs.select_related("region", "eglise"):
        niveau = getattr(ra, "niveau", None)
        if niveau == "national":
            acces_national = True
            break

        if niveau == "regional" and getattr(ra, "region_id", None):
            eglise_ids = (EgliseLocale.objects
                          .filter(region_id=ra.region_id)
                          .values_list("id", flat=True))
            filtres |= Q(membre__content_type=ct_eglise_locale,
                         membre__object_id__in=eglise_ids)

        if niveau == "local" and getattr(ra, "eglise_id", None):
            filtres |= Q(membre__content_type=ct_eglise_locale,
                         membre__object_id=ra.eglise_id)

    return Q() if acces_national else (filtres if filtres else Q(pk__in=[]))


class IdentificationPasteurListView(VisibilityMixin, GenericListView):
    model = IdentificationPasteur
    form_class = IdentificationPasteurForm
    template_name = "crud/identificationpasteur.html"
    context_object_name = "pasteurs"

    def get_queryset(self):
        from .models import EgliseLocale  # pour la recherche sur l'église
        ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)

        scope_q = scope_q_for_user_membre(self.request.user)

        qs = (
            IdentificationPasteur.objects
            .select_related(
                "membre", "membre__status", "grade", "nationalite"
            )
            .only(
                # IdentificationPasteur
                "id", "matricule", "date_naissance", "lieu_naissance",
                "grade", "date_entree_institut", "date_sortie_institut",
                "date_proposanat", "date_ordination", "nom_pere", "nom_mere",
                "numero_cni_passeport", "nationalite", "email", "contacts",
                "niveau_etude", "domaine_formation", "profession_avant_vocation",
                "declare_cnps", "numero_cnps", "nombre_annee", "nombre_enfant",
                # Membre (champs utiles + GFK)
                "membre__id", "membre__nom", "membre__domicile",
                "membre__contact1", "membre__contact2",
                "membre__content_type", "membre__object_id",
                "membre__date_naissance",
                "membre__status", "membre__status__libelle",
            )
            # Statut 'Pasteur'
            .filter(membre__status__libelle__iexact='Pasteur')
            # Périmètre
            .filter(scope_q)
            .order_by("membre__nom")
        )

        # Recherche libre
        search_query = (self.request.GET.get("q") or "").strip()
        if search_query:
            base_q = (
                Q(membre__nom__icontains=search_query)
                | Q(matricule__icontains=search_query)
                | Q(membre__domicile__icontains=search_query)
                | Q(membre__contact1__icontains=search_query)
                | Q(membre__contact2__icontains=search_query)
                | Q(email__icontains=search_query)
            )

            # Recherche par nom d’église (via GFK)
            eglise_ids = list(
                EgliseLocale.objects
                .filter(nom__icontains=search_query)
                .values_list("id", flat=True)
            )
            cible_q = Q(membre__content_type=ct_eglise_locale,
                        membre__object_id__in=eglise_ids)

            qs = qs.filter(base_q | cible_q)

        return qs

    def get_context_data(self, **kwargs):
        grades_etudiants = ["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"]

        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [
        #     f.name for f in model._meta.fields
        #     if f.name not in ["id", "created_by", "updated_by", "date_creation", "date_modif"]
        # ]
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        # Optionnel : colonnes virtuelles
        # - "Eglise" (affichage de la GFK)
        if "Eglise" not in fields:
            fields.insert(1, "Eglise")
        # - "comparaison_grade" (propriété lisible)
        if "comparaison_grade" not in fields:
            fields.append("comparaison_grade")

        context["fields"] = fields
        context["model_name"] = "Liste des Identifications de Pasteurs"
        context["add_url_name"] = "identificationpasteur_create"
        context["change_url_name"] = "identificationpasteur_update"
        context["delete_url_name"] = "identificationpasteur_delete"
        context["grades_etudiants"] = grades_etudiants
        context["search_query"] = self.request.GET.get("q", "")
        return context


    
# class IdentificationPasteurCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
#     model = IdentificationPasteur
#     form_class = IdentificationPasteurForm
#     template_name = "crud/form.html"
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         context['form_title'] = "Identification d'un Pasteur"
#         context['cancel_url'] = reverse("identificationpasteur_list")
#         return context

class IdentificationPasteurCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = IdentificationPasteur
    form_class = IdentificationPasteurForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.request.GET.get("membre_id")
        if membre_id:
            try:
                membre = Membre.objects.get(id=membre_id)
                initial["membre"] = membre
                initial["date_naissance"] = membre.date_naissance
                initial["lieu_naissance"] = membre.lieu_naissance
            except Membre.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        return reverse("membre_list")



class IdentificationPasteurUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = IdentificationPasteur
    form_class = IdentificationPasteurForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une fiche d'identification"
        context['cancel_url'] = reverse("identificationpasteur_list")
        return context


def delete_identificationpasteur(request, pk):
    identificationpasteur = get_object_or_404(IdentificationPasteur, pk=pk)

    if request.method == 'POST':
        identificationpasteur.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('identificationpasteur_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': identificationpasteur,
        'cancel_url': reverse('identificationpasteur_list'),
    })

def profilepasteur(request, pk):
    identificationpasteur = get_object_or_404(IdentificationPasteur, pk=pk)
    epouse = DossierMariage.objects.filter(pasteur=identificationpasteur)
    enfants = Enfant.objects.filter(pasteur=identificationpasteur)
    sanctions = Sanctions.objects.filter(pasteur=identificationpasteur)
    # Récupérer le ContentType du modèle de la cible
    content_type = ContentType.objects.get_for_model(identificationpasteur.membre.cible)

    # Ensuite filtrer avec content_type + object_id
    total_hommes = Membre.objects.filter(
        civilite='monsieur',
        ecodim=False,
        content_type=content_type,
        object_id=identificationpasteur.membre.cible.id
    ).count()

    total_femmes = Membre.objects.filter(
        civilite__in=['madame', 'mademoiselle'],
        ecodim=False,
        content_type=content_type,
        object_id=identificationpasteur.membre.cible.id
    ).count()

    total_enfants = Membre.objects.filter(
        ecodim=True,
        content_type=content_type,
        object_id=identificationpasteur.membre.cible.id
    ).count()

    fideles = Membre.objects.filter(
        content_type=content_type,
        object_id=identificationpasteur.membre.cible.id
    )

    total_fidel = total_hommes + total_femmes + total_enfants

    context= {
        'identificationpasteur':identificationpasteur,
        'epouse':epouse,
        'enfants':enfants,
        'fideles':fideles,
        'sanctions':sanctions,
        'total_hommes':total_hommes,
        'total_femmes':total_femmes,
        'total_enfants':total_enfants,
        'total_fidel':total_fidel,
    }
    return render(request, 'crud/pasteurprofile.html',context)


# CRUD MODELE dossiermariage

class DossierMariageForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = DossierMariage
        fields = "__all__"

class DossierMariageListView(VisibilityMixin, GenericListView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/epousepasteur.html"
    def get_queryset(self):
        membre_id = self.kwargs.get('membre_id')
        return DossierMariage.objects.filter(membre_id=membre_id)
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        membre_id = self.kwargs.get('membre_id')
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des épouses de pasteur"
        context['add_url_name'] = "dossiermariage_create"
        context['dossiermariage_add_url_name'] = "dossiermariage_create"
        context['dossiermariage_url_name'] = "dossiermariage_list"
        context['change_url_name'] = "dossiermariage_update"
        context['delete_url_name'] = "dossiermariage_delete"
        context['is_dossiermariage'] = True
        context['membre_id'] = membre_id
        return context
    
    
class DossierMariageCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/form.html"
    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            initial['membre'] = membre_id
        return initial
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        context.update({
            'form_title': "Ajouter une responsabilité le membre",
            'cancel_url': reverse('dossiermariage_list', kwargs={'membre_id': membre_id}),
            'membre_id': membre_id,
        })
        return context
    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            form.instance.membre_id = membre_id
        messages.success(self.request, "Responsabilité enregistrée avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('dossiermariage_list', kwargs={'membre_id': self.kwargs['membre_id']})

class DossierMariageUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/form.html"
    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            initial['membre'] = membre_id
        return initial
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        context.update({
            'form_title': "Modifier une responsabilité pour le membre",
            'cancel_url': reverse('dossiermariage_list', kwargs={'membre_id': membre_id}),
            'membre_id': membre_id,
        })
        return context
    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            form.instance.membre_id = membre_id
        messages.success(self.request, "Responsabilité enregistrée avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('dossiermariage_list', kwargs={'membre_id': self.kwargs['membre_id']})


def delete_DossierMariage(request, pk):
    dossiermariage = get_object_or_404(DossierMariage, pk=pk)
    membre_id = dossiermariage.membre.id
    if request.method == 'POST':
        dossiermariage.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('dossiermariage_list', kwargs={'membre_id': membre_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': dossiermariage,
        'cancel_url': reverse('dossiermariage_list', kwargs={'membre_id': membre_id}),
    })

# epousepasteur

class EpousepasteurListView(VisibilityMixin, GenericListView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/list.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        

        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des épouses de pasteurs"
        context['add_url_name'] = "epousepasteur_create"
        context['dossiermariage_url_name'] = "epousepasteur_list"
        context['change_url_name'] = "epousepasteur_update"
        context['delete_url_name'] = "epousepasteur_delete"
        context['is_dossiermariage'] = True

        return context


class EpousepasteurCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.request.GET.get("membre_id")
        if membre_id:
            try:
                membre = Membre.objects.get(id=membre_id)
                initial["membre"] = membre
                initial["date_naissance"] = membre.date_naissance
                initial["contact"] = membre.contact1
                initial["profession"] = membre.fonction
            except Membre.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        return reverse("membre_list")
    

    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     context.update({
    #         'form_title': "Ajouter une épouse de pasteur",
    #         'cancel_url': reverse('epousepasteur_list'),
    #     })
    #     return context
    
class EpousepasteurUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = DossierMariage
    form_class = DossierMariageForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'form_title': "Modifier une épouse de pasteur",
            'cancel_url': reverse('epousepasteur_list'),
        })
        return context

def delete_epousepasteur(request, pk):
    dossiermariage = get_object_or_404(DossierMariage, pk=pk)
    membre_id = dossiermariage.pasteur.id
    if request.method == 'POST':
        dossiermariage.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('epousepasteur_list', kwargs={'membre_id': membre_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': dossiermariage,
        'cancel_url': reverse('epousepasteur_list', kwargs={'membre_id': membre_id}),
    })


# enfant


class EnfantForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Enfant
        fields = "__all__"

class EnfantListView(VisibilityMixin, GenericListView):
    model = Enfant
    form_class = EnfantForm
    template_name = "crud/list.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des enfants de pasteurs"
        context['add_url_name'] = "enfant_create"
        context['Enfant_url_name'] = "enfant_list"
        context['change_url_name'] = "enfant_update"
        context['delete_url_name'] = "enfant_delete"
        context['is_Enfant'] = True

        return context


class EnfantCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Enfant
    form_class = EnfantForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.request.GET.get("membre_id")
        if membre_id:
            try:
                membre = Membre.objects.get(id=membre_id)
                initial["enfant"] = membre
                initial["date_naissance"] = membre.date_naissance
            except Membre.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        return reverse("membre_list")
    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     context.update({
    #         'form_title': "Ajouter un enfant de pasteur",
    #         'cancel_url': reverse('enfant_list'),
    #     })
    #     return context
    
class EnfantUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Enfant
    form_class = EnfantForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'form_title': "Modifier un enfant de pasteur",
            'cancel_url': reverse('enfant_list'),
        })
        return context

def delete_Enfant(request, pk):
    enfant = get_object_or_404(Enfant, pk=pk)
    if request.method == 'POST':
        enfant.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('enfant_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': Enfant,
        'cancel_url': reverse('enfant_list'),
    })


# Ecodim


class EcodimForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Ecodim
        fields = "__all__"
    
    class Media:
        js = ('js/ecodim.js',)


class EcodimListView(VisibilityMixin, GenericListView):
    model = Ecodim
    form_class = EcodimForm
    template_name = "crud/list.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des épouses de pasteur"
        context['add_url_name'] = "ecodim_create"
        context['Ecodim_url_name'] = "ecodim_list"
        context['change_url_name'] = "ecodim_update"
        context['delete_url_name'] = "ecodim_delete"
        context['is_Ecodim'] = True

        return context


class EcodimCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Ecodim
    form_class = EcodimForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.request.GET.get("membre_id")
        if membre_id:
            try:
                membre = Membre.objects.get(id=membre_id)
                initial["membre"] = membre
                initial["lieu_naissance"] = membre.lieu_naissance
                initial["date_naissance"] = membre.date_naissance
            except Membre.DoesNotExist:
                pass
        return initial

    def get_success_url(self):
        return reverse("membre_list")
    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     context.update({
    #         'form_title': "Ajouter un enfant de pasteur",
    #         'cancel_url': reverse('enfant_list'),
    #     })
    #     return context
    
class EcodimUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Ecodim
    form_class = EcodimForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'form_title': "Modifier un enfant de pasteur",
            'cancel_url': reverse('ecodim_list'),
        })
        return context

def delete_Ecodim(request, pk):
    ecodim = get_object_or_404(Ecodim, pk=pk)
    if request.method == 'POST':
        ecodim.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('ecodim_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': ecodim,
        'cancel_url': reverse('ecodim_list'),
    })



# CRUD MODELE Identificationprestagiaire


def get_membre_info(request):
    membre_id = request.GET.get('membre_id')
    try:
        membre = Membre.objects.get(id=membre_id)
        return JsonResponse({
            'date_naissance': membre.date_naissance.strftime('%Y-%m-%d') if membre.date_naissance else ''
        })
    except Membre.DoesNotExist:
        return JsonResponse({'error': 'Membre non trouvé'}, status=404)


class IdentificationprestagiaireForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = IdentificationPasteur
        fields = '__all__'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Filtrer uniquement les membres ayant le statut "Prestagiaire"

        self.fields['membre'].queryset = Membre.objects.filter(status__libelle__iexact="Prestagiaire")

        # Ajout des attributs HTML nécessaires pour le JS
        self.fields['membre'].widget.attrs.update({'class': 'select-membre form-control'})
        self.fields['date_naissance'].widget.attrs.update({'readonly': 'readonly'})
        self.fields['numero_cnps'].widget.attrs.update({'class': 'champ-cnps form-control'})
        self.fields['declare_cnps'].widget.attrs.update({'class': 'form-check-input'})


class IdentificationprestagiaireListView(VisibilityMixin, GenericListView):
    model = IdentificationPasteur
    form_class = IdentificationprestagiaireForm
    template_name = "crud/list.html"
    def get_queryset(self):
        # On récupère seulement les pasteurs avec photo
        return IdentificationPasteur.objects.filter(membre__status__libelle__iexact='Prestagiaire')
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Identifications des Prestagiaires"
        context['add_url_name'] = "identificationprestagiaire_create"
        context['change_url_name'] = "identificationprestagiaire_update"
        context['delete_url_name'] = "identificationprestagiaire_delete"
        return context
    
    
class IdentificationprestagiaireCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = IdentificationPasteur
    form_class = IdentificationprestagiaireForm
    template_name = "crud/form.html"
    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
      
        if membre_id:
            initial['membre'] = membre_id

        return initial
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Identification d'un prestagiaire"
        context['cancel_url'] = reverse("identificationprestagiaire_list")
        return context
    
class IdentificationprestagiaireeditView(GenericCreateView):
    model = IdentificationPasteur
    form_class = IdentificationprestagiaireForm
    template_name = "crud/form.html"
    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        membre_id = self.kwargs.get('membre_id')
        if membre_id:
            initial['membre'] = membre_id

    def get_context_data(self, **kwargs):
        """Passer les infos supplémentaires au template."""
        context = super().get_context_data(**kwargs)
        membre_id = self.kwargs.get('membre_id')
        context.update({
            'form_title': "Identification d'un prestagiaire",
            'cancel_url': reverse('identificationprestagiaire_list'),
            'membre_id': membre_id,
        })
        return context

    # def get_context_data(self, **kwargs):
    #     context = super().get_context_data(**kwargs)
    #     context['form_title'] = "Identification d'un prestagiaire"
    #     context['cancel_url'] = reverse("identificationprestagiaire_list")
    #     return context


class IdentificationprestagiaireUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = IdentificationPasteur
    form_class = IdentificationprestagiaireForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier l'identification un prestagiaire"
        context['cancel_url'] = reverse("identificationprestagiaire_list")
        return context


def delete_identificationprestagiaire(request, pk):
    identificationprestagiaire = get_object_or_404(IdentificationPasteur, pk=pk)

    if request.method == 'POST':
        identificationprestagiaire.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('identificationprestagiaire_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': identificationprestagiaire,
        'cancel_url': reverse('identificationprestagiaire_list'),
    })


# CRUD MODELE Grade

class GradeForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Grade
        fields = "__all__"

class GradeListView(VisibilityMixin, GenericListView):
    model = Grade
    form_class = GradeForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Grades"
        context['add_url_name'] = "grade_create"
        context['change_url_name'] = "grade_update"
        context['delete_url_name'] = "grade_delete"
        return context


class GradeCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Grade
    form_class = GradeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Grade"
        context['cancel_url'] = reverse("grade_list")
        return context

class GradeUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Grade
    form_class = GradeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un grade"
        context['cancel_url'] = reverse("grade_list")
        return context


def delete_grade(request, pk):
    grade = get_object_or_404(Grade, pk=pk)

    if request.method == 'POST':
        grade.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('grade_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': grade,
        'cancel_url': reverse('grade_list'),
    })

# CRUD MODELE sanctions

class SanctionsForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Sanctions
        fields = "__all__"
    

class SanctionsListView(VisibilityMixin, GenericListView):
    model = Sanctions
    form_class = SanctionsForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Sanctions"
        context['add_url_name'] = "sanctions_create"
        context['change_url_name'] = "sanctions_update"
        context['delete_url_name'] = "sanctions_delete"
        return context


class SanctionsCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Sanctions
    form_class = SanctionsForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        pasteur_id = self.kwargs.get('pk') 
        if pasteur_id:
            initial['pasteur'] = pasteur_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une sanction"
        context['cancel_url'] = reverse("sanctions_list")
        return context

class SanctionsUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Sanctions
    form_class = SanctionsForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une sanction"
        context['cancel_url'] = reverse("sanctions_list")
        return context


def delete_Sanctions(request, pk):
    sanctions = get_object_or_404(Sanctions, pk=pk)

    if request.method == 'POST':
        sanctions.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('sanctions_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': sanctions,
        'cancel_url': reverse('sanctions_list'),
    })

# CRUD MODELE obseques

class ObsequesForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Obseques
        fields = "__all__"
    

class ObsequesListView(VisibilityMixin, GenericListView):
    model = Obseques
    form_class = ObsequesForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des décès"
        context['add_url_name'] = "obseques_create"
        context['change_url_name'] = "obseques_update"
        context['delete_url_name'] = "obseques_delete"
        return context


class ObsequesCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Obseques
    form_class = ObsequesForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        pasteur_id = self.kwargs.get('pk') 
        if pasteur_id:
            initial['pasteur'] = pasteur_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un décès"
        context['cancel_url'] = reverse("obseques_list")
        return context

class ObsequesUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Obseques
    form_class = ObsequesForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un décès"
        context['cancel_url'] = reverse("obseques_list")
        return context


def delete_Obseques(request, pk):
    obseques = get_object_or_404(Obseques, pk=pk)

    if request.method == 'POST':
        obseques.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('obseques_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': obseques,
        'cancel_url': reverse('obsequess_list'),
    })



# CRUD MODELE institut

class InstitutForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Institut
        fields = "__all__"

class InstitutListView(VisibilityMixin, GenericListView):
    model = Institut
    form_class = InstitutForm
    template_name = "crud/institut.html"
    context_object_name = "instituts"


    def get_queryset(self):
        queryset = Institut.objects.all()
        # Récupérer la recherche
        search_query = self.request.GET.get("q")
        if search_query:
            queryset = queryset.filter(
                Q(nom__icontains=search_query)
            )
        return queryset
        
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Instituts"
        context['add_url_name'] = "institut_create"
        context['change_url_name'] = "institut_update"
        context['delete_url_name'] = "institut_delete"
        # Garder la valeur de recherche dans le champ
        context["search_query"] = self.request.GET.get("q", "")
        return context


class InstitutCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Institut
    form_class = InstitutForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Institut"
        context['cancel_url'] = reverse("institut_list")
        return context

class InstitutUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Institut
    form_class = InstitutForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Institut"
        context['cancel_url'] = reverse("institut_list")
        return context


def delete_institut(request, pk):
    institut = get_object_or_404(Institut, pk=pk)

    if request.method == 'POST':
        institut.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('institut_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': institut,
        'cancel_url': reverse('institut_list'),
    })


def espaceinstitut(request, pk):
    institut = get_object_or_404(Institut, pk=pk)
    postes = Postes_institut.objects.filter(institut=institut)
    etudiant = Graduation.objects.filter(institut=institut,grade_actuel=True)
    stageecole = StageEcole.objects.filter(institut=institut)
    nombre_etudiant = etudiant.count()

    context= {
        'institut':institut,
        'postes':postes,
        'etudiant':etudiant,
        'stageecole':stageecole,
        'nombre_etudiant':nombre_etudiant,
    }
    return render(request, 'crud/espaceinstitut.html',context)



# CRUD MODELE graduation

def grade_info(request, grade_id):
    try:
        grade = Grade.objects.get(pk=grade_id)
        return JsonResponse({'ecole': grade.ecole})
    except Grade.DoesNotExist:
        return JsonResponse({'ecole': False})
    
class GraduationForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Graduation
        fields = "__all__"

    class Media:
        js = ('js/grade_dynamic.js',)  # le chemin relatif à STATICFILES_DIRS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # exemple : ne montrer que les pasteurs avec grade actuel étudiant
        queryset = Membre.objects.filter(
            identificationpasteur__grade__grade__in=["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"]
        )
        self.fields['pasteur'].queryset = queryset
        # Rendre le champ grade_actuel caché
        self.fields['grade_actuel'].widget = forms.HiddenInput()
        self.fields['grade_actuel'].label = ''  # supprime le label


        # Si un initial est passé qui n'est pas dans le queryset, l'ajouter
        if 'pasteur' in self.initial and self.initial['pasteur'] not in queryset.values_list('id', flat=True):
            self.fields['pasteur'].queryset = queryset | Membre.objects.filter(pk=self.initial['pasteur'])



class GraduationListView(VisibilityMixin, GenericListView):
    model = Graduation
    form_class = GraduationForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Graduations"
        context['add_url_name'] = "graduation_create"
        context['change_url_name'] = "graduation_update"
        context['delete_url_name'] = "graduation_delete"
        return context


# class GraduationCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
#     model = Graduation
#     form_class = GraduationForm
#     template_name = "crud/form.html"
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         context['form_title'] = "Enregistrer un Graduation"
#         context['cancel_url'] = reverse("graduation_list")
#         return context


class GraduationCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Graduation
    form_class = GraduationForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ pasteur si un ID est passé dans l'URL."""
        initial = super().get_initial()
        pasteur_id = self.kwargs.get("pasteur_id")
        if pasteur_id:
            initial["pasteur"] = pasteur_id  # pré-selectionne le pasteur dans le dropdown
        return initial

    def form_valid(self, form):
        # Tu n’as rien à modifier ici pour la pré-selection
        grade = form.cleaned_data.get('grade')
        date_debut = form.cleaned_data.get('date_debut')
        date_fin = form.cleaned_data.get('date_fin')

        try:
            identification = IdentificationPasteur.objects.get(membre=form.cleaned_data.get('pasteur'))
            identification.grade = grade

            # règles liées au grade
            if grade.grade.strip().upper() == "ETUDIANT PASTEUR 1":
                identification.date_entree_institut = date_debut

            if grade.grade.strip().upper() == "PASTEUR FINISSANT":
                identification.date_sortie_institut = date_fin

            if grade.grade.strip().upper() == "PASTEUR PROPOSANT":
                identification.date_proposanat = date_debut

            if grade.grade.strip().upper() == "PASTEUR ORDONNE":
                identification.date_ordination = date_debut

            identification.save()

        except IdentificationPasteur.DoesNotExist:
            form.add_error("pasteur", "Ce pasteur n'a pas encore de fiche d'identification.")
            return self.form_invalid(form)

        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs.get("pasteur_id")
        context.update({
            "form_title": "Enregistrer une Graduation",
            "cancel_url": reverse("graduation_list"),
            "pasteur_id": pasteur_id,
        })
        return context

    def get_success_url(self):
        return reverse("graduation_list")



class GraduationUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Graduation
    form_class = GraduationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Graduation"
        context['cancel_url'] = reverse("graduation_list")
        return context


def delete_graduation(request, pk):
    graduation = get_object_or_404(Graduation, pk=pk)

    if request.method == 'POST':
        graduation.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('graduation_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': graduation,
        'cancel_url': reverse('graduation_list'),
    })




# CRUD MODELE Rencontre

class RencontreForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Rencontre
        fields = "__all__"

class RencontreListView(VisibilityMixin, GenericListView):
    model = Rencontre
    form_class = RencontreForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Rencontres"
        context['add_url_name'] = "rencontre_create"
        context['change_url_name'] = "rencontre_update"
        context['delete_url_name'] = "rencontre_delete"
        context['is_rencontre'] = True
        context['is_kit_rencontre'] = False
        context['kit_rencontre_url_name'] = "kit_rencontre_list"
        context['add_url_name_rencontre'] = "kit_rencontre_create"
        return context


class RencontreCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Rencontre
    form_class = RencontreForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Rencontre"
        context['cancel_url'] = reverse("rencontre_list")
        return context

class RencontreUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Rencontre
    form_class = RencontreForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Rencontre"
        context['cancel_url'] = reverse("rencontre_list")
        return context


def delete_rencontre(request, pk):
    rencontre = get_object_or_404(Rencontre, pk=pk)

    if request.method == 'POST':
        rencontre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('rencontre_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': rencontre,
        'cancel_url': reverse('rencontre_list'),
    })



# CRUD MODELE Inscription

# @require_POST
def membre_add(request):
    if request.method == 'POST':
        form = MembreForm(request.POST)
        if form.is_valid():
            membre = form.save()
            next_url = request.GET.get('next')
            if next_url:
                redirect_url = f"{next_url}?membre_id={membre.id}"
                return redirect(redirect_url)
            return redirect('membre_list')  # ou la page liste membres, etc.
    else:
        form = MembreForm()

    return render(request, 'crud/form.html', {'form': form})


# forms.py
import json
from django import forms


class InscriptionForm(VisibilityFormMixin, DynamicModelForm):
    mode_paiement = forms.ChoiceField(
        choices=[("cash","Espèces"), ("wave","Wave"), ("om","Orange Money"), ("momo","MTN MoMo"), ("card","Carte")],
        label="Mode de paiement",
        required=True
    )
    telephone_paiement = forms.CharField(
        label="Téléphone (paiement mobile)",
        required=False,
        help_text="Format national (ex: 07xxxxxxxx)"
    )
    accepter_conditions = forms.BooleanField(
        label="Je confirme mon paiement",
        required=True
    )

    class Meta:
        model = Inscription
        fields = "__all__"

    class Media:
        js = ("js/inscription.js",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["montant_paye"].disabled = True

        qs = (Rencontre.objects
              .only("id", "type", "lieu", "montant_participation", "date_debut")
              .order_by("-date_debut"))

        self.fields["rencontre"] = forms.ModelChoiceField(
            queryset=qs,
            empty_label="Veuillez sélectionner une rencontre",
            widget=self.fields["rencontre"].widget,
            label=self.fields["rencontre"].label if "rencontre" in self.fields else "Rencontre"
        )

        options = [{"id": r.id, "montant": int(r.montant_participation or 0)} for r in qs]
        self.fields["rencontre"].widget.attrs["data-options"] = json.dumps(options)

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("mode_paiement")
        tel  = cleaned.get("telephone_paiement")
        ren  = cleaned.get("rencontre")

        if not ren:
            return cleaned

        montant_du = int(ren.montant_participation or 0)
        # si la personne a déjà payé partiellement, ajuster ici si besoin

        if mode in {"wave","om","momo"} and not tel:
            self.add_error("telephone_paiement", "Téléphone requis pour le paiement mobile.")

        cleaned["montant_du"] = montant_du
        return cleaned


# class InscriptionForm(VisibilityFormMixin, DynamicModelForm):
#     class Meta:
#         model = Inscription
#         fields = "__all__"

#     # ⬇️ ça inclura /static/js/inscription.js quand tu feras {{ form.media }}
#     class Media:
#         js = ("js/inscription.js",)

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)

#         # Affichage seulement (le modèle recalcule de toute façon)
#         self.fields["montant_paye"].disabled = True  # OK (champ non posté)

#         # Construire la liste des rencontres (affichage lisible)
#         qs = (Rencontre.objects
#               .only("id", "type", "lieu", "montant_participation", "date_debut")
#               .order_by("-date_debut"))

#         # ModelChoiceField avec libellé custom
#         self.fields["rencontre"] = forms.ModelChoiceField(
#             queryset=qs,
#             empty_label="Veuillez sélectionner une rencontre",
#             widget=self.fields["rencontre"].widget,
#             label=self.fields["rencontre"].label if "rencontre" in self.fields else "Rencontre"
#         )

#         # Injecter les montants sous forme JSON dans le widget (utilisé par le JS statique)
#         options = [{"id": r.id, "montant": int(r.montant_participation or 0)} for r in qs]
#         self.fields["rencontre"].widget.attrs["data-options"] = json.dumps(options)

    

class InscriptionListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Inscription
    form_class = InscriptionForm
    template_name = "crud/list.html"


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Inscriptions"
        context['add_url_name'] = "inscription_create"
        context['change_url_name'] = "inscription_update"
        context['delete_url_name'] = "inscription_delete"

        return context
    

class InscriptionDetailView(DetailView):
    model = Inscription
    slug_field = "token"
    slug_url_kwarg = "token"
    template_name = "crud/inscription_detail.html"



from django.db.models import Q, Prefetch
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils.functional import cached_property

# ---- Helper périmètre basé sur RoleAssignment (local/régional/national) ----
def scope_q_for_user_membre(user):
    """
    Construit un Q(...) filtrant sur Inscription via le périmètre du Membre (GFK cible).
    Règles:
      - national : aucun filtre (accès total)
      - régional : membres rattachés aux EglisesLocales de la région
      - local    : membres rattachés à l’EgliseLocale du rôle
    """
    ra_qs = getattr(user, "role_assignments", None)
    if not ra_qs:
        return Q(pk__in=[])

    from .models import EgliseLocale  # adapte si nécessaire
    ct_eglise_locale = ContentType.objects.get_for_model(EgliseLocale)

    filtres = Q()
    acces_national = False

    for ra in ra_qs.select_related("region", "eglise"):
        niveau = getattr(ra, "niveau", None)
        if niveau == "national":
            acces_national = True
            break

        if niveau == "regional" and getattr(ra, "region_id", None):
            eglise_ids = (EgliseLocale.objects
                          .filter(region_id=ra.region_id)
                          .values_list("id", flat=True))
            filtres |= Q(membre__content_type=ct_eglise_locale,
                         membre__object_id__in=eglise_ids)

        if niveau == "local" and getattr(ra, "eglise_id", None):
            filtres |= Q(membre__content_type=ct_eglise_locale,
                         membre__object_id=ra.eglise_id)

    return Q() if acces_national else (filtres if filtres else Q(pk__in=[]))

class ParticipantListView(ListView):
    model = Inscription
    form_class = InscriptionForm
    template_name = "crud/participant.html"
    context_object_name = "object_list"

    @cached_property
    def rencontre_id(self):
        # supporte /participant/<rencontre_id>/  OU  ?rencontre=ID
        return self.kwargs.get("rencontre_id") or self.request.GET.get("rencontre")

    def get_queryset(self):
        scope_q = scope_q_for_user_membre(self.request.user)  # <-- périmètre

        qs = (Inscription.objects
              .select_related("rencontre", "membre", "membre__status")
              .prefetch_related(
                  Prefetch(
                      "repartition_participation_set",
                      queryset=Repartition_participation.objects.select_related(
                          "kit_rencontre", "kit_rencontre__kit"
                      )
                  )
              )
              .only(
                  "id", "a_paye", "montant_paye", "type_paiement", "token",
                  "rencontre__id", "rencontre__type", "rencontre__date_debut", "rencontre__lieu",
                  "membre__id", "membre__nom", "membre__contact1", "membre__contact2",
                  "membre__content_type", "membre__object_id",
                  "membre__status", "membre__status__libelle"
              )
              .filter(scope_q)   # <-- application du périmètre
        )

        if self.rencontre_id:
            qs = qs.filter(rencontre_id=self.rencontre_id)

        # recherche libre ?q=
        q = (self.request.GET.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(membre__nom__icontains=q) |
                Q(membre__contact1__icontains=q) |
                Q(membre__contact2__icontains=q)
            )

        return qs.order_by("-id")

    def generer_qrcode(self, data):
        qr = qrcode.QRCode(version=1, box_size=3, border=1)
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        buffer.seek(0)
        return base64.b64encode(buffer.getvalue()).decode()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Colonnes
        fields = [
            f.name for f in self.model._meta.fields
            if f.name not in ('id', 'created_by', 'updated_by', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut')
        ]
        if "Eglise" not in fields:
            fields.insert(1, "Eglise")
        if "qr_code" not in fields:
            fields.append("qr_code")

        context['fields'] = fields
        context['model_name'] = "Liste des badges"
        context['add_url_name'] = "inscription_create"
        context['change_url_name'] = "inscription_update"
        context['delete_url_name'] = "inscription_delete"
        context['search_query'] = self.request.GET.get("q", "")

        # QR code par inscription (URL propre)
        inscriptions = context['object_list']
        for ins in inscriptions:
            url = reverse("inscription_detail", kwargs={"token": str(ins.token)})
            lien = self.request.build_absolute_uri(url)
            ins.qr_code_base64 = self.generer_qrcode(lien)

        # Statistiques si filtrage par rencontre
        if self.rencontre_id:
            r = getattr(inscriptions.first(), "rencontre", None)
            if r:
                context["stats"] = {
                    "participants": r.nombre_participant,
                    "montant_obtenu": r.montant_obtenu,
                    "montant_participation": getattr(r, "montant_participation", 0),
                    "type": r.type,
                    "date": r.date_debut,
                    "lieu": r.lieu,
                }
        return context


from django.views import View
from django.views.generic import CreateView
from django.http import JsonResponse, Http404

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt

from .paiement import initier_paiement_mobile
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse
import logging

logger = logging.getLogger(__name__)

class InscriptionCreateView(ScopedPermissionRequiredMixin, GenericCreateView):
    model = Inscription
    form_class = InscriptionForm
    template_name = "crud/inscription_form.html"

    def form_valid(self, form):
        with transaction.atomic():
            self.object = form.save(commit=False)
            if hasattr(self.object, "created_by"):
                self.object.created_by = self.request.user
            self.object.save()
            form.save_m2m()

            # --- Normalisation & fallback robustes ---
            mode_raw = form.cleaned_data.get("mode_paiement", "")
            mode = str(mode_raw).strip().lower()            # "cash" / "om" / "momo" / "wave" / "card"…
            tel  = (form.cleaned_data.get("telephone_paiement") or "").strip()

            montant = form.cleaned_data.get("montant_du")
            if montant is None:
                # fallback: reprends depuis la rencontre choisie si le Form n’a pas posé montant_du
                try:
                    r = self.object.rencontre
                    montant = int(r.montant_participation or 0)
                except Exception:
                    montant = 0

            logger.info("Inscription %s | mode=%r (norm=%s) | tel=%r | montant=%s",
                        self.object.pk, mode_raw, mode, tel, montant)

            # --- Branches paiement ---
            if mode == "cash":
                p = Paiement.objects.create(
                    inscription=self.object, mode=Paiement.Mode.CASH,
                    montant=montant, reference=f"CASH-{self.object.pk}"
                )
                p.mark_success("Cash reçu")
                messages.success(self.request,
                                 f"Inscription enregistrée. Paiement de {montant:,} FCFA confirmé (espèces).")
                return redirect("inscription_detail", pk=self.object.pk)

            elif mode in {"wave", "om", "momo"}:
                data = initier_paiement_mobile(self.object, mode, montant, tel)
                p = Paiement.objects.create(
                    inscription=self.object, mode=mode, montant=montant,
                    reference=data.get("reference"), raw_payload=data.get("payload", {})
                )
                messages.info(self.request,
                              "Demande de paiement envoyée sur votre téléphone. Veuillez confirmer.")
                return redirect("paiement_en_attente", ref=p.reference)

            elif mode == "card":
                ref = f"CARD-{self.object.pk}"
                p = Paiement.objects.create(
                    inscription=self.object, mode=mode, montant=montant,
                    reference=ref, raw_payload={"redirect": True}
                )
                return redirect(reverse("paiement_en_attente", kwargs={"ref": ref}))

            # --- Mode non reconnu : log + message + redir detail (sans rollback) ---
            logger.warning("Mode de paiement inconnu: %r (norm=%s) pour inscription %s",
                           mode_raw, mode, self.object.pk)
            messages.error(self.request, "Mode de paiement inconnu.")
            return redirect("inscription_detail", pk=self.object.pk)

def paiement_en_attente(request, ref):
    """Page qui affiche l’état et poll l’API /paiements/<ref>/status/"""
    try:
        p = Paiement.objects.select_related("inscription").get(reference=ref)
    except Paiement.DoesNotExist:
        raise Http404("Paiement introuvable")
    return render(request, "paiements/pending.html", {"p": p})

def paiement_status_api(request, ref):
    try:
        p = Paiement.objects.get(reference=ref)
    except Paiement.DoesNotExist:
        return JsonResponse({"ok": False, "error": "not_found"}, status=404)

    return JsonResponse({
        "ok": True,
        "statut": p.statut,
        "message": p.provider_message,
        "paid_at": p.paid_at.isoformat() if p.paid_at else None,
    })

@method_decorator(csrf_exempt, name="dispatch")
class PaiementWebhookView(View):
    """
    URL appelée par le PSP (Orange/MoMo/…).
    Ici, on lit la référence et on marque success/failed.
    """
    def post(self, request, *args, **kwargs):
        # Exemple générique : adapte au schéma réel du PSP
        try:
            payload = json.loads(request.body.decode("utf-8"))
        except Exception:
            return JsonResponse({"ok": False, "error": "bad_json"}, status=400)

        ref = payload.get("reference")
        status = payload.get("status")  # "success"/"failed"
        message = payload.get("message", "")

        if not ref:
            return JsonResponse({"ok": False, "error": "missing_ref"}, status=400)

        try:
            p = Paiement.objects.select_related("inscription").get(reference=ref)
        except Paiement.DoesNotExist:
            return JsonResponse({"ok": False, "error": "unknown_ref"}, status=404)

        if status == "success":
            p.mark_success(message or "OK")
        elif status == "failed":
            p.mark_failed(message or "FAILED")
        else:
            p.provider_message = message or ""
            p.save(update_fields=["provider_message"])

        return JsonResponse({"ok": True})


class InscriptionCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Inscription
    form_class = InscriptionForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une inscription"
        context['cancel_url'] = reverse("inscription_list")
        return context
    def get_initial(self):
        initial = super().get_initial()
        membre_id = self.request.GET.get('membre_id')
        if membre_id:
            initial['membre'] = membre_id
        return initial
    
class InscriptionUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Inscription
    form_class = InscriptionForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une inscription"
        context['cancel_url'] = reverse("inscription_list")
        return context

def delete_inscription(request, pk):
    inscription = get_object_or_404(Inscription, pk=pk)

    if request.method == 'POST':
        inscription.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('inscription_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': inscription,
        'cancel_url': reverse('inscription_list'),
    })


# CRUD MODELE kit

class KitForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Kit
        fields = "__all__"

class KitListView(VisibilityMixin, GenericListView):
    model = Kit
    form_class = KitForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des kits"
        context['add_url_name'] = "kit_create"
        context['change_url_name'] = "kit_update"
        context['delete_url_name'] = "kit_delete"
        return context


class KitCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Kit
    form_class = KitForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un kit"
        context['cancel_url'] = reverse("kit_list")
        return context

class KitUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Kit
    form_class = KitForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un kit"
        context['cancel_url'] = reverse("kit_list")
        return context

def delete_kit(request, pk):
    kit = get_object_or_404(Kit, pk=pk)

    if request.method == 'POST':
        kit.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('kit_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': kit,
        'cancel_url': reverse('kit_list'),
    })


# CRUD MODELE Kit_rencontre

class Kit_rencontreForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Kit_rencontre
        fields = "__all__"


class Kit_rencontreListView(VisibilityMixin, GenericListView):
    model = Kit_rencontre
    form_class = Kit_rencontreForm
    template_name = "crud/list.html"

    def get_queryset(self):
        rencontre_id = self.kwargs.get('rencontre_id')
        return Kit_rencontre.objects.filter(rencontre_id=rencontre_id)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rencontre_id = self.kwargs.get('rencontre_id')
        fields = [field.name for field in self.model._meta.fields if field.name not in ('id', 'created_by', 'updated_by')]
        context.update({
            'fields': fields,
            'model_name': f"Liste des Kits pour la rencontre {rencontre_id}",
            'add_url_name_rencontre': 'kit_rencontre_create',
            'change_url_name': 'kit_rencontre_update',
            'delete_url_name': 'kit_rencontre_delete',
            'rencontre_id': rencontre_id,
            'is_rencontre': True,
            'is_kit_rencontre': True,
            
        })
        return context

class Kit_rencontreCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Kit_rencontre
    form_class = Kit_rencontreForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        rencontre_id = self.kwargs.get('rencontre_id')
        if rencontre_id:
            initial['rencontre'] = rencontre_id
        return initial

    def get_context_data(self, **kwargs):
        """Passer les infos supplémentaires au template."""
        context = super().get_context_data(**kwargs)
        rencontre_id = self.kwargs.get('rencontre_id')
        context.update({
            'form_title': "Enregistrer un Kit pour la rencontre",
            'cancel_url': reverse('kit_rencontre_list', kwargs={'rencontre_id': rencontre_id}),
            'rencontre_id': rencontre_id,
        })
        return context

    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        rencontre_id = self.kwargs.get('rencontre_id')
        if rencontre_id:
            form.instance.rencontre_id = rencontre_id
        messages.success(self.request, "Kit enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('kit_rencontre_list', kwargs={'rencontre_id': self.kwargs['rencontre_id']})


class Kit_rencontreUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Kit_rencontre
    form_class = Kit_rencontreForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        rencontre_id = self.kwargs.get('rencontre_id')
        if rencontre_id:
            initial['rencontre'] = rencontre_id
        return initial
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        rencontre_id = self.kwargs.get('rencontre_id')
        context.update({
            'form_title': "Modifier un Kit de la rencontre",
            'cancel_url': reverse('kit_rencontre_list', kwargs={'rencontre_id': rencontre_id}),
            'rencontre_id': rencontre_id,
        })
        return context
    
    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        rencontre_id = self.kwargs.get('rencontre_id')
        if rencontre_id:
            form.instance.rencontre_id = rencontre_id
        messages.success(self.request, "Kit enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('kit_rencontre_list', kwargs={'rencontre_id': self.kwargs['rencontre_id']})


def delete_kit_rencontre(request, pk):
    kit_rencontre = get_object_or_404(Kit_rencontre, pk=pk)
    rencontre_id = kit_rencontre.rencontre.id
    if request.method == 'POST':
        kit_rencontre.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('kit_rencontre_list', kwargs={'rencontre_id': rencontre_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': kit_rencontre,
        'cancel_url': reverse('kit_rencontre_list', kwargs={'rencontre_id': rencontre_id}),
    })




# CRUD MODELE repartition_participation

class Repartition_participationForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Repartition_participation
        fields = "__all__"

class Repartition_participationListView(VisibilityMixin, GenericListView):
    model = Repartition_participation
    form_class = Repartition_participationForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste de repartition des participations"
        context['add_url_name'] = "repartition_participation_create"
        context['change_url_name'] = "repartition_participation_update"
        context['delete_url_name'] = "repartition_participation_delete"
        return context


class Repartition_participationCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Repartition_participation
    form_class = Repartition_participationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une repartition de participation"
        context['cancel_url'] = reverse("repartition_participation_list")
        return context

class Repartition_participationUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Repartition_participation
    form_class = Repartition_participationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une repartition de participation"
        context['cancel_url'] = reverse("repartition_participation_list")
        return context


def delete_repartition_participation(request, pk):
    repartition_participation = get_object_or_404(Repartition_participation, pk=pk)

    if request.method == 'POST':
        repartition_participation.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('repartition_participation_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Repartition_participation,
        'cancel_url': reverse('repartition_participation_list'),
    })





# CRUD MODELE Assurance

class AssuranceForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Assurance
        fields = "__all__"

class AssuranceListView(VisibilityMixin, GenericListView):
    model = Assurance
    form_class = AssuranceForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des assurances et mutuelles"
        context['add_url_name'] = "assurance_create"
        context['change_url_name'] = "assurance_update"
        context['delete_url_name'] = "assurance_delete"
        return context


class AssuranceCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Assurance
    form_class = AssuranceForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Assurance"
        context['cancel_url'] = reverse("assurance_list")
        return context

class AssuranceUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Assurance
    form_class = AssuranceForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Assurance"
        context['cancel_url'] = reverse("assurance_list")
        return context


def delete_assurance(request, pk):
    assurance = get_object_or_404(Assurance, pk=pk)

    if request.method == 'POST':
        assurance.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('assurance_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': assurance,
        'cancel_url': reverse('assurance_list'),
    })


# CRUD MODELE Assure

class AssureForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Assure
        fields = "__all__"
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['montant_a_payer'].widget.attrs['readonly'] = True

        # Ajouter un attribut data-options (liste JSON à récupérer côté JS)
        self.fields['assurance'].widget.attrs['data-options'] = [
            {"id": r.id, "montant": r.montant_a_payer or 0}
            for r in Assurance.objects.all()
        ]

class AssureListView(VisibilityMixin, GenericListView):
    model = Assure
    form_class = AssureForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Assurés"
        context['add_url_name'] = "assure_create"
        context['change_url_name'] = "assure_update"
        context['delete_url_name'] = "assure_delete"
        context['is_rencontre'] = False
        context['is_Ayant_droit'] = True
        context['delete_url_name'] = "assure_delete"
        context['kit_assure_url_name'] = "ayant_droit_list"
        context['add_url_name_assure'] = "ayant_droit_create"
        return context


class AssureCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Assure
    form_class = AssureForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Assuré"
        context['cancel_url'] = reverse("assure_list")
        return context

class AssureUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Assure
    form_class = AssureForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Assure"
        context['cancel_url'] = reverse("assure_list")
        return context


def delete_assure(request, pk):
    assure = get_object_or_404(Assure, pk=pk)

    if request.method == 'POST':
        assure.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('assure_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': assure,
        'cancel_url': reverse('assure_list'),
    })





# CRUD MODELE Ayant_droit

class Ayant_droitForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Ayant_droit
        fields = "__all__"


class Ayant_droitListView(VisibilityMixin, GenericListView):
    model = Ayant_droit
    form_class = Ayant_droitForm
    template_name = "crud/list.html"

    def get_queryset(self):
        assure_id = self.kwargs.get('assure_id')
        return Ayant_droit.objects.filter(assure_id=assure_id)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        assure_id = self.kwargs.get('assure_id')

        fields = [field.name for field in self.model._meta.fields if field.name not in ('id', 'created_by', 'updated_by','scope_level','scope_region','scope_eglise','scope_institut')]
        context.update({
            'fields': fields,
            'model_name': f"Liste des ayants droit pour {assure_id}",
            'add_url_name_assure': 'ayant_droit_create',
            'change_url_name': 'ayant_droit_update',
            'delete_url_name': 'ayant_droit_delete',
            'assure_id': assure_id,
            'is_rencontre': False,
            'is_Ayant_droit': True,
            
        })
        return context

class Ayant_droitCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Ayant_droit
    form_class = Ayant_droitForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
        initial = super().get_initial()
        assure_id = self.kwargs.get('assure_id')
        if assure_id:
            initial['assure'] = assure_id
        return initial

    def get_context_data(self, **kwargs):
        """Passer les infos supplémentaires au template."""
        context = super().get_context_data(**kwargs)
        assure_id = self.kwargs.get('assure_id')
        context.update({
            'form_title': "Enregistrer un ayant droit pour l'assuré",
            'cancel_url': reverse('ayant_droit_list', kwargs={'assure_id': assure_id}),
            'assure_id': assure_id,
        })
        return context

    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        assure_id = self.kwargs.get('assure_id')
        if assure_id:
            form.instance.assure_id = assure_id
        messages.success(self.request, "Ayant droit enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('ayant_droit_list', kwargs={'assure_id': self.kwargs['assure_id']})


class Ayant_droitUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Ayant_droit
    form_class = Ayant_droitForm
    template_name = "crud/form.html"
    def get_initial(self):
            """Pré-remplir le champ rencontre si un ID est passé dans l'URL."""
            initial = super().get_initial()
            assure_id = self.kwargs.get('assure_id')
            if assure_id:
                initial['assure'] = assure_id
            return initial
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        assure_id = self.kwargs.get('assure_id')
        context.update({
            'form_title': "Modifier un ayant droit de l'assuré",
            'cancel_url': reverse('ayant_droit_list', kwargs={'assure_id': assure_id}),
            'assure_id': assure_id,
        })
        return context
    def form_valid(self, form):
        """Forcer la liaison du kit à la rencontre passée en paramètre."""
        assure_id = self.kwargs.get('assure_id')
        if assure_id:
            form.instance.assure_id = assure_id
        messages.success(self.request, "Ayant droit enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('ayant_droit_list', kwargs={'assure_id': self.kwargs['assure_id']})

def delete_ayant_droit(request, pk):
    ayant_droit = get_object_or_404(Ayant_droit, pk=pk)
    assure_id = ayant_droit.assure.id
    if request.method == 'POST':
        ayant_droit.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('ayant_droit_list', kwargs={'assure_id': assure_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': ayant_droit,
        'cancel_url': reverse('ayant_droit_list', kwargs={'assure_id': assure_id}),
    })



# CRUD MODELE paiement_assure

# forms.py
import json

class paiement_assureForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Paiement_assure
        fields = "__all__"

    class Media:
        js = ("js/paiement_assurance_dynamic.js",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['montant_a_payer'].widget.attrs['readonly'] = True

        options = [
            {"id": r.id, "montant": int(r.montant_a_payer or 0)}
            for r in Assurance.objects.all().only("id", "montant_a_payer")
        ]
        # ← on sérialise en JSON (string), pas une liste Python
        self.fields['assurance'].widget.attrs['data-options'] = json.dumps(options)


class paiement_assureListView(VisibilityMixin, GenericListView):
    model = Paiement_assure
    form_class = paiement_assureForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des paiement_assures"
        context['add_url_name'] = "paiement_assure_create"
        context['change_url_name'] = "paiement_assure_update"
        context['delete_url_name'] = "paiement_assure_delete"
        return context


class paiement_assureCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Paiement_assure
    form_class = paiement_assureForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un paiement_assure"
        context['cancel_url'] = reverse("paiement_assure_list")
        return context

class paiement_assureUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Paiement_assure
    form_class = paiement_assureForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un paiement_assure"
        context['cancel_url'] = reverse("paiement_assure_list")
        return context

def delete_paiement_assure(request, pk):
    paiement_assure = get_object_or_404(Paiement_assure, pk=pk)

    if request.method == 'POST':
        paiement_assure.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('paiement_assure_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': paiement_assure,
        'cancel_url': reverse('paiement_assure_list'),
    })



# CRUD MODELE amadci

def load_membres(request):
    eglise_id = request.GET.get("eglise")
    membres = Membre.objects.filter(eglise_id=eglise_id).values("id", "nom")
    return JsonResponse(list(membres), safe=False)



class AmadciForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Amadci
        fields = "__all__"

    class Media:
        js = ('js/amadci_dynamic.js',)

    # def __init__(self, *args, **kwargs):
    #     super().__init__(*args, **kwargs)

    #     # Responsable vide par défaut
    #     self.fields['responsable'].queryset = Membre.objects.all()

    #     if 'eglise' in self.data:  # Quand l'utilisateur choisit une église
    #         try:
    #             eglise_id = int(self.data.get('eglise'))
    #             self.fields['responsable'].queryset = Membre.objects.filter(eglise_id=eglise_id)
    #         except (ValueError, TypeError):
    #             pass
    #     elif self.instance.pk:  # Cas modification
    #         self.fields['responsable'].queryset = Membre.objects.filter(eglise=self.instance.eglise)

class AmadciListView(VisibilityMixin, GenericListView):
    model = Amadci
    form_class = AmadciForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des versements AMADCI"
        context['add_url_name'] = "amadci_create"
        context['change_url_name'] = "amadci_update"
        context['delete_url_name'] = "amadci_delete"
        return context

class AmadciCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Amadci
    form_class = AmadciForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un versement AMADCI"
        context['cancel_url'] = reverse("amadci_list")
        return context

class AmadciUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Amadci
    form_class = AmadciForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un versement AMADCI"
        context['cancel_url'] = reverse("amadci_list")
        return context

def delete_Amadci(request, pk):
    amadci = get_object_or_404(Amadci, pk=pk)

    if request.method == 'POST':
        amadci.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('amadci_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': amadci,
        'cancel_url': reverse('amadci_list'),
    })





# CRUD MODELE cnet

def load_membres(request):
    eglise_id = request.GET.get("eglise")
    membres = Membre.objects.filter(eglise_id=eglise_id).values("id", "nom")
    return JsonResponse(list(membres), safe=False)


class CnetForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Cnet
        fields = "__all__"

    class Media:
        js = ('js/cnet_dynamic.js',)

    # def __init__(self, *args, **kwargs):
    #     super().__init__(*args, **kwargs)

    #     # Responsable vide par défaut
    #     self.fields['responsable'].queryset = Membre.objects.none()

    #     if 'eglise' in self.data:  # Quand l'utilisateur choisit une église
    #         try:
    #             eglise_id = int(self.data.get('eglise'))
    #             self.fields['responsable'].queryset = Membre.objects.filter(eglise_id=eglise_id)
    #         except (ValueError, TypeError):
    #             pass
    #     elif self.instance.pk:  # Cas modification
    #         self.fields['responsable'].queryset = Membre.objects.filter(eglise=self.instance.eglise)

class CnetListView(VisibilityMixin, GenericListView):
    model = Cnet
    form_class = CnetForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des versements CNET"
        context['add_url_name'] = "cnet_create"
        context['change_url_name'] = "cnet_update"
        context['delete_url_name'] = "cnet_delete"
        return context

class CnetCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Cnet
    form_class = CnetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un versement CNET"
        context['cancel_url'] = reverse("cnet_list")
        return context

class CnetUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Cnet
    form_class = CnetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un versement CNET"
        context['cancel_url'] = reverse("cnet_list")
        return context

def delete_Cnet(request, pk):
    cnet = get_object_or_404(Cnet, pk=pk)

    if request.method == 'POST':
        cnet.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('cnet_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': cnet,
        'cancel_url': reverse('cnet_list'),
    })





# CRUD MODELE projet

class ProjetForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Projet
        fields = "__all__"

class ProjetListView(VisibilityMixin, GenericListView):
    model = Projet
    form_class = ProjetForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Projets"
        context['add_url_name'] = "projet_create"
        context['change_url_name'] = "projet_update"
        context['delete_url_name'] = "projet_delete"
        return context

class ProjetCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Projet
    form_class = ProjetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un Projet"
        context['cancel_url'] = reverse("projet_list")
        return context

class ProjetUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Projet
    form_class = ProjetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Projet"
        context['cancel_url'] = reverse("projet_list")
        return context

def delete_Projet(request, pk):
    projet = get_object_or_404(Projet, pk=pk)

    if request.method == 'POST':
        projet.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('projet_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Projet,
        'cancel_url': reverse('projet_list'),
    })



# CRUD MODELE cotisation

class CotisationForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Cotisation
        fields = "__all__"
    class Media:
        js=("js/cotisation_dynamic.js",)

class CotisationListView(VisibilityMixin, GenericListView):
    model = Cotisation
    form_class = CotisationForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Cotisations pour obsèques"
        context['add_url_name'] = "cotisation_create"
        context['change_url_name'] = "cotisation_update"
        context['delete_url_name'] = "cotisation_delete"
        return context

class CotisationCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Cotisation
    form_class = CotisationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une Cotisation pour obsèques"
        context['cancel_url'] = reverse("cotisation_list")
        return context

class CotisationUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Cotisation
    form_class = CotisationForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une Cotisation pour obsèques"
        context['cancel_url'] = reverse("cotisation_list")
        return context

def delete_Cotisation(request, pk):
    cotisation = get_object_or_404(Cotisation, pk=pk)

    if request.method == 'POST':
        cotisation.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('cotisation_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': cotisation,
        'cancel_url': reverse('cotisation_list'),
    })


# CRUD MODELE Repartition


# views.py
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404

@login_required
def repartition_cibles(request):
    t = request.GET.get('type')
    data = []
    if t == 'region':
        qs = Region.objects.all()
        for obj in qs:
            data.append({'id': obj.pk, 'text': str(obj)})
    elif t == 'pasteur':
        qs = Membre.objects.filter(status__libelle__iexact='Pasteur').select_related('user')
        for obj in qs:
            # label souhaité : nom du membre (ou autre)
            data.append({'id': obj.pk, 'text': obj.nom})
    elif t == 'assemblee':
        qs = EgliseLocale.objects.all()
        for obj in qs:
            data.append({'id': obj.pk, 'text': obj.nom})
    elif t == 'fidele':
        qs = Membre.objects.all()
        for obj in qs:
            data.append({'id': obj.pk, 'text': obj.nom})
    return JsonResponse({'results': data})

@login_required
def projet_type(request, pk):
    try:
        p = Projet.objects.get(pk=pk)
    except Projet.DoesNotExist:
        return JsonResponse({'typerepartition': ''}, status=404)
    return JsonResponse({'typerepartition': p.typerepartition})


def get_montant_grade(request):
    pasteur_id = request.GET.get("pasteur_id")
    montant = 0
    if pasteur_id:
        try:
            pasteur = IdentificationPasteur.objects.get(membre_id=pasteur_id)
            montant_obj = Montantgrade.objects.get(grade=pasteur.grade)
            montant = montant_obj.montant
        except (IdentificationPasteur.DoesNotExist, Montantgrade.DoesNotExist):
            montant = 0
    
    return JsonResponse({"montant": montant})


class RepartitionForm(VisibilityFormMixin, DynamicModelForm):
    cible = forms.ModelChoiceField(
        queryset=Membre.objects.none(),
        required=True,
        label="Cible",
        widget=forms.Select(attrs={"class": "form-select"})
    )

    class Meta:
        model = Repartition
        fields = ["projet", "type_repartition", "montant"]  # PAS 'cible'
        widgets = {
            "projet": forms.Select(attrs={"class": "form-select"}),
            "type_repartition": forms.Select(attrs={"class": "form-select"}),
            "montant": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
        }
    class Media:
        js=('js/repartition.js',)


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Récupérer type_repartition depuis self.data (POST/AJAX) ou depuis l'instance
        type_repartition = None
        if self.data:
            # self.data est QueryDict ; get renvoie la valeur string
            type_repartition = self.data.get("type_repartition")
        elif self.initial:
            type_repartition = self.initial.get("type_repartition")
        elif self.instance and self.instance.pk:
            type_repartition = self.instance.type_repartition

        # remplir le queryset cible selon type_repartition
        if type_repartition == "region":
            self.fields["cible"].queryset = Region.objects.all()
        elif type_repartition == "pasteur":
            self.fields["cible"].queryset = Membre.objects.filter(status__libelle__iexact="Pasteur")
        elif type_repartition == "assemblee":
            self.fields["cible"].queryset = EgliseLocale.objects.all()
        elif type_repartition == "fidele":
            self.fields["cible"].queryset = Membre.objects.all()
        else:
            self.fields["cible"].queryset = Membre.objects.none()

            
    def save(self, commit=True):
        cible = self.cleaned_data.get("cible")
        print(cible)
        if cible:
            self.instance.content_type = ContentType.objects.get_for_model(cible)
            self.instance.object_id = cible.pk
        else:
            self.instance.content_type = None
            self.instance.object_id = None
        return super().save(commit)



class RepartitionListView(VisibilityMixin, GenericListView):
    model = Repartition
    form_class = RepartitionForm
    template_name = "crud/repartition.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        fields = []

        for field in self.model._meta.fields:
            if field.name in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif', 'content_type', 'parent','scope_level','scope_region','scope_eglise','scope_institut']:
                continue  # on ignore ces champs

            # Mapping des labels personnalisés
            if field.name == "type_repartition":
                fields.append(("type_repartition", "Type Répartition"))
            elif field.name == "object_id":
                fields.append(("object_id", "Cible"))
            else:
                fields.append((field.name, field.verbose_name.title()))

        context["fields"] = fields
        context["model_name"] = "Liste des Répartitions"
        context["add_url_name"] = "repartition_create"
        context["change_url_name"] = "repartition_update"
        context["delete_url_name"] = "repartition_delete"
        return context


class RepartitionContextMixin:
    cancel_url_name = "repartition_list"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        action = "Modifier" if getattr(self, "object", None) else "Enregistrer"
        context["form_title"] = f"{action} une Répartition"
        context["cancel_url"] = reverse(self.cancel_url_name)
        return context


class RepartitionCreateView(RepartitionContextMixin, GenericCreateView):
    model = Repartition
    form_class = RepartitionForm
    template_name = "crud/form.html"


class RepartitionUpdateView(RepartitionContextMixin, GenericUpdateView):
    model = Repartition
    form_class = RepartitionForm
    template_name = "crud/form.html"


def delete_Repartition(request, pk):
    Repartition = get_object_or_404(Repartition, pk=pk)
    if request.method == 'POST':
        Repartition.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('repartition_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': Repartition,
        'cancel_url': reverse('repartition_list'),
    })


# CRUD MODELE Montantgrade

class MontantgradeForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Montantgrade
        fields = "__all__"

class MontantgradeListView(VisibilityMixin, GenericListView):
    model = Montantgrade
    form_class = MontantgradeForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Montants par grade"
        context['add_url_name'] = "montantgrade_create"
        context['change_url_name'] = "montantgrade_update"
        context['delete_url_name'] = "montantgrade_delete"
        return context

class MontantgradeCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Montantgrade
    form_class = MontantgradeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un versement Montantgrade"
        context['cancel_url'] = reverse("montantgrade_list")
        return context

class MontantgradeUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Montantgrade
    form_class = MontantgradeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un versement repartition église"
        context['cancel_url'] = reverse("montantgrade_list")
        return context

def delete_Montantgrade(request, pk):
    montantgrade = get_object_or_404(Montantgrade, pk=pk)
    if request.method == 'POST':
        montantgrade.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('montantgrade_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': montantgrade,
        'cancel_url': reverse('montantgrade_list'),
    })


# CRUD MODELE versementProjet


def get_montant_repartition(request):
    repartition_id = request.GET.get("repartition_id")
    montant = 0
    if repartition_id:
        try:
            repartition = Repartition.objects.get(id=repartition_id)
            montant = repartition.montant
        except Repartition.DoesNotExist:
            montant = 0
    return JsonResponse({"montant": montant})




class VersementProjetForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = VersementProjet
        fields = "__all__"


    class Media:
        js = ('js/VersementProjet_dynamic.js',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


        # Rendre le champ montant, mois et annee  en lecture seule (facultatif)
        if 'montant' in self.fields:
            self.fields['montant'].widget.attrs['readonly'] = True
        if 'mois' in self.fields:
            self.fields['mois'].widget.attrs['readonly'] = True
        if 'annee' in self.fields:
            self.fields['annee'].widget.attrs['readonly'] = True

    def clean(self):
        cleaned_data = super().clean()
        repartition = cleaned_data.get("repartition")
        annee = cleaned_data.get("annee")
        mois = cleaned_data.get("mois")

        if repartition and annee and mois:
            qs = VersementProjet.objects.filter(
                repartition=repartition, annee=annee, mois=mois
            )
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)  # éviter de bloquer lors de l’update

            if qs.exists():
                raise forms.ValidationError(
                    f"Un versement existe déjà pour {repartition} en {mois}/{annee}."
                )

        return cleaned_data

class VersementProjetListView(VisibilityMixin, GenericListView):
    model = VersementProjet
    form_class = VersementProjetForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des versements de projet"
        context['add_url_name'] = "versementprojet_create"
        context['change_url_name'] = "versementprojet_update"
        context['delete_url_name'] = "versementprojet_delete"
        return context

class VersementProjetCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = VersementProjet
    form_class = VersementProjetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un versement de projet"
        context['cancel_url'] = reverse("versementprojet_list")
        return context

class VersementProjetUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = VersementProjet
    form_class = VersementProjetForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un versement de projet"
        context['cancel_url'] = reverse("versementprojet_list")
        return context

def delete_VersementProjet(request, pk):
    versementProjet = get_object_or_404(VersementProjet, pk=pk)
    if request.method == 'POST':
        versementProjet.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('versementprojet_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': versementProjet,
        'cancel_url': reverse('versementprojet_list'),
    })


# CRUD MODELE dime

def load_pasteurs(request):
    eglise_id = request.GET.get("eglise")
    pasteurs = Membre.objects.filter(
        eglise_id=eglise_id, status__libelle__iexact="Pasteur"
    ).values("id", "nom")
    return JsonResponse(list(pasteurs), safe=False)


class DimeForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Dime
        fields = "__all__"

    class Media:
        js = ('js/dime_dynamic.js',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Filtrer uniquement les membres pasteurs
        self.fields['pasteur'].queryset = Membre.objects.filter(status__libelle__iexact="Pasteur")

class DimeListView(VisibilityMixin, GenericListView):
    model = Dime
    form_class = DimeForm
    template_name = "crud/list.html"


    def get_context_data(self, **kwargs):

        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des dîmes"
        context['add_url_name'] = "dime_create"
        context['change_url_name'] = "dime_update"
        context['delete_url_name'] = "dime_delete"
        return context


class DimeCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Dime
    form_class = DimeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une dîme"
        context['cancel_url'] = reverse("dime_list")
        return context

class DimeUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Dime
    form_class = DimeForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une dîme"
        context['cancel_url'] = reverse("dime_list")
        return context


def delete_dime(request, pk):
    dime = get_object_or_404(Dime, pk=pk)

    if request.method == 'POST':
        dime.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('dime_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': dime,
        'cancel_url': reverse('dime_list'),
    })


from django.http import JsonResponse
from .models import District


def decoupage_tree(request):
    data = []

    for district in District.objects.all():
        district_node = {
            "text": district.nom,
            "nodes": []
        }

        for region in district.regions.all():
            region_node = {
                "text": region.nom,
                "nodes": []
            }

            for dept in region.departements.all():
                dept_node = {
                    "text": dept.nom,
                    "nodes": []
                }

                for subdiv in dept.subdivisions.all():
                    subdiv_node = {
                        "text": f"{subdiv.nom} ({subdiv.get_type_display()})",
                        "nodes": []
                    }

                    for village in subdiv.villages.all():
                        subdiv_node["nodes"].append({
                            "text": village.nom
                        })

                    dept_node["nodes"].append(subdiv_node)

                region_node["nodes"].append(dept_node)

            district_node["nodes"].append(region_node)

        data.append(district_node)

    return JsonResponse(data, safe=False)


def decoupage_page(request):
    return render(request, "crud/decoupage_admin.html")



# CRUD MODELE postes_institut

class Postes_institutForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Postes_institut
        fields = "__all__"

class Postes_institutListView(VisibilityMixin, GenericListView):
    model = Postes_institut
    form_class = Postes_institutForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Postes_instituts"
        context['add_url_name'] = "postes_institut_create"
        context['change_url_name'] = "postes_institut_update"
        context['delete_url_name'] = "postes_institut_delete"
        return context


class Postes_institutCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Postes_institut
    form_class = Postes_institutForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        institut_id = self.kwargs.get('pk')  # récupère l'ID passé dans l'URL
        if institut_id:
            initial['institut'] = institut_id  # Django accepte l'ID pour pré-selection
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        institut_id = self.kwargs.get('pk')
        context.update({
            'form_title': "Ajouter un poste à l'institut",
            'cancel_url': reverse('espaceinstitut_list', kwargs={'pk': self.kwargs.get('pk')}),  # ou autre URL
            'institut_id': institut_id,
        })
        return context

    def get_success_url(self):
        return reverse('espaceinstitut_list', kwargs={'pk': self.kwargs.get('pk')})


class Postes_institutUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Postes_institut
    form_class = Postes_institutForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un Postes_institut"
        context['cancel_url'] = reverse("postes_institut_list")
        return context


def delete_Postes_institut(request, pk):
    postes_institut = get_object_or_404(Postes_institut, pk=pk)

    if request.method == 'POST':
        postes_institut.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('postes_institut_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': postes_institut,
        'cancel_url': reverse('postes_institut_list'),
    })



# CRUD MODELE mesdepartements

class MesdepartementsForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Mesdepartements
        fields = "__all__"

class MesdepartementsListView(VisibilityMixin, GenericListView):
    model = Mesdepartements
    form_class = MesdepartementsForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des departementss"
        context['add_url_name'] = "mesdepartements_create"
        context['change_url_name'] = "mesdepartements_update"
        context['delete_url_name'] = "mesdepartements_delete"
        return context


class MesdepartementsCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Mesdepartements
    form_class = MesdepartementsForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un departement"
        context['cancel_url'] = reverse("mesdepartements_list")
        return context

class MesdepartementsUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Mesdepartements
    form_class = MesdepartementsForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un departement"
        context['cancel_url'] = reverse("mesdepartements_list")
        return context


def delete_Mesdepartements(request, pk):
    mesdepartements = get_object_or_404(Mesdepartements, pk=pk)

    if request.method == 'POST':
        mesdepartements.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('mesdepartements_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': mesdepartements,
        'cancel_url': reverse('mesdepartements_list'),
    })

# CRUD MODELE listedepartement

class ListedepartementForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Listedepartement
        fields = "__all__"

class ListedepartementListView(VisibilityMixin, GenericListView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        # fields = [field.name for field in model._meta.fields if field.name != 'id' and field.name != 'created_by' and field.name != 'updated_by' and field.name != 'date_creation' and field.name != 'date_modif']  # ignore 'id' si tu veux
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des departementss"
        context['add_url_name'] = "listedepartement_create"
        context['change_url_name'] = "listedepartement_update"
        context['delete_url_name'] = "listedepartement_delete"
        return context


class ListedepartementCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un departement"
        context['cancel_url'] = reverse("listedepartement_list")
        return context

class ListedepartementUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Listedepartement
    form_class = ListedepartementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un departement"
        context['cancel_url'] = reverse("listedepartement_list")
        return context


def delete_Listedepartement(request, pk):
    listedepartement = get_object_or_404(Listedepartement, pk=pk)

    if request.method == 'POST':
        listedepartement.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('listedepartement_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': listedepartement,
        'cancel_url': reverse('listedepartement_list'),
    })


# CRUD MODELE Personnel_EEADCI


from django.views.decorators.http import require_GET

@require_GET
@login_required
def lieux_de_travail_api(request):
    """
    Renvoie une liste JSON de lieux de travail filtrés.

    Params:
      - service: ID du Service_eeadci (prioritaire)
      - eglise:  ID de l'église (filtre LT par église)
      - region:  ID de la région (filtre LT par région)
      - type:    'medical' | 'educatif' | 'ecclesiastique' (optionnel)
      - q:       recherche plein texte sur le nom

    Règles:
      1) Si 'service' est fourni, on filtre d'abord par service_id.
      2) Si 'eglise' est fourni, filtre par église; sinon si 'region' est fourni, filtre par région.
      3) Sinon, fallback sur niveau='national'.
      4) type et q optionnels.
    """
    service_id = request.GET.get("service")
    eglise_id  = request.GET.get("eglise")
    region_id  = request.GET.get("region")
    type_filter = request.GET.get("type")  # 'medical' | 'educatif' | 'ecclesiastique'
    q = (request.GET.get("q") or "").strip()

    qs = (LieuDeTravail.objects
          .select_related("service", "eglise", "region"))

    if service_id:
        qs = qs.filter(service_id=service_id)

    if eglise_id:
        qs = qs.filter(eglise_id=eglise_id)
    elif region_id:
        qs = qs.filter(region_id=region_id)
    else:
        # ni église ni région ⇒ remonte les LT nationaux par défaut
        qs = qs.filter(niveau="national")

    if type_filter:
        qs = qs.filter(type=type_filter)

    if q:
        qs = qs.filter(Q(nom__icontains=q))

    qs = qs.order_by("nom")[:200]  # limite défensive

    data = [{"id": lt.id, "nom": (lt.nom or "Sans nom")} for lt in qs]
    return JsonResponse(data, safe=False)


def ajax_fonctions_par_service(request):
    service_id = request.GET.get('service')
    fonctions = []
    if service_id:
        fonctions = fonctionpersonnel.objects.filter(service_id=service_id).values('id', 'fonction')
    return JsonResponse(list(fonctions), safe=False)



class ServiceSelect(forms.Select):
    """Ajoute data-niveau="{{ service.niveau }}" sur chaque option du <select service>."""
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        try:
            if value:
                pk = getattr(value, "value", value)
                svc = self.choices.queryset.get(pk=pk)
                option["attrs"]["data-niveau"] = getattr(svc, "niveau", "") or ""
        except Exception:
            pass
        return option


class Personnel_eeadciForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Personnel_EEADCI
        fields = "__all__"
        widgets = {
            # expose data-niveau pour le JS (optionnel mais pratique)
            "service": ServiceSelect(attrs={"data-role": "service-field"}),
        }

    class Media:
        js = ('js/Personnel_eeadci_dynamic.js',)

    # ------- helpers -------
    def _get_bound_or_initial_id(self, field_name, instance_attr=None):
        """
        Renvoie l'ID "sélectionné" pour un champ (priorité au POST/GET si bound, sinon initial/instance).
        """
        if self.is_bound:
            v = self.data.get(self.add_prefix(field_name)) or self.data.get(field_name)
            if v:
                return int(v) if str(v).isdigit() else v
        # initial explicite ?
        if field_name in self.initial and self.initial[field_name]:
            return self.initial[field_name]
        # instance.*
        if instance_attr and getattr(self.instance, instance_attr, None):
            return getattr(self.instance, instance_attr)
        if hasattr(self.instance, field_name + "_id"):
            return getattr(self.instance, field_name + "_id")
        return None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Par défaut : rendre les champs éditables
        for k in ("nom", "contact", "domicile"):
            if k in self.fields:
                self.fields[k].widget.attrs["readonly"] = False

        if "n_cnps" in self.fields:
            self.fields["n_cnps"].widget.attrs["data_span"] = "full"

        # Balises robustes pour le JS
        if "status" in self.fields:
            self.fields["status"].widget.attrs.update({"data-role": "status-control"})
        if "eglise" in self.fields:
            self.fields["eglise"].widget.attrs.update({"data-role": "eglise-field"})
        if "region" in self.fields:
            self.fields["region"].widget.attrs.update({"data-role": "region-field"})
        for k in ("lieu_de_travail", "lieu_travail", "lieudetravail"):
            if k in self.fields:
                self.fields[k].widget.attrs.update({"data-role": "lt-field"})
                self._lt_field_name = k  # mémorise le nom réel du champ
                break

        # Pré-remplissage si membre
        if getattr(self.instance, "estmembre", False) and getattr(self.instance, "membre", None):
            if "nom" in self.fields:
                self.fields["nom"].initial = getattr(self.instance.membre, "nom", "")
                self.fields["nom"].widget.attrs["readonly"] = True
            if "contact" in self.fields:
                self.fields["contact"].initial = getattr(self.instance.membre, "contact1", "")
                self.fields["contact"].widget.attrs["readonly"] = True
            if "domicile" in self.fields:
                self.fields["domicile"].initial = getattr(self.instance.membre, "domicile", "")
                self.fields["domicile"].widget.attrs["readonly"] = True

        # ---------- Pré-filtrage serveur du queryset de lieudetravail ----------
        # On lit (service, region, eglise) depuis POST si bound; sinon initial/instance
        service_id = self._get_bound_or_initial_id("service", "service_id")
        region_id  = self._get_bound_or_initial_id("region", "region_id")
        eglise_id  = self._get_bound_or_initial_id("eglise", "eglise_id")

        if hasattr(self, "_lt_field_name"):
            lt_field = self.fields[self._lt_field_name]
            lt_qs = LieuDeTravail.objects.all()

            if service_id:
                svc = Service_eeadci.objects.filter(pk=service_id).only("id", "niveau").first()
                niveau = getattr(svc, "niveau", None)

                if niveau == "national":
                    lt_qs = lt_qs.filter(status="national")
                elif niveau == "regional":
                    # si pas de région choisie ⇒ aucun LT proposé (évite incohérences)
                    lt_qs = lt_qs.filter(region_id=region_id) if region_id else LieuDeTravail.objects.none()
                elif niveau == "local":
                    # si pas d'église choisie ⇒ aucun LT
                    lt_qs = lt_qs.filter(eglise_id=eglise_id) if eglise_id else LieuDeTravail.objects.none()
                else:
                    # si niveau inconnu, on ne propose rien pour forcer l'utilisateur à corriger
                    lt_qs = LieuDeTravail.objects.none()
            else:
                # Sans service sélectionné, on ne sait pas le scope → rien
                lt_qs = LieuDeTravail.objects.none()

            lt_field.queryset = lt_qs

    def clean(self):
        cleaned_data = super().clean()

        estchretien = cleaned_data.get("estchretien")
        estmembre   = cleaned_data.get("estmembre")
        membre      = cleaned_data.get("membre")
        nom         = cleaned_data.get("nom")
        contact     = cleaned_data.get("contact")
        service     = cleaned_data.get("service")
        fonction    = cleaned_data.get("fonction")
        region      = cleaned_data.get("region")
        eglise      = cleaned_data.get("eglise")
        lieudetrav  = cleaned_data.get("lieudetravail") or \
                      cleaned_data.get("lieu_travail") or \
                      cleaned_data.get("lieu_de_travail")

        # 1) Règle: estchretien=False ⇒ estmembre=False (forcer et informer)
        if estchretien is False and estmembre:
            # on force la cohérence côté form
            cleaned_data["estmembre"] = False
            self.add_error("estmembre", "Impossible d’indiquer 'membre' si vous n’êtes pas chrétien. Le champ a été désactivé.")

        # 2) Unicité logique (tu l’avais déjà — conservé)
        if cleaned_data.get("estmembre") and membre:
            if Personnel_EEADCI.objects.filter(
                membre=membre, service=service, fonction=fonction
            ).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError(
                    f"Ce membre est déjà enregistré comme personnel dans le service {service} avec la fonction {fonction}."
                )
        elif not cleaned_data.get("estmembre"):
            if Personnel_EEADCI.objects.filter(
                nom=nom, contact=contact, service=service, fonction=fonction
            ).exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError(
                    "Un personnel non-membre avec ce nom, contact, service et fonction existe déjà."
                )

        # 3) Cohérence service ↔ lieudetravail (côté formulaire)
        if service and lieudetrav:
            niveau = getattr(service, "niveau", None)
            errors = {}

            if niveau == "national":
                if getattr(lieudetrav, "status", None) != "national":
                    errors[self._lt_field_name] = "Sélectionnez un lieu de travail de niveau national pour ce service."
            elif niveau == "regional":
                if not region:
                    errors["region"] = "La région est requise pour un service régional."
                elif getattr(lieudetrav, "region_id", None) != getattr(region, "id", None):
                    errors[self._lt_field_name] = "Le lieu de travail doit appartenir à la région sélectionnée."
            elif niveau == "local":
                if not eglise:
                    errors["eglise"] = "L’église est requise pour un service local."
                elif getattr(lieudetrav, "eglise_id", None) != getattr(eglise, "id", None):
                    errors[self._lt_field_name] = "Le lieu de travail doit appartenir à l’église sélectionnée."

            if errors:
                raise forms.ValidationError(errors)

        return cleaned_data


# class Personnel_eeadciForm(VisibilityFormMixin, DynamicModelForm):
#     class Meta:
#         model = Personnel_EEADCI
#         fields = "__all__"

#     class Media:
#         js = ('js/Personnel_eeadci_dynamic.js',)

#     def __init__(self, *args, **kwargs):
#         super().__init__(*args, **kwargs)

#         # Par défaut : rendre les champs éditables
#         for k in ("nom", "contact", "domicile"):
#             if k in self.fields:
#                 self.fields[k].widget.attrs["readonly"] = False

#         if "n_cnps" in self.fields:
#             self.fields["n_cnps"].widget.attrs["data_span"] = "full"

#         # --- Balises robustes pour le JS
#         if "status" in self.fields:
#             self.fields["status"].widget.attrs.update({"data-role": "status-control"})
#         if "eglise" in self.fields:
#             self.fields["eglise"].widget.attrs.update({"data-role": "eglise-field"})
#         if "region" in self.fields:
#             self.fields["region"].widget.attrs.update({"data-role": "region-field"})
#         # Le nom varie selon tes modèles → on couvre 3 variantes
#         for k in ("lieu_de_travail", "lieu_travail", "lieudetravail"):
#             if k in self.fields:
#                 self.fields[k].widget.attrs.update({"data-role": "lt-field"})
#                 break

#         # Pré-remplissage si membre
#         if getattr(self.instance, "estmembre", False) and getattr(self.instance, "membre", None):
#             if "nom" in self.fields:
#                 self.fields["nom"].initial = getattr(self.instance.membre, "nom", "")
#                 self.fields["nom"].widget.attrs["readonly"] = True
#             if "contact" in self.fields:
#                 self.fields["contact"].initial = getattr(self.instance.membre, "contact1", "")
#                 self.fields["contact"].widget.attrs["readonly"] = True
#             if "domicile" in self.fields:
#                 self.fields["domicile"].initial = getattr(self.instance.membre, "domicile", "")
#                 self.fields["domicile"].widget.attrs["readonly"] = True

#     def clean(self):
#         cleaned_data = super().clean()
#         estmembre = cleaned_data.get("estmembre")
#         membre    = cleaned_data.get("membre")
#         nom       = cleaned_data.get("nom")
#         contact   = cleaned_data.get("contact")
#         service   = cleaned_data.get("service")
#         fonction  = cleaned_data.get("fonction")

#         if estmembre and membre:
#             if Personnel_EEADCI.objects.filter(
#                 membre=membre, service=service, fonction=fonction
#             ).exclude(pk=self.instance.pk).exists():
#                 raise forms.ValidationError(
#                     f"Ce membre est déjà enregistré comme personnel dans le service {service} avec la fonction {fonction}."
#                 )
#         elif not estmembre:
#             if Personnel_EEADCI.objects.filter(
#                 nom=nom, contact=contact, service=service, fonction=fonction
#             ).exclude(pk=self.instance.pk).exists():
#                 raise forms.ValidationError(
#                     "Un personnel non-membre avec ce nom, contact, service et fonction existe déjà."
#                 )
#         return cleaned_data


class Personnel_eeadciListView(VisibilityMixin, GenericListView):
    model = Personnel_EEADCI
    form_class = Personnel_eeadciForm
    template_name = "crud/personneleeadci.html"
    context_object_name = "personnels"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste du personnel EEADCI"
        context['add_url_name'] = "personnel_eeadci_create"
        context['change_url_name'] = "personnel_eeadci_update"
        context['delete_url_name'] = "personnel_eeadci_delete"
        return context

class Personnel_eeadciCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Personnel_EEADCI
    form_class = Personnel_eeadciForm
    template_name = "crud/form_lieu_travail.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un agent EEADCI"
        context['cancel_url'] = reverse("personnel_eeadci_list")
        return context
    
    def form_valid(self, form):
        instance = form.save(commit=False)
        if instance.estmembre and instance.membre:
            # Copier automatiquement les infos du membre
            instance.nom = instance.membre.nom
            instance.contact = instance.membre.contact1
            instance.domicile = instance.membre.domicile
        return super().form_valid(form)

class Personnel_eeadciUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Personnel_EEADCI
    form_class = Personnel_eeadciForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un agent EEADCI"
        context['cancel_url'] = reverse("personnel_eeadci_list")
        return context
    
    def form_valid(self, form):
        instance = form.save(commit=False)
        if instance.estmembre and instance.membre:
            # Copier automatiquement les infos du membre
            instance.nom = instance.membre.nom
            instance.contact = instance.membre.contact1
            instance.domicile = instance.membre.domicile
        return super().form_valid(form)

def delete_Personnel_eeadci(request, pk):
    personnel_eeadci = get_object_or_404(Personnel_EEADCI, pk=pk)
    if request.method == 'POST':
        personnel_eeadci.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('personnel_eeadci_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': personnel_eeadci,
        'cancel_url': reverse('personnel_eeadci_list'),
    })




# CRUD MODELE lieudetravail

class LieuDeTravailForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = LieuDeTravail
        fields = "__all__"

    class Media:
        # OK avec du JS "vanilla" (pas besoin de charger jQuery avant)
        js = ('js/lieu_de_travail_dynamic.js',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Balises robustes pour le JS
        self.fields['niveau'].initial = self.instance.niveau or 'national'
        self.fields["niveau"].widget.attrs.update({"data-role": "status-control"})
        self.fields["eglise"].widget.attrs.update({"data-role": "eglise-field"})
        self.fields["region"].widget.attrs.update({"data-role": "region-field"})
        
    def clean(self):
        cleaned = super().clean()
        status = (cleaned.get("niveau") or "").lower()
        eglise = cleaned.get("eglise")
        region = cleaned.get("region")

        if status == "local":
            if not eglise:
                raise forms.ValidationError("Pour un niveau Local, l’église est obligatoire.")
            # on tolère region vide, mais on l’efface si présent
            cleaned["region"] = None

        elif status in ("regional", "régional"):
            if not region:
                raise forms.ValidationError("Pour un niveau Régional, la région est obligatoire.")
            cleaned["eglise"] = None

        else:  # national ou vide
            cleaned["eglise"] = None
            cleaned["region"] = None

        return cleaned



class LieuDeTravailListView(VisibilityMixin, GenericListView):
    model = LieuDeTravail
    form_class = LieuDeTravailForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle LieuDeTravail (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]


        context['fields'] = fields
        context['model_name'] = "Liste des LieuDeTravails"
        context['add_url_name'] = "lieudetravail_create"
        context['change_url_name'] = "lieudetravail_update"
        context['delete_url_name'] = "lieudetravail_delete"
        return context


class LieuDeTravailCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = LieuDeTravail
    form_class = LieuDeTravailForm
    template_name = "crud/form_lieu_travail.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un lieu de travail"
        context['cancel_url'] = reverse("lieudetravail_list")
        return context

class LieuDeTravailUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = LieuDeTravail
    form_class = LieuDeTravailForm
    template_name = "crud/form_lieu_travail.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un lieu de travail"
        context['cancel_url'] = reverse("lieudetravail_list")
        return context


def delete_LieuDeTravail(request, pk):
    lieudetravail = get_object_or_404(LieuDeTravail, pk=pk)

    if request.method == 'POST':
        lieudetravail.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('lieudetravail_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': lieudetravail,
        'cancel_url': reverse('lieudetravail_list'),
    })



# CRUD MODELE service_eeadci

class Service_eeadciForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Service_eeadci
        fields = "__all__"


class Service_eeadciListView(VisibilityMixin, GenericListView):
    model = Service_eeadci
    form_class = Service_eeadciForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle Service_eeadci (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]


        context['fields'] = fields
        context['model_name'] = "Liste des services EEADCI"
        context['add_url_name'] = "service_eeadci_create"
        context['change_url_name'] = "service_eeadci_update"
        context['delete_url_name'] = "service_eeadci_delete"
        return context


class Service_eeadciCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Service_eeadci
    form_class = Service_eeadciForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un détail de lieu de travail"
        context['cancel_url'] = reverse("service_eeadci_list")
        return context

class Service_eeadciUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Service_eeadci
    form_class = Service_eeadciForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un détail de lieu de travail"
        context['cancel_url'] = reverse("service_eeadci_list")
        return context


def delete_Service_eeadci(request, pk):
    service_eeadci = get_object_or_404(Service_eeadci, pk=pk)

    if request.method == 'POST':
        service_eeadci.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('service_eeadci_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': service_eeadci,
        'cancel_url': reverse('service_eeadci_list'),
    })

# CRUD MODELE motifmouvement

class MotifMouvementForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = MotifMouvement
        fields = "__all__"


class MotifMouvementListView(VisibilityMixin, GenericListView):
    model = MotifMouvement
    form_class = MotifMouvementForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle MotifMouvement (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]

        context['fields'] = fields
        context['model_name'] = "Liste des motifs de mouvement"
        context['add_url_name'] = "motifmouvement_create"
        context['change_url_name'] = "motifmouvement_update"
        context['delete_url_name'] = "motifmouvement_delete"
        return context


class MotifMouvementCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = MotifMouvement
    form_class = MotifMouvementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un motif de mouvement"
        context['cancel_url'] = reverse("motifmouvement_list")
        return context

class MotifMouvementUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = MotifMouvement
    form_class = MotifMouvementForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un motif de mouvement"
        context['cancel_url'] = reverse("motifmouvement_list")
        return context


def delete_MotifMouvement(request, pk):
    motifmouvement = get_object_or_404(MotifMouvement, pk=pk)

    if request.method == 'POST':
        motifmouvement.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('motifmouvement_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': motifmouvement,
        'cancel_url': reverse('motifmouvement_list'),
    })

# CRUD MODELE fonctionpersonnel

class fonctionpersonnelForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = fonctionpersonnel
        fields = "__all__"


class fonctionpersonnelListView(VisibilityMixin, GenericListView):
    model = fonctionpersonnel
    form_class = fonctionpersonnelForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle fonctionpersonnel (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]


        context['fields'] = fields
        context['model_name'] = "Liste des détails des lieux de travail"
        context['add_url_name'] = "fonctionpersonnel_create"
        context['change_url_name'] = "fonctionpersonnel_update"
        context['delete_url_name'] = "fonctionpersonnel_delete"
        return context


class fonctionpersonnelCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = fonctionpersonnel
    form_class = fonctionpersonnelForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un détail de lieu de travail"
        context['cancel_url'] = reverse("fonctionpersonnel_list")
        return context

class fonctionpersonnelUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = fonctionpersonnel
    form_class = fonctionpersonnelForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un détail de lieu de travail"
        context['cancel_url'] = reverse("fonctionpersonnel_list")
        return context


def delete_fonctionpersonnel(request, pk):
    fonction = get_object_or_404(fonctionpersonnel, pk=pk)

    if request.method == 'POST':
        fonction.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('fonctionpersonnel_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': fonction,
        'cancel_url': reverse('fonctionpersonnel_list'),
    })




# CRUD MODELE detaillieudetravail

class DetailLieuDeTravailForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = DetailLieuDeTravail
        fields = "__all__"


class DetailLieuDeTravailListView(VisibilityMixin, GenericListView):
    model = DetailLieuDeTravail
    form_class = DetailLieuDeTravailForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle DetailLieuDeTravail (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]


        context['fields'] = fields
        context['model_name'] = "Liste des détails des lieux de travail"
        context['add_url_name'] = "detaillieudetravail_create"
        context['change_url_name'] = "detaillieudetravail_update"
        context['delete_url_name'] = "detaillieudetravail_delete"
        return context


class DetailLieuDeTravailCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = DetailLieuDeTravail
    form_class = DetailLieuDeTravailForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un détail de lieu de travail"
        context['cancel_url'] = reverse("detaillieudetravail_list")
        return context

class DetailLieuDeTravailUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = DetailLieuDeTravail
    form_class = DetailLieuDeTravailForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un détail de lieu de travail"
        context['cancel_url'] = reverse("detaillieudetravail_list")
        return context


def delete_DetailLieuDeTravail(request, pk):
    detaillieudetravail = get_object_or_404(DetailLieuDeTravail, pk=pk)

    if request.method == 'POST':
        detaillieudetravail.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('detaillieudetravail_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': detaillieudetravail,
        'cancel_url': reverse('detaillieudetravail_list'),
    })


# CRUD MODELE ville

class VilleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Ville
        fields = "__all__"


class VilleListView(VisibilityMixin, GenericListView):
    model = Ville
    form_class = VilleForm
    template_name = "crud/champmission.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle Ville (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]

        # On ajoute manuellement les relations utiles
        fields += ["continent"]

        # labels lisibles
        labels = {
            "continent": "Continent",
            "pays": "Pays",
            "nom": "Ville"
        }
        # tableau (field, label) que ton template utilise déjà
        context['fields'] = [(field, labels.get(field, field.title())) for field in fields]
        
        context['model_name'] = "Liste des Villes"
        context['add_url_name'] = "ville_create"
        context['change_url_name'] = "ville_update"
        context['delete_url_name'] = "ville_delete"
        return context


class VilleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Ville
    form_class = VilleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une Ville de mission"
        context['cancel_url'] = reverse("ville_list")
        return context

class VilleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Ville
    form_class = VilleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une Ville de mission"
        context['cancel_url'] = reverse("ville_list")
        return context


def delete_Ville(request, pk):
    ville = get_object_or_404(Ville, pk=pk)

    if request.method == 'POST':
        ville.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('ville_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': ville,
        'cancel_url': reverse('ville_list'),
    })



# CRUD MODELE eglisemissionnaire

class EgliseMissionnaireForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = EgliseMissionnaire
        fields = "__all__"


class EgliseMissionnaireListView(VisibilityMixin, GenericListView):
    model = EgliseMissionnaire
    form_class = EgliseMissionnaireForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        # champs directs du modèle EgliseMissionnaire (hors meta comme id, created_by...)
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]


        context['fields'] = fields
        context['model_name'] = "Liste des Eglises missionnaires"
        context['add_url_name'] = "eglisemissionnaire_create"
        context['change_url_name'] = "eglisemissionnaire_update"
        context['delete_url_name'] = "eglisemissionnaire_delete"
        return context


class EgliseMissionnaireCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = EgliseMissionnaire
    form_class = EgliseMissionnaireForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une église missionnaire"
        context['cancel_url'] = reverse("eglisemissionnaire_list")
        return context

class EgliseMissionnaireUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = EgliseMissionnaire
    form_class = EgliseMissionnaireForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une église missionnaire"
        context['cancel_url'] = reverse("eglisemissionnaire_list")
        return context


def delete_EgliseMissionnaire(request, pk):
    eglisemissionnaire = get_object_or_404(EgliseMissionnaire, pk=pk)

    if request.method == 'POST':
        eglisemissionnaire.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('eglisemissionnaire_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': eglisemissionnaire,
        'cancel_url': reverse('eglisemissionnaire_list'),
    })




import geopandas as gpd
import folium

# Charger le GeoJSON

gdf = gpd.read_file("gestion/static/cote_ivoire_admin.geojson")


# Créer la carte centrée sur la Côte d’Ivoire
carte = folium.Map(location=[7.5, -5.5], zoom_start=7)


# views.py
import json
from django.shortcuts import render
from django.conf import settings
import os

def carte_ci(request):
    geojson_path = os.path.join(settings.BASE_DIR, "gestion/static/cote_ivoire_admin.geojson")
    with open(geojson_path, "r", encoding="utf-8") as f:
        geojson_data = json.load(f)

    context = {
        "geojson_data": json.dumps(geojson_data)  # on passe en JSON à la template
    }
    return render(request, "carte.html", context)


# ============================Module patrimoine================================#

# CRUD MODELE patrimoine
class TypeBienSelect(forms.Select):
    """
    Ajoute data-categorie et data-immobilier sur chaque <option>.
    Le form injecte: widget.typebien_meta = { "pk": {"categorie": ..., "immobilier": True/False} }
    """
    typebien_meta: dict = None

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)

        # Pas d’enrichissement sur l’option vide
        try:
            if value in (None, ""):
                return option
        except Exception:
            pass

        # Récupérer la pk réelle (ModelChoiceIteratorValue ou pk brut)
        try:
            pk = getattr(value, "value", value)
        except Exception:
            pk = value

        meta = (getattr(self, "typebien_meta", {}) or {}).get(str(pk))
        if meta:
            option.setdefault("attrs", {})
            option["attrs"]["data-categorie"] = meta["categorie"]
            option["attrs"]["data-immobilier"] = "1" if meta["immobilier"] else "0"

        return option

# forms.py
from django import forms
from django.core.exceptions import ValidationError

class PatrimoineForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Patrimoine
        fields = "__all__"
        widgets = {
            "type_bien": TypeBienSelect(),
        }

    class Media:
        js = ("js/patrimoine_dynamic.js",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if "type_bien" in self.fields:
            qs = TypeBien.objects.only("pk", "categorie", "est_immobilier", "nom")
            self.fields["type_bien"].queryset = qs
            widget = self.fields["type_bien"].widget
            if isinstance(widget, TypeBienSelect):
                widget.typebien_meta = {
                    str(tb.pk): {"categorie": tb.categorie, "immobilier": tb.est_immobilier}
                    for tb in qs
                }

        # balises data-role (recommandé pour la robustesse du JS)
        mark = lambda key, role: self.fields[key].widget.attrs.update({"data-role": role}) if key in self.fields else None
        mark("type_bien",      "patr-type-bien")
        mark("status",         "patr-status")
        mark("superficie_m2",  "patr-superficie")
        mark("localite",       "patr-localite")
        mark("titre_propriete","patr-titre")
        mark("autre_titre",    "patr-autre-titre")
        mark("type_batiment",  "patr-type-bat")
        mark("niveau",         "patr-niveau")
        mark("etat_bien",      "patr-etat-bien")
        mark("etat_batiment",  "patr-etat-bat")
        mark("commentaire",    "patr-commentaire")

    def clean(self):
        data        = super().clean()   # <- dans un Form, c'est bien un dict (cleaned_data)
        status      = data.get("status")            # 'IMMOBILIER' | 'MOBILIER'
        type_bien   = data.get("type_bien")         # FK -> TypeBien
        categorie   = (type_bien.categorie if type_bien else "") or ""
        type_bat    = data.get("type_batiment")
        niveau      = data.get("niveau")

        # sécuriser niveau (peut arriver en string vide)
        if niveau in ("", None):
            niveau = None
        elif isinstance(niveau, str) and niveau.isdigit():
            niveau = int(niveau)
        data["niveau"] = niveau if niveau is not None else 0  # garder une valeur cohérente

        BUILDING = {"LIEU_CULTE", "ECOLE", "ETABLISSEMENT_SANITAIRE", "MAGASIN"}

        # 1) Bien MOBILIER ou catégorie "non-bâtiment/terrain" => on nettoie les champs immobiliers
        if status == "MOBILIER" or categorie not in ({"TERRAIN"} | BUILDING):
            # Nettoyage "soft": effacer les champs qui n'ont pas de sens pour ce cas
            if "type_batiment" in self.fields:   data["type_batiment"]  = None
            if "niveau" in self.fields:          data["niveau"]         = 0
            if "etat_batiment" in self.fields:   data["etat_batiment"]  = None
            if "superficie_m2" in self.fields:   data["superficie_m2"]  = None
            # localite: on la laisse telle quelle (à toi de décider si tu veux l'effacer aussi)
            return data

        # 2) TERRAIN
        if categorie == "TERRAIN":
            # Exemples de règles: localité requise (adapte à ton métier)
            if not data.get("localite"):
                self.add_error("localite", "La localité est requise pour un terrain.")
            # Si tu veux rendre la superficie obligatoire:
            # if not data.get("superficie_m2"):
            #     self.add_error("superficie_m2", "La superficie est requise pour un terrain.")
            # Champs bâtiment: on s'assure qu'ils sont vidés
            if "type_batiment" in self.fields: data["type_batiment"] = None
            if "niveau" in self.fields:        data["niveau"]        = 0
            if "etat_batiment" in self.fields: data["etat_batiment"] = None
            return data

        # 3) BÂTIMENTS
        if categorie in BUILDING:
            if not type_bat:
                self.add_error("type_batiment", "Le type de bâtiment est requis.")
            if (type_bat == "IMMEUBLE") and not niveau:
                self.add_error("niveau", "Le nombre d’étages est requis pour un immeuble.")
            # Terrain: s'assurer qu'ils sont vidés
            if "superficie_m2" in self.fields: data["superficie_m2"] = None
            return data

        # 4) AUTRES (INSTRUMENT, ENERGIE, AUTRE) → rien de plus côté form
        return data



class PatrimoineListView(VisibilityMixin, GenericListView):
    model = Patrimoine
    form_class = PatrimoineForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste du Patrimoine"
        context['add_url_name'] = "patrimoine_create"
        context['change_url_name'] = "patrimoine_update"
        context['delete_url_name'] = "patrimoine_delete"
        return context


class PatrimoineCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Patrimoine
    form_class = PatrimoineForm
    template_name = "crud/form_patrimoine.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un bien du patrimoine"
        context['cancel_url'] = reverse("patrimoine_list")
        return context


class PatrimoineUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Patrimoine
    form_class = PatrimoineForm
    template_name = "crud/form_lieu_travail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un bien du patrimoine"
        context['cancel_url'] = reverse("patrimoine_list")
        return context


def delete_Patrimoine(request, pk):
    patrimoine = get_object_or_404(Patrimoine, pk=pk)

    if request.method == 'POST':
        patrimoine.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('patrimoine_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': patrimoine,
        'cancel_url': reverse('patrimoine_list'),
    })



# CRUD MODELE typebien

class TypeBienForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = TypeBien
        fields = "__all__"

class TypeBienListView(VisibilityMixin, GenericListView):
    model = TypeBien
    form_class = TypeBienForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste de type bien"
        context['add_url_name'] = "typebien_create"
        context['change_url_name'] = "typebien_update"
        context['delete_url_name'] = "typebien_delete"
        return context


class TypeBienCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = TypeBien
    form_class = TypeBienForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un type bien"
        context['cancel_url'] = reverse("typebien_list")
        return context


class TypeBienUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = TypeBien
    form_class = TypeBienForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un type bien"
        context['cancel_url'] = reverse("typebien_list")
        return context


def delete_TypeBien(request, pk):
    typebien = get_object_or_404(TypeBien, pk=pk)

    if request.method == 'POST':
        typebien.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('typebien_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': typebien,
        'cancel_url': reverse('typebien_list'),
    })



# CRUD MODELE logementpasteur

class LogementPasteurForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = LogementPasteur
        fields = "__all__"

class LogementPasteurListView(VisibilityMixin, GenericListView):
    model = LogementPasteur
    form_class = LogementPasteurForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des logements des pasteurs"
        context['add_url_name'] = "logementpasteur_create"
        context['change_url_name'] = "logementpasteur_update"
        context['delete_url_name'] = "logementpasteur_delete"
        return context


class LogementPasteurCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = LogementPasteur
    form_class = LogementPasteurForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un logement"
        context['cancel_url'] = reverse("logementpasteur_list")
        return context


class LogementPasteurUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = LogementPasteur
    form_class = LogementPasteurForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un logement"
        context['cancel_url'] = reverse("logementpasteur_list")
        return context


def delete_LogementPasteur(request, pk):
    logementpasteur = get_object_or_404(LogementPasteur, pk=pk)

    if request.method == 'POST':
        logementpasteur.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('logementpasteur_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': logementpasteur,
        'cancel_url': reverse('logementpasteur_list'),
    })



# CRUD MODELE stageecole

class StageEcoleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = StageEcole
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # ✅ Filtrer uniquement les pasteurs avec grade "ETUDIANT PASTEUR 1" ou "ETUDIANT PASTEUR 2"
        self.fields['pasteur'].queryset = IdentificationPasteur.objects.filter(
            grade__grade__in=["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"]
        )

class StageEcoleListView(VisibilityMixin, GenericListView):
    model = StageEcole
    form_class = StageEcoleForm
    template_name = "crud/stageecole.html"
    context_object_name = "stageecoles"
    
    def get_queryset(self):
        # Filtrer uniquement les StageEcole dont le pasteur a le grade actuel étudiant
        queryset = super().get_queryset()
        queryset = queryset.filter(
            pasteur__grade__grade__in=["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"]
        )
        return queryset
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste de type bien"
        context['add_url_name'] = "stageecole_create"
        context['change_url_name'] = "stageecole_update"
        context['delete_url_name'] = "stageecole_delete"
        return context




class StageEcoleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = StageEcole
    form_class = StageEcoleForm
    template_name = "crud/form.html"


    def get_initial(self):
        initial = super().get_initial()
        pasteur_id = self.kwargs.get('pasteur_id')
        institut_id = self.request.GET.get('institut_id')  # ✅ via query string

        if pasteur_id:
            initial['pasteur'] = pasteur_id
        if institut_id:
            initial['institut'] = institut_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs.get('pasteur_id')
        institut_id = self.request.GET.get('institut_id')  # ✅ idem
        context.update({
            'form_title': "Enregistrer un stage école",
            'cancel_url': reverse('stageecole_list', kwargs={'pasteur_id': pasteur_id}),
            'pasteur_id': pasteur_id,
            'institut_id': institut_id,
            'grades_etudiants': ["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"],
        })
        return context

    
    def form_valid(self, form):
        """Forcer la liaison du stage au pasteur passé en paramètre."""
        pasteur_id = self.kwargs.get('pasteur_id')
        if pasteur_id:
            form.instance.pasteur = IdentificationPasteur.objects.get(pk=pasteur_id)  # ✅ correction
        messages.success(self.request, "Stage école enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        """Redirection après enregistrement."""
        return reverse('stageecole_list', kwargs={'pasteur_id': self.kwargs['pasteur_id']})



class StageEcoleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = StageEcole
    form_class = StageEcoleForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ pasteur si un ID est passé dans l'URL."""
        initial = super().get_initial()
        pasteur_id = self.kwargs.get('pasteur_id')
        if pasteur_id:
            initial['pasteur'] = pasteur_id  # ✅ Django comprendra que c'est l'ID
        return initial

    def get_context_data(self, **kwargs):
        grades_etudiants = ["ETUDIANT PASTEUR 1", "ETUDIANT PASTEUR 2"]
        context = super().get_context_data(**kwargs)
        # pasteur_id = self.kwargs.get('pasteur_id')
        pasteur_id = None
        if hasattr(self, 'object') and self.object:
            pasteur_id = self.object.pasteur.id
        context.update({
            'form_title': "Enregistrer un stage école",
            'cancel_url': reverse('stageecole_list', kwargs={'pasteur_id': pasteur_id}) if pasteur_id else '#',
            'pasteur_id': pasteur_id,
            'grades_etudiants' : grades_etudiants,
        })
        return context
        
    def form_valid(self, form):
        # self.object est déjà le stage en cours
        # Le pasteur est déjà lié dans self.object.pasteur
        messages.success(self.request, "Stage école enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        pasteur_id = self.object.pasteur.id  # self.object est le stage modifié
        return reverse('stageecole_list', kwargs={'pasteur_id': pasteur_id})


def delete_StageEcole(request, pk):
    stagescole = get_object_or_404(StageEcole, pk=pk)

    if request.method == 'POST':
        stagescole.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('stagescole_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': stagescole,
        'cancel_url': reverse('stageecole_list'),
    })




# CRUD MODELE RapportStage

class RapportStageForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = RapportStage
        fields = "__all__"


class RapportStageListView(VisibilityMixin, GenericListView):
    model = RapportStage
    form_class = RapportStageForm
    template_name = "crud/rapportstage.html"


    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        stageecole_id = self.kwargs.get('stageecole_id')
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des rapports de stage école"
        context['add_url_name'] = "rapportstage_create"
        context['change_url_name'] = "rapportstage_update"
        context['delete_url_name'] = "rapportstage_delete"
        context['stageecole_id'] = stageecole_id
        return context


class RapportStageCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = RapportStage
    form_class = RapportStageForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ pasteur si un ID est passé dans l'URL."""
        initial = super().get_initial()
        stageecole_id = self.kwargs.get('stageecole_id')
        if stageecole_id:
            initial['stageecole'] = stageecole_id  # ✅ Django comprendra que c'est l'ID
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # pasteur_id = self.kwargs.get('pasteur_id')
        stageecole_id = None
        if hasattr(self, 'object') and self.object:
            stageecole_id = self.object.stageecole.id
        context.update({
            'form_title': "Enregistrer un stage école",
            'cancel_url': reverse('rapportstage_list', kwargs={'stageecole_id': stageecole_id}) if stageecole_id else '#',
            'stageecole_id': stageecole_id,

        })
        return context
        
    def form_valid(self, form):
        # self.object est déjà le stage en cours
        # Le pasteur est déjà lié dans self.object.pasteur
        messages.success(self.request, "Stage école enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('rapportstage_list', kwargs={'stageecole_id': self.kwargs['stageecole_id']})


class RapportStageUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = RapportStage
    form_class = RapportStageForm
    template_name = "crud/form.html"

    def get_initial(self):
        """Pré-remplir le champ pasteur si un ID est passé dans l'URL."""
        initial = super().get_initial()
        stageecole_id = self.kwargs.get('stageecole_id')
        if stageecole_id:
            initial['stageecole'] = stageecole_id  # ✅ Django comprendra que c'est l'ID
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # pasteur_id = self.kwargs.get('pasteur_id')
        stageecole_id = self.kwargs.get('stageecole_id')
        context.update({
            'form_title': "Enregistrer un stage école",
            'cancel_url': reverse('rapportstage_list', kwargs={'stageecole_id': stageecole_id}) if stageecole_id else '#',
            'stageecole_id': stageecole_id,

        })
        return context
        
    def form_valid(self, form):
        # self.object est déjà le stage en cours
        # Le pasteur est déjà lié dans self.object.pasteur
        messages.success(self.request, "Stage école enregistré avec succès.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('rapportstage_list', kwargs={'stageecole_id': self.kwargs['stageecole_id']})



def delete_RapportStage(request, pk):
    rapportstage = get_object_or_404(RapportStage, pk=pk)

    if request.method == 'POST':
        rapportstage.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('rapportstage_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': rapportstage,
        'cancel_url': reverse('rapportstage_list'),
    })


def telecharger_rapport_stage(request, stage_id):
    # Récupérer le rapport associé au stage
    rapport = get_object_or_404(RapportStage, stage__id=stage_id)

    # Rediriger vers le fichier pour téléchargement
    if rapport.fichier:
        response = redirect(rapport.fichier.url)
        return response
    else:
        return HttpResponse("Aucun fichier de rapport disponible pour ce stage.", status=404)
    

# CRUD MODELE document

class DocumentForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Document
        fields = "__all__"

class DocumentListView(VisibilityMixin, GenericListView):
    model = Document
    form_class = DocumentForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des types de documents"
        context['add_url_name'] = "document_create"
        context['change_url_name'] = "document_update"
        context['delete_url_name'] = "document_delete"
        return context


class DocumentCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Document
    form_class = DocumentForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un type de document"
        context['cancel_url'] = reverse("document_list")
        return context


class DocumentUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Document
    form_class = DocumentForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un type de document"
        context['cancel_url'] = reverse("document_list")
        return context


def delete_Document(request, pk):
    document = get_object_or_404(Document, pk=pk)

    if request.method == 'POST':
        document.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('document_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': document,
        'cancel_url': reverse('document_list'),
    })

# CRUD MODELE documentdemande

def document_info(request, pk):
    doc = get_object_or_404(Document, pk=pk)

    # 👉 À terme, stocke ça dans Document (JSONField “variables_requises”).
    # Pour démarrer, on mappe par nom :
    mapping = {
        "ATTESTATION DE TRAVAIL": [],  # tout en BDD
        "ATTESTATION DE CONGES": ["champ_date1", "champ_date2"],
        "ORDRE DE MISSION": ["champ_date1", "champ_date2", "champ_texte1", "champ_texte2"],  # destination/objet
        "AUTORISATION DE SORTIE": ["champ_date1", "champ_date2"],
        "BULLETIN DE SALAIRE": ["champ_date1"],  # par ex. mois/année
    }

    key = (doc.nom or "").strip().upper()
    show = mapping.get(key, [])
    return JsonResponse({"show": show, "required": show})

class DocumentDemandeForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = DocumentDemande
        fields = ["document", "champ_date1", "champ_date2", "champ_texte1", "champ_texte2","champ_fichier"]  # adapte à ton modèle

    class Media:
        js = ("js/document_demande.js",)

        
class DocumentDemandeListView(VisibilityMixin, GenericListView):
    model = DocumentDemande
    form_class = DocumentDemandeForm
    template_name = "crud/demande.html"
    context_object_name = "demandes"

    def get_queryset(self):
        pasteur_id = self.kwargs["pasteur_id"]
        return DocumentDemande.objects.filter(pasteur_id=pasteur_id).order_by("-date_demande")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs["pasteur_id"]
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context.update({
            'fields': fields,
            'model_name': "Liste des demandes de documents",
            'add_url_name': "documentdemande_create",
            'change_url_name': "documentdemande_update",
            'delete_url_name': "documentdemande_delete",
            'pasteur_id': pasteur_id
        })
        return context


class DocumentDemandeCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = DocumentDemande
    form_class = DocumentDemandeForm
    template_name = "crud/form.html"

    def form_valid(self, form):
        pasteur_id = self.kwargs["pasteur_id"]
        form.instance.pasteur_id = pasteur_id  # 🔗 lie automatiquement la demande au pasteur
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs["pasteur_id"]
        context.update({
            'form_title': "Enregistrer une demande document",
            'cancel_url': reverse("documentdemande_list", kwargs={'pasteur_id': pasteur_id})
        })
        return context

    def get_success_url(self):
        return reverse("documentdemande_list", kwargs={'pasteur_id': self.kwargs["pasteur_id"]})


class DocumentDemandeUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = DocumentDemande
    form_class = DocumentDemandeForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        pasteur_id = self.kwargs["pasteur_id"]
        context.update({
            'form_title': "Modifier une demande document",
            'cancel_url': reverse("documentdemande_list", kwargs={'pasteur_id': pasteur_id})
        })
        return context

    def get_success_url(self):
        return reverse("documentdemande_list", kwargs={'pasteur_id': self.kwargs["pasteur_id"]})


def delete_DocumentDemande(request, pk):
    documentdemande = get_object_or_404(DocumentDemande, pk=pk)
    pasteur_id = documentdemande.pasteur_id  # 🔗 récupère automatiquement le pasteur

    if request.method == 'POST':
        documentdemande.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('documentdemande_list', kwargs={'pasteur_id': pasteur_id}))

    return render(request, 'crud/confirm_delete.html', {
        'object': documentdemande,
        'cancel_url': reverse('documentdemande_list', kwargs={'pasteur_id': pasteur_id}),
    })


# def generer_document(request, demande_id):
#     demande = DocumentDemande.objects.select_related("pasteur", "document").get(pk=demande_id)
#     pasteur = demande.pasteur
#     document_modele = demande.document

#     # Charger le modèle Word depuis la base
#     fichier_modele = document_modele.template.path  # FileField donne .path
#     doc = DocxDocument(fichier_modele)

#     # Variables dynamiques (tu peux enrichir selon les cas)
#     variables = {
#         # Informations de base du pasteur
#         "{{ nom_complet }}": f"{pasteur.membre.nom}",
#         "{{ matricule }}": getattr(pasteur, "matricule", ""),
#         "{{ fonction }}": getattr(pasteur, "fonction", "Pasteur"),
#         "{{ lieu_affectation }}": demande.champ_texte1,
#         "{{ date_entree }}": pasteur.date_entree.strftime("%d/%m/%Y") if getattr(pasteur, "date_entree", None) else "",

#         # Dates générales
#         "{{ date_du_jour }}": datetime.today().strftime("%d %B %Y"),
#         "{{ date_debut }}": "",   # Pour congés, mission, sortie (date de début)
#         "{{ date_fin }}": "",     # Pour congés, mission, sortie (date de retour/fin)

#         # Données spécifiques à certains documents
#         "{{ destination }}": "",       # Destination (mission, sortie)
#         "{{ motif_mission }}": "",     # Motif (ex: évangélisation, formation…)
#         "{{ adresse_mission }}": "",   # Adresse précise (mission)
#         "{{ type_document }}": "",     # Carte pastorale, autorisation, certificat…

#         # Signataire
#         "{{ signataire_nom }}": "",        # Nom du signataire (souvent Administrateur Général ou SG BEN)
#         "{{ signataire_fonction }}": "",   # Fonction du signataire

#         # Ampliation
#         "{{ AMPLIATION }}": "",   # Liste formatée (ajoutée en bas du document)

#         # Salaire et travail (bulletins, attestations travail)
#         "{{ montant_salaire }}": "",   # Montant du bulletin de salaire
#         "{{ periode_salaire }}": "",   # Période du bulletin (ex: "Juin 2025")

#         # Assemblée (pour attestation existence assemblée locale)
#         "{{ nom_assemblee }}": "",     # Nom de l’assemblée locale
#         "{{ lieu_assemblee }}": "",    # Lieu de l’assemblée locale

#         # CNPS (non-affiliation)
#         "{{ mutuelle }}": "MIUPADCI",  # Mutuelle alternative si précisé
#     }


#     # Remplacement dans paragraphes
#     for paragraph in doc.paragraphs:
#         for run in paragraph.runs:
#             for placeholder, value in variables.items():
#                 if placeholder in run.text:
#                     print(placeholder)
#                     print(run.text)

#                     run.text = run.text.replace(placeholder, value)

#     # Remplacement aussi dans les tableaux
#     for table in doc.tables:
#         for row in table.rows:
#             for cell in row.cells:
#                 for paragraph in cell.paragraphs:
#                     for run in paragraph.runs:
#                         for placeholder, value in variables.items():
#                             if placeholder in run.text:
#                                 run.text = run.text.replace(placeholder, value)


#     # Construire le bloc d’ampliation si nécessaire
#     ampliation_block = ""
#     if document_modele.get_ampliation_list():
#         ampliation_block = "\n".join([f"- {dest}" for dest in document_modele.get_ampliation_list()])

#     # Ajouter la variable spéciale
#     variables["{{ AMPLIATION }}"] = ampliation_block

#     # Télécharger
#     safe_name = pasteur.membre.nom.replace(" ", "_")
#     response = HttpResponse(
#         content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
#     )
#     response['Content-Disposition'] = f'attachment; filename={document_modele.nom}_{safe_name}.docx'
#     doc.save(response)
#     return response


from docxtpl import DocxTemplate

def generer_document(request, demande_id):
    demande = DocumentDemande.objects.select_related("pasteur", "document").get(pk=demande_id)
    pasteur = demande.pasteur
    document_modele = demande.document

    # Charger le modèle Word depuis la base
    fichier_modele = document_modele.template.path
    doc = DocxTemplate(fichier_modele)

    # Construire l’ampliation
    ampliation_block = ""
    if document_modele.get_ampliation_list():
        ampliation_block = "\n".join([f"- {dest}" for dest in document_modele.get_ampliation_list()])

    affectation_actuelle = pasteur.membre.affectations_pasteur.filter(date_fin__isnull=True).first()
    fonction = (
        affectation_actuelle.poste.fonct
        if affectation_actuelle and affectation_actuelle.poste
        else "Pasteur"
    )

    temple = (
        getattr(pasteur.membre.cible, "nom", "")
        if pasteur.membre and pasteur.membre.cible
        else ""
    )

    lieu_affectation = (
        affectation_actuelle.eglise.localite.localite.nom
        if affectation_actuelle
        and affectation_actuelle.eglise
        and affectation_actuelle.eglise.localite
        and affectation_actuelle.eglise.localite.localite
        else ""
    )


    # Variables dynamiques
    variables = {
        "nom_complet": pasteur.membre.nom if pasteur and pasteur.membre else "",
        "matricule": getattr(pasteur, "matricule", ""),
        "fonction": fonction.title(),
        "temple": temple.title(),
        "lieu_affectation": lieu_affectation.title(),
        "date_entree": pasteur.date_entree_institut.strftime("%d/%m/%Y") if getattr(pasteur, "date_entree_institut", None) else "",
        "date_du_jour": datetime.datetime.today().strftime("%d %B %Y"),

        # Dates spécifiques (congé, mission, sortie…)
        "date_debut": getattr(demande, "champ_date1", ""),
        "date_fin": getattr(demande, "champ_date2", ""),

        # Données spécifiques
        "destination": getattr(demande, "champ_texte1", ""),
        "motif_mission": getattr(demande, "champ_texte2", ""),
        "adresse_mission": getattr(demande, "champ_texte3", ""),
        "type_document": document_modele.nom,

        # Signataire
        "signataire_nom": "Pasteur KAMBIRE Souleymane",
        "signataire_fonction": "Administrateur Général",

        # Ampliation
        "AMPLIATION": ampliation_block,

        # Salaire et travail
        "montant_salaire": getattr(demande, "champ_nombre1", ""),
        "periode_salaire": getattr(demande, "champ_texte4", ""),

        # Assemblée locale
        "nom_assemblee": getattr(demande, "champ_texte5", ""),
        "lieu_assemblee": getattr(demande, "champ_texte6", ""),

        # CNPS (non affiliation)
        "mutuelle": "MIUPADCI",
    }

    # Remplir le document avec les variables
    doc.render(variables)

    # Retourner en téléchargement
    safe_name = pasteur.membre.nom.replace(" ", "_")
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    response['Content-Disposition'] = f'attachment; filename={document_modele.nom}_{safe_name}.docx'
    doc.save(response)
    return response






# CRUD MODELE ecole

class EcoleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Ecole
        fields = "__all__"

class EcoleListView(VisibilityMixin, GenericListView):
    model = Ecole
    form_class = EcoleForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des écoles"
        context['add_url_name'] = "ecole_create"
        context['change_url_name'] = "ecole_update"
        context['delete_url_name'] = "ecole_delete"
        return context


class EcoleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Ecole
    form_class = EcoleForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une école"
        context['cancel_url'] = reverse("ecole_list")
        return context


class EcoleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Ecole
    form_class = EcoleForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une école"
        context['cancel_url'] = reverse("ecole_list")
        return context


def delete_Ecole(request, pk):
    ecole = get_object_or_404(Ecole, pk=pk)

    if request.method == 'POST':
        ecole.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('ecole_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': ecole,
        'cancel_url': reverse('ecole_list'),
    })


# CRUD MODELE niveauetude

class NiveauEtudeForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = NiveauEtude
        fields = "__all__"

class NiveauEtudeListView(VisibilityMixin, GenericListView):
    model = NiveauEtude
    form_class = NiveauEtudeForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des niveaux d'études"
        context['add_url_name'] = "niveauetude_create"
        context['change_url_name'] = "niveauetude_update"
        context['delete_url_name'] = "niveauetude_delete"
        return context


class NiveauEtudeCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = NiveauEtude
    form_class = NiveauEtudeForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un niveau d'étude"
        context['cancel_url'] = reverse("niveauetude_list")
        return context


class NiveauEtudeUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = NiveauEtude
    form_class = NiveauEtudeForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un niveau d'étude"
        context['cancel_url'] = reverse("niveauetude_list")
        return context


def delete_NiveauEtude(request, pk):
    niveauetude = get_object_or_404(NiveauEtude, pk=pk)

    if request.method == 'POST':
        niveauetude.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('niveauetude_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': niveauetude,
        'cancel_url': reverse('niveauetude_list'),
    })


# CRUD MODELE scolarite

class ScolariteForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Scolarite
        fields = "__all__"

import datetime

class ScolariteListView(VisibilityMixin, GenericListView):
    model = Scolarite
    form_class = ScolariteForm
    template_name = "crud/list.html"

    def get_queryset(self):
        qs = super().get_queryset()

        # déterminer l’année scolaire en cours
        today = datetime.date.today()
        start = (today.year - 1) if today.month < 9 else today.year
        annee_courante = f"{start}-{start+1}"

        # filtrer uniquement l'année scolaire en cours
        return qs.filter(annee_scolaire=annee_courante)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des scolarités"
        context['add_url_name'] = "scolarite_create"
        context['change_url_name'] = "scolarite_update"
        context['delete_url_name'] = "scolarite_delete"

        # passer l'année courante au template
        today = datetime.date.today()
        start = (today.year - 1) if today.month < 9 else today.year
        context['annee_courante'] = f"{start}-{start+1}"

        return context



class ScolariteCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Scolarite
    form_class = ScolariteForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une scolarité"
        context['cancel_url'] = reverse("scolarite_list")
        return context


class ScolariteUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Scolarite
    form_class = ScolariteForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une scolatité"
        context['cancel_url'] = reverse("scolarite_list")
        return context


def delete_Scolarite(request, pk):
    scolarite = get_object_or_404(Scolarite, pk=pk)

    if request.method == 'POST':
        scolarite.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('scolarite_list'))

    return render(request, 'crud/confirm_delete.html', {
        'object': scolarite,
        'cancel_url': reverse('scolarite_list'),
    })

# # CRUD MODELE MouvementMembre

# class MouvementMembreForm(VisibilityFormMixin, DynamicModelForm):
#     class Meta:
#         model = MouvementMembre
#         fields = "__all__"

# import datetime

# class MouvementMembreListView(VisibilityMixin, GenericListView):
#     model = MouvementMembre
#     form_class = MouvementMembreForm
#     template_name = "crud/list.html"


#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         model = self.model
#         fields = [
#             field.name for field in model._meta.fields
#             if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
#         ]
#         context['fields'] = fields
#         context['model_name'] = "Liste des lettres de recommandation"
#         context['add_url_name'] = "mouvementmembre_create"
#         context['change_url_name'] = "mouvementmembre_update"
#         context['delete_url_name'] = "mouvementmembre_delete"

#         # passer l'année courante au template
#         today = datetime.date.today()
#         start = (today.year - 1) if today.month < 9 else today.year
#         context['annee_courante'] = f"{start}-{start+1}"

#         return context


# class MouvementMembreCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
#     model = MouvementMembre
#     form_class = MouvementMembreForm
#     template_name = "crud/form.html"

#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         context['form_title'] = "Enregistrer une lettre de recommandation"
#         context['cancel_url'] = reverse("mouvementmembre_list")
#         return context


# class MouvementMembreUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
#     model = MouvementMembre
#     form_class = MouvementMembreForm
#     template_name = "crud/form.html"

#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         context['form_title'] = "Modifier une lettre de recommandation"
#         context['cancel_url'] = reverse("mouvementmembre_list")
#         return context


# def delete_MouvementMembre(request, pk):
#     mouvementmembre = get_object_or_404(MouvementMembre, pk=pk)

#     if request.method == 'POST':
#         mouvementmembre.delete()
#         messages.success(request, "Suppression réussie.")
#         return redirect(reverse('mouvementmembre_list'))

#     return render(request, 'crud/confirm_delete.html', {
#         'object': mouvementmembre,
#         'cancel_url': reverse('mouvementmembre_list'),
#     })

# views.py
from django.db import models, transaction
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import ListView, CreateView, DetailView, UpdateView

from .models import MouvementMembre
from .forms import *
from .utils_scope import resolve_user_eglise, resolve_user_scope_level, user_est_source, user_est_destination
from security.mixins import RequireSourceMixin, RequireDestinationMixin


# mouvements/views.py
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import ListView, CreateView, DetailView, UpdateView
from django.views.generic.detail import SingleObjectMixin

from .models import MouvementMembre
from .forms import (
    MouvementMembreForm, EmettreRecommandationForm, AccuserReceptionForm,
    DemanderTransfertForm, ValiderDemandeTransfertForm
)
from gestion.utils.services import (
    emettre_recommandation, accuser_reception, demander_transfert, valider_demande_transfert,
    MouvementError, StatutInvalide
)
from .utils_scope import resolve_user_eglise, resolve_user_scope_level, user_est_source, user_est_destination
from security.mixins import RequireSourceMixin, RequireDestinationMixin  # tes mixins existants

# ---------- LIST ----------
# mouvements/views.py (remplacements)

from security.mixins import ScopedAccessMixin

class MouvementListView(LoginRequiredMixin, ScopedAccessMixin, ListView):
    model = MouvementMembre
    template_name = "mouvements/list.html"
    paginate_by = 25

    def get_queryset(self):
        qs = super().get_queryset()  # <-- déjà scoped
        statut = self.request.GET.get("statut")
        if statut:
            qs = qs.filter(statut=statut)

        e_user = resolve_user_eglise(self.request.user)
        box = self.request.GET.get("box")
        if box == "accuser" and e_user:
            qs = qs.a_accuser_pour(e_user)
        elif box == "sortants" and e_user:
            qs = qs.sortants_en_attente(e_user)
        return qs.order_by("-id")


class MouvementDetailView(LoginRequiredMixin, ScopedAccessMixin, DetailView):
    model = MouvementMembre
    template_name = "mouvements/detail.html"


# Actions : IMPORTANT d’ajouter ScopedAccessMixin (pour verrouiller get_object)
class AccuserReceptionView(LoginRequiredMixin, ScopedAccessMixin, RequireDestinationMixin, SingleObjectMixin, View):
    model = MouvementMembre
    pk_url_kwarg = "pk"
    # get_object() utilisera le queryset SCOPÉ → impossible de récupérer un mouvement hors périmètre

class AnnulerMouvementView(LoginRequiredMixin, ScopedAccessMixin, RequireSourceMixin, SingleObjectMixin, View):
    model = MouvementMembre

class RejeterMouvementView(LoginRequiredMixin, ScopedAccessMixin, RequireDestinationMixin, SingleObjectMixin, View):
    model = MouvementMembre

class DemanderTransfertView(LoginRequiredMixin, ScopedAccessMixin, SingleObjectMixin, View):
    model = MouvementMembre
    template_name = "mouvements/demande_transfert.html"

class ValiderDemandeTransfertView(LoginRequiredMixin, ScopedAccessMixin, SingleObjectMixin, View):
    model = MouvementMembre
    template_name = "mouvements/valider_demande.html"


# ---------- CREATE ----------
class MouvementCreateView(LoginRequiredMixin, CreateView):
    model = MouvementMembre
    form_class = MouvementMembreForm
    template_name = "mouvements/create.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        # Forcer source si non national
        e_user = resolve_user_eglise(self.request.user)
        level = resolve_user_scope_level(self.request.user)
        if e_user and level != "national":
            form.instance.eglise_source = e_user
        messages.success(self.request, "Mouvement créé (brouillon).")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("mouvement_detail", args=[self.object.pk])

# ---------- DETAIL ----------

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView
from security.mixins import ScopedAccessMixin
from .models import MouvementMembre
from .utils_scope import resolve_user_eglise, user_est_source, user_est_destination
from security.permissions import ensure_involved_or_404  # OK si tu l’as mis là

class MouvementDetailView(LoginRequiredMixin, ScopedAccessMixin, DetailView):
    model = MouvementMembre
    template_name = "mouvements/detail.html"

    def get(self, request, *args, **kwargs):
        # get_object() utilise déjà le queryset SCOPÉ via ScopedAccessMixin
        self.object = self.get_object()
        # Double-sécurité : seulement source/destination (ou national si ton ensure le permet)
        ensure_involved_or_404(request.user, self.object, resolve_user_eglise)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        obj = self.object

        is_src = user_est_source(self.request.user, obj)
        is_dest = user_est_destination(self.request.user, obj)
        e_user = resolve_user_eglise(self.request.user)

        ctx["can_emettre"] = is_src and obj.statut in (
            MouvementMembre.Status.BROUILLON,
            MouvementMembre.Status.RECOMMANDATION_EMISE,
        )
        ctx["can_accuser"] = is_dest and obj.statut in (
            MouvementMembre.Status.EN_ATTENTE_ACCUSE,
            MouvementMembre.Status.RECOMMANDATION_EMISE,
            MouvementMembre.Status.DEMANDE_VALIDEE,
        )
        ctx["can_annuler"] = is_src and obj.statut not in (
            MouvementMembre.Status.VALIDE,
            MouvementMembre.Status.ANNULE,
            MouvementMembre.Status.REJETE,
        )
        ctx["can_rejeter"] = is_dest and obj.statut not in (
            MouvementMembre.Status.VALIDE,
            MouvementMembre.Status.ANNULE,
            MouvementMembre.Status.REJETE,
        )
        ctx["can_demander_transfert"] = (
            e_user and not is_src and not is_dest and obj.statut in (
                MouvementMembre.Status.EN_ATTENTE_ACCUSE,
                MouvementMembre.Status.RECOMMANDATION_EMISE,
            )
        )
        ctx["can_valider_demande"] = (
            is_src and obj.statut == MouvementMembre.Status.DEMANDE_TRANSFERT
        )

        # BONUS : contrôle d’affichage du fichier lettre dans le template
        ctx["can_voir_fichier"] = bool(
            e_user and e_user in (obj.eglise_source, obj.eglise_destination)
        )

        return ctx


# ---------- ACTIONS ----------
class EmettreRecommandationView(LoginRequiredMixin, RequireSourceMixin, UpdateView):
    model = MouvementMembre
    form_class = EmettreRecommandationForm
    template_name = "mouvements/action_form.html"

    def form_valid(self, form):
        obj = form.instance
        try:
            emettre_recommandation(
                obj.pk,
                numero=form.cleaned_data.get("numero_lettre"),
                date=form.cleaned_data.get("date_recommandation"),
                fichier=form.cleaned_data.get("fichier_lettre"),
                user=self.request.user,
            )
            messages.success(self.request, "Lettre émise : en attente d’accusé.")
        except MouvementError as e:
            messages.error(self.request, str(e))
        return redirect("mouvement_detail", pk=obj.pk)

class AccuserReceptionView(LoginRequiredMixin, ScopedAccessMixin, RequireDestinationMixin, SingleObjectMixin, View):
    model = MouvementMembre
    pk_url_kwarg = "pk"

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        form = AccuserReceptionForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Veuillez confirmer l’accusé de réception.")
            return redirect("mouvement_detail", pk=obj.pk)
        try:
            accuser_reception(obj.pk, user=request.user)
            messages.success(request, "Accusé de réception enregistré.")
        except MouvementError as e:
            messages.error(request, str(e))
        return redirect("mouvement_detail", pk=obj.pk)

class AnnulerMouvementView(LoginRequiredMixin, ScopedAccessMixin, RequireDestinationMixin, SingleObjectMixin, View):
    model = MouvementMembre

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.statut in [obj.Status.VALIDE, obj.Status.ANNULE, obj.Status.REJETE]:
            messages.error(request, "Ce mouvement n’est plus annulable.")
            return redirect("mouvement_detail", pk=obj.pk)
        motif = (request.POST.get("motif") or "").strip()
        obj.statut = obj.Status.ANNULE
        if motif:
            obj.motif = motif
        obj.save(update_fields=["statut", "motif"])
        messages.success(request, "Mouvement annulé.")
        return redirect("mouvement_detail", pk=obj.pk)

class RejeterMouvementView(LoginRequiredMixin, ScopedAccessMixin, RequireDestinationMixin, SingleObjectMixin, View):
    model = MouvementMembre

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.statut in [obj.Status.VALIDE, obj.Status.ANNULE, obj.Status.REJETE]:
            messages.error(request, "Ce mouvement n’est plus rejetable.")
            return redirect("mouvement_detail", pk=obj.pk)
        motif = (request.POST.get("motif") or "").strip()
        obj.statut = obj.Status.REJETE
        if motif:
            obj.motif = motif
        obj.save(update_fields=["statut", "motif"])
        messages.success(request, "Mouvement rejeté.")
        return redirect("mouvement_detail", pk=obj.pk)



class DemanderTransfertView(LoginRequiredMixin, SingleObjectMixin, View):
    """
    Cas exceptionnel: une autre église (ni source, ni destination) initie la demande.
    -> Vue NON scopée. On contrôle l'accès manuellement dans get()/post().
    """
    model = MouvementMembre
    template_name = "mouvements/demande_transfert.html"
    pk_url_kwarg = "pk"

    def get_queryset(self):
        # IMPORTANT: pas de ScopedAccess ici
        return (MouvementMembre.objects
                .select_related("membre", "eglise_source", "eglise_destination"))

    def get(self, request, *args, **kwargs):
        obj = self.get_object()
        e_user = resolve_user_eglise(request.user)

        if (not e_user
            or e_user in (obj.eglise_source, obj.eglise_destination)
            or obj.statut not in (obj.Status.EN_ATTENTE_ACCUSE, obj.Status.RECOMMANDATION_EMISE)):
            messages.error(request, "Action non autorisée/statut invalide.")
            return redirect("mouvement_detail", pk=obj.pk)

        form = DemanderTransfertForm(user=request.user)  # le form restreint à l’église du user
        return render(request, self.template_name, {"form": form, "object": obj, "title": "Demande de transfert"})

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        e_user = resolve_user_eglise(request.user)

        if (not e_user
            or e_user in (obj.eglise_source, obj.eglise_destination)
            or obj.statut not in (obj.Status.EN_ATTENTE_ACCUSE, obj.Status.RECOMMANDATION_EMISE)):
            messages.error(request, "Action non autorisée/statut invalide.")
            return redirect("mouvement_detail", pk=obj.pk)

        form = DemanderTransfertForm(request.POST, user=request.user)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form, "object": obj, "title": "Demande de transfert"})

        try:
            demander_transfert(
                obj.pk,
                nouvelle_eglise=form.cleaned_data["nouvelle_eglise"],
                user=request.user,
                motif=form.cleaned_data.get("motif") or None,
            )
            messages.success(request, "Demande envoyée à l’église émettrice.")
        except MouvementError as e:
            messages.error(request, str(e))
        return redirect("mouvement_detail", pk=obj.pk)

# views.py
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View
from django.views.generic.detail import SingleObjectMixin

from .models import MouvementMembre
from .forms import ValiderDemandeTransfertForm
from gestion.utils.services import valider_demande_transfert, MouvementError
from .utils_scope import user_est_source
from security.mixins import ScopedAccessMixin
from security.mixins import RequireSourceMixin   # <-- le bon mixin

class ValiderDemandeTransfertView(
    LoginRequiredMixin,
    ScopedAccessMixin,      # ok ici : la source “voit” le mouvement
    RequireSourceMixin,     # <-- remplacer RequireDestinationMixin
    SingleObjectMixin,
    View,
):
    model = MouvementMembre
    template_name = "mouvements/valider_demande.html"
    pk_url_kwarg = "pk"

    def get(self, request, *args, **kwargs):
        obj = self.get_object()
        # double check lisible (messages explicites)
        if obj.statut != obj.Status.DEMANDE_TRANSFERT or not user_est_source(request.user, obj):
            if not user_est_source(request.user, obj):
                messages.error(request, "Accès refusé : vous n’êtes pas l’église source.")
            if obj.statut != obj.Status.DEMANDE_TRANSFERT:
                messages.error(request, f"Statut actuel : {obj.get_statut_display} — validation possible seulement en 'Demande de transfert'.")
            return redirect("mouvement_detail", pk=obj.pk)

        form = ValiderDemandeTransfertForm(initial={"confirmer": True})
        return render(request, self.template_name, {
            "form": form, "object": obj, "title": "Valider la demande de transfert"
        })

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.statut != obj.Status.DEMANDE_TRANSFERT or not user_est_source(request.user, obj):
            messages.error(request, "Action non autorisée/statut invalide.")
            return redirect("mouvement_detail", pk=obj.pk)

        form = ValiderDemandeTransfertForm(request.POST)
        if not (form.is_valid() and form.cleaned_data.get("confirmer")):
            messages.error(request, "Veuillez confirmer la validation.")
            return render(request, self.template_name, {
                "form": form, "object": obj, "title": "Valider la demande de transfert"
            })

        try:
            valider_demande_transfert(obj.pk, user=request.user)
            messages.success(request, "Demande validée. La nouvelle église peut accuser réception.")
        except MouvementError as e:
            messages.error(request, str(e))
        return redirect("mouvement_detail", pk=obj.pk)


# ---------- SEARCH ----------
class MouvementSearchView(LoginRequiredMixin, ScopedAccessMixin, ListView):
    model = MouvementMembre
    template_name = "mouvements/search.html"
    context_object_name = "results"

    def get_queryset(self):
        q = self.request.GET.get("q", "").strip()
        if not q:
            return MouvementMembre.objects.none()
        return (MouvementMembre.objects
                .rechercher(q)
                .select_related("membre", "eglise_source", "eglise_destination"))

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["form"] = RechercheMouvementForm(self.request.GET or None)  # ou ton form dédié si tu en as un
        return ctx



# CRUD MODELE cellule

class CelluleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Cellule
        fields = "__all__"

class CelluleListView(VisibilityMixin, GenericListView):
    model = Cellule
    form_class = CelluleForm
    template_name = "crud/cellule.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des cellules"
        context['add_url_name'] = "cellule_create"
        context['change_url_name'] = "cellule_update"
        context['delete_url_name'] = "cellule_delete"
        return context


class CelluleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Cellule
    form_class = CelluleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une cellule"
        context['cancel_url'] = reverse("cellule_list")
        return context

class CelluleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Cellule
    form_class = CelluleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une cellule"
        context['cancel_url'] = reverse("cellule_list")
        return context


def delete_Cellule(request, pk):
    cellule = get_object_or_404(Cellule, pk=pk)

    if request.method == 'POST':
        cellule.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('cellule_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': cellule,
        'cancel_url': reverse('cellule_list'),
    })


# CRUD MODELE quote_part

class Quote_partForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = Quote_part
        fields = "__all__"
    class Media:
        js=('js/quote_part.js')

class Quote_partListView(ScopedPermissionRequiredMixin, GenericListView):
    model = Quote_part
    form_class = Quote_partForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Quote-parts"
        context['add_url_name'] = "quote_part_create"
        context['change_url_name'] = "quote_part_update"
        context['delete_url_name'] = "quote_part_delete"
        return context


class Quote_partCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = Quote_part
    form_class = Quote_partForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer une Quote-part"
        context['cancel_url'] = reverse("quote_part_list")
        return context

class Quote_partUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = Quote_part
    form_class = Quote_partForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier une Quote-part"
        context['cancel_url'] = reverse("quote_part_list")
        return context


def delete_Quote_part(request, pk):
    quote_part = get_object_or_404(Quote_part, pk=pk)

    if request.method == 'POST':
        quote_part.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('quote_part_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': quote_part,
        'cancel_url': reverse('quote_part_list'),
    })




# CRUD MODELE membrecellule

class MembreCelluleForm(VisibilityFormMixin, DynamicModelForm):
    class Meta:
        model = MembreCellule
        fields = "__all__"

class MembreCelluleListView(VisibilityMixin, GenericListView):
    model = MembreCellule
    form_class = MembreCelluleForm
    template_name = "crud/list.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        model = self.model
        
        fields = [
            field.name for field in model._meta.fields
            if field.name not in ['id', 'created_by', 'updated_by', 'date_creation', 'date_modif','scope_level','scope_region','scope_eglise','scope_institut']
        ]
        context['fields'] = fields
        context['model_name'] = "Liste des Membres de cellules"
        context['add_url_name'] = "membrecellule_create"
        context['change_url_name'] = "membrecellule_update"
        context['delete_url_name'] = "membrecellule_delete"
        return context


class MembreCelluleCreateView(ScopedPermissionRequiredMixin,GenericCreateView):
    model = MembreCellule
    form_class = MembreCelluleForm
    template_name = "crud/form.html"

    def get_initial(self):
        initial = super().get_initial()
        cellule_id = self.request.GET.get("cellule")
        if cellule_id:
            initial["cellule"] = cellule_id
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Enregistrer un membre de cellule"
        context['cancel_url'] = reverse("membrecellule_list")
        return context


class MembreCelluleUpdateView(ScopedPermissionRequiredMixin,GenericUpdateView):
    model = MembreCellule
    form_class = MembreCelluleForm
    template_name = "crud/form.html"
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form_title'] = "Modifier un membre de cellule"
        context['cancel_url'] = reverse("membrecellule_list")
        return context


def delete_MembreCellule(request, pk):
    membrecellule = get_object_or_404(MembreCellule, pk=pk)

    if request.method == 'POST':
        membrecellule.delete()
        messages.success(request, "Suppression réussie.")
        return redirect(reverse('membrecellule_list'))  # ou autre nom de vue

    return render(request, 'crud/confirm_delete.html', {
        'object': membrecellule,
        'cancel_url': reverse('membrecellule_list'),
    })




# from cryptography.hazmat.primitives.asymmetric import ec
# from cryptography.hazmat.primitives import serialization
# prv = ec.generate_private_key(ec.SECP256R1())
# pub = prv.public_key()
# prv_b64 = prv.private_bytes(
#     encoding=serialization.Encoding.PEM,
#     format=serialization.PrivateFormat.PKCS8,
#     encryption_algorithm=serialization.NoEncryption()
# )
# pub_b64 = pub.public_bytes(
#     encoding=serialization.Encoding.PEM,
#     format=serialization.PublicFormat.SubjectPublicKeyInfo
# )
# print(prv_b64.decode()); print(pub_b64.decode())



# views.py
from django.views import View
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.db import transaction


class MembreWithOptionalIdentificationCreateView(ScopedPermissionRequiredMixin, View):
    model = Membre
    template_name = "crud/form_membre_with_identification.html"
    success_url = reverse_lazy("membre_list")
    permission_required = ("app.add_membre",)  # adapte selon ton mixin

    def get(self, request, *args, **kwargs):
        membre_form = MembreForm()
        ident_form = IdentificationPasteurForm()
        return render(request, self.template_name, {
            "membre_form": membre_form,
            "ident_form": ident_form,
        })

    def post(self, request, *args, **kwargs):
        membre_form = MembreForm(request.POST, request.FILES)
        # identification peut être vide si status != pasteur
        ident_form = IdentificationPasteurForm(request.POST)

        # on lit le status entré pour décider du flow ; utilise la valeur postée
        status_val = request.POST.get("status")

        # si status indique pasteur, on exige ident_form valide
        is_pasteur = False
        if status_val:
            # si status est FK vers Statut, status_val sera l'id
            # on détecte avec le libellé côté serveur lors de save, mais ici on se base sur l'id/valeur
            # pour être sûr, on peut aussi retrouver l'objet Statut et lire .libelle.
            from .models import Statut
            try:
                s = Statut.objects.filter(pk=status_val).first()
                if s and str(s.libelle).strip().lower() == "pasteur":
                    is_pasteur = True
            except Exception:
                # si status n'est pas id, compare texte
                if str(status_val).strip().lower() == "pasteur":
                    is_pasteur = True

        if not membre_form.is_valid():
            return render(request, self.template_name, {
                "membre_form": membre_form,
                "ident_form": ident_form,
            })

        # si pasteur mais ident invalide -> réafficher
        if is_pasteur and not ident_form.is_valid():
            return render(request, self.template_name, {
                "membre_form": membre_form,
                "ident_form": ident_form,
            })

        # transaction : créer membre (et ident si nécessaire)
        with transaction.atomic():
            membre = membre_form.save(commit=False)
            # ici tu peux assigner scope/user si besoin avant save
            membre.save()
            # si pasteur : créer identification et la lier
            if is_pasteur:
                ident = ident_form.save(commit=False)
                ident.membre = membre
                ident.save()

        return redirect(self.success_url)



from django.shortcuts import get_object_or_404

class MembreWithOptionalIdentificationUpdateView(ScopedPermissionRequiredMixin, View):
    model = Membre
    template_name = "crud/form_membre_with_identification.html"
    success_url = reverse_lazy("membre_list")

    def get_object(self, pk):
        return get_object_or_404(Membre, pk=pk)

    def get(self, request, pk, *args, **kwargs):
        membre = self.get_object(pk)
        membre_form = MembreForm(instance=membre)
        try:
            ident = membre.identificationpasteur
            ident_form = IdentificationPasteurForm(instance=ident)
        except IdentificationPasteur.DoesNotExist:
            ident_form = IdentificationPasteurForm()
        return render(request, self.template_name, {
            "membre_form": membre_form,
            "ident_form": ident_form,
            "membre": membre,
        })

    def post(self, request, pk, *args, **kwargs):
        membre = self.get_object(pk)
        membre_form = MembreForm(request.POST, request.FILES, instance=membre)
        try:
            ident = membre.identificationpasteur
            ident_form = IdentificationPasteurForm(request.POST, instance=ident)
        except IdentificationPasteur.DoesNotExist:
            ident_form = IdentificationPasteurForm(request.POST)

        # on lit le status entré pour décider du flow ; utilise la valeur postée
        status_val = request.POST.get("status")

        # si status indique pasteur, on exige ident_form valide
        is_pasteur = False
        if status_val:
            # si status est FK vers Statut, status_val sera l'id
            # on détecte avec le libellé côté serveur lors de save, mais ici on se base sur l'id/valeur
            # pour être sûr, on peut aussi retrouver l'objet Statut et lire .libelle.
            from .models import Statut
            try:
                s = Statut.objects.filter(pk=status_val).first()
                if s and str(s.libelle).strip().lower() == "pasteur":
                    is_pasteur = True
            except Exception:
                # si status n'est pas id, compare texte
                if str(status_val).strip().lower() == "pasteur":
                    is_pasteur = True

        if not membre_form.is_valid():
            return render(request, self.template_name, {
                "membre_form": membre_form,
                "ident_form": ident_form,
            })

        # si pasteur mais ident invalide -> réafficher
        if is_pasteur and not ident_form.is_valid():
            return render(request, self.template_name, {
                "membre_form": membre_form,
                "ident_form": ident_form,
            })

        # transaction : créer membre (et ident si nécessaire)
        with transaction.atomic():
            membre = membre_form.save(commit=False)
            # ici tu peux assigner scope/user si besoin avant save
            membre.save()
            # si pasteur : créer identification et la lier
            if is_pasteur:
                ident = ident_form.save(commit=False)
                ident.membre = membre
                ident.save()

        return redirect(self.success_url)
        # détecte si status = pasteur comme plus haut
        # ... (réutilise la même logique de détection)

        # validations et transaction comme pour create
        # ...



from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import CreateView
from django.contrib import messages


from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

class MembreCreateOrPasteurView(ScopedPermissionRequiredMixin, MembreContextMixin, CreateView):
    model = Membre
    form_class = MembreForm
    template_name = "crud/form_membre.html"

    def form_valid(self, form):
        membre = form.save()

        # Construire la liste de followups requis
        followups = []

        # status-based followups (libelle en minuscule pour tolérance)
        lib = (membre.status.libelle if membre.status else "").lower()

        if lib == "pasteur":
            followups.append({
                "form_title": "Identification Pasteur",
                "url": reverse("identificationpasteur_create") + f"?membre_id={membre.id}",
                "code": "identificationpasteur"
            })
        if membre.epouse_pasteur:
            followups.append({
                "form_title": "Identification Epouse du Pasteur",
                "url": reverse("epousepasteur_create") + f"?membre_id={membre.id}",
                "code": "epousepasteur"
            })
        
        if membre.enfant_pasteur:
            followups.append({
                "form_title": "Identification Enfant du Pasteur",
                "url": reverse("enfant_create") + f"?membre_id={membre.id}",
                "code": "enfantpasteur"
            })

        # other followups
        if membre.ecodim:
            followups.append({
                "form_title": "Inscription Ecodim",
                "url": reverse("ecodim_create") + f"?membre_id={membre.id}",
                "code": "ecodim"
            })

        # Si aucune followup, comportement standard
        if not followups:
            messages.success(self.request, "Membre enregistré.")
            return super().form_valid(form)

        # Si exactement une followup, rediriger directement vers elle
        if len(followups) == 1:
            messages.info(self.request, f"Veuillez compléter : {followups[0]['form_title']}.")
            return redirect(followups[0]["url"])

        # Si plusieurs followups -> sauvegarder les followups en session (optionnel)
        # et rediriger vers une vue intermédiaire qui affichera les options
        self.request.session['membre_followups'] = {
            "membre_id": membre.id,
            "followups": followups
        }
        return redirect('membre_followups', pk=membre.id)

    def get_success_url(self):
        return reverse("membre_list")



# views.py
from django.views.generic import TemplateView
from django.shortcuts import get_object_or_404

class MembreFollowupsView(TemplateView):
    template_name = "crud/membre_followups.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        membre_pk = kwargs.get('pk')
        membre = get_object_or_404(Membre, pk=membre_pk)
        ctx['membre'] = membre

        # Tentative de récupération depuis la session
        session = self.request.session.get('membre_followups')
        followups = []
        if session and session.get('membre_id') == membre_pk:
            followups = session.get('followups', [])
        else:
            # fallback : recalculer followups comme dans form_valid
            lib = (membre.status.libelle if membre.status else "").lower()
            if lib == "pasteur":
                followups.append({"name":"Identification Pasteur", "url": reverse("identificationpasteur_create") + f"?membre_id={membre.id}"})
            if lib == "enfant de pasteur":
                followups.append({"name":"Identification Enfant", "url": reverse("enfant_create") + f"?membre_id={membre.id}"})
            if membre.ecodim:
                followups.append({"name":"Inscription Ecodim", "url": reverse("ecodim_create") + f"?membre_id={membre.id}"})

        ctx['followups'] = followups
        return ctx

# class MembreCreateOrPasteurView(ScopedPermissionRequiredMixin, MembreContextMixin, CreateView):
#     model = Membre
#     form_class = MembreForm
#     template_name = "crud/form_membre.html"

#     def form_valid(self, form):
#         # Sauvegarder le membre
#         membre = form.save()

#         # Vérifier le status
#         if membre.status and membre.status.libelle.lower() == "pasteur":
#             # Rediriger vers le formulaire IdentificationPasteur avec le membre prérempli
#             url = reverse("identificationpasteur_create") + f"?membre_id={membre.id}"
#             messages.info(self.request, "Veuillez compléter l'identification du pasteur.")
#             return redirect(url)
#         elif membre.status and membre.status.libelle.lower() == "epouse de pasteur":
#             url = reverse("epousepasteur_create") + f"?membre_id={membre.id}"
#             messages.info(self.request, "Veuillez compléter l'identification l'épouse du pasteur.")
#             return redirect(url)
#         elif membre.status and membre.status.libelle.lower() == "enfant de pasteur":
#             url = reverse("enfant_create") + f"?membre_id={membre.id}"
#             messages.info(self.request, "Veuillez compléter l'identification l'épouse du pasteur.")
#             return redirect(url)

#         if membre.ecodim == True:
#             url = reverse("ecodim_create") + f"?membre_id={membre.id}"
#             messages.info(self.request, "Veuillez compléter l'identification l'épouse du pasteur.")
#             return redirect(url)

#         return super().form_valid(form)

#     def get_success_url(self):
#         return reverse("membre_list")

@login_required
def versement(request):
    return render(request,'crud/versement.html')