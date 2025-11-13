from django.db import models
from django.contrib.auth import get_user_model
import datetime
from datetime import date
import uuid
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.utils.functional import cached_property
import calendar
import locale
import sys
from django.db.models import Q
from django.core.exceptions import ValidationError
import datetime
from django.utils import timezone

# forcer UTF-8
sys.stdout.reconfigure(encoding='utf-8')
locale.setlocale(locale.LC_TIME, "fr_FR.UTF-8")  # forcer le français
User = get_user_model()




class PushSubscription(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    endpoint = models.URLField(unique=True)
    p256dh = models.TextField()
    auth = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    
# dans ton TimeStampedModel (models.py)
from django.db import models
from django.contrib.auth import get_user_model
from security.current_user import get_current_user  # cf. middleware ci-dessous
# from security.mixins import TimeStampedModel  # cf. middleware ci-dessous


User = get_user_model()


class TimeStampedModel(models.Model):
    date_creation = models.DateTimeField(auto_now_add=True,editable=False)
    date_modif = models.DateTimeField(auto_now=True,editable=False)
    created_by = models.ForeignKey(User, related_name="%(class)s_created", null=True, blank=True, on_delete=models.SET_NULL,editable=False)
    updated_by = models.ForeignKey(User, related_name="%(class)s_updated", null=True, blank=True, on_delete=models.SET_NULL,editable=False)

    # ⚡️ NOUVEAU : périmètre de visibilité "imprimé" sur la ligne
    scope_level  = models.CharField(max_length=16, choices=[("national","National"),("regional","Régional"),("local","Local")], null=True, blank=True,editable=False)
    scope_region = models.ForeignKey("gestion.Region", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_region",editable=False)
    scope_eglise = models.ForeignKey("gestion.EgliseLocale", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_eglise",editable=False)
    scope_institut = models.ForeignKey("gestion.Institut", on_delete=models.SET_NULL, null=True, blank=True, related_name="%(class)s_scope_institut",editable=False)


    class Meta:
        abstract = True

    # ----- UTILITAIRE GÉNÉRIQUE -----
    def _fill_scope_from(self, *, eglise=None, region=None, institut=None):
        """Dépose scope_* proprement si on te fournit une église/region/institut."""
        if eglise and not self.scope_eglise_id:
            self.scope_eglise = eglise
        if region and not self.scope_region_id:
            self.scope_region = region

        # Level prioritaire selon ce qui est dispo
        if not self.scope_level:
            if eglise:
                self.scope_level = "local"
            elif region:
                self.scope_level = "regional"
            elif institut:
                self.scope_level = "national"  # ajuste si besoin

        if institut and not self.scope_institut_id:
            self.scope_institut = institut

    def infer_scope_from_instance(self):
        """
        Déduction par défaut (peut être override par les modèles concrets).
        Ordre:
          1) champs directs éventuels: self.eglise / self.region / self.institut
          2) remonter via self.membre (scope_* déjà calculé OU GFK cible)
        """
        # 1) chemins directs usuels
        eglise = getattr(self, "eglise", None) or getattr(self, "eglise_locale", None)
        region = getattr(self, "region", None)
        institut = getattr(self, "institut", None)
        if eglise or region or institut:
            self._fill_scope_from(eglise=eglise, region=region, institut=institut)
            return

        # 2) remonter via membre (cas Inscription, etc.)
        membre = getattr(self, "membre", None)
        if membre:
            # a) si Membre a déjà scope_* posés
            if getattr(membre, "scope_level", None) or getattr(membre, "scope_eglise_id", None) or getattr(membre, "scope_region_id", None):
                self._fill_scope_from(
                    eglise=getattr(membre, "scope_eglise", None),
                    region=getattr(membre, "scope_region", None),
                    institut=getattr(membre, "scope_institut", None),
                )
                if not self.scope_level:
                    self.scope_level = getattr(membre, "scope_level", None)
                return

            # b) sinon, déduire depuis la GFK membre.cible
            cible = getattr(membre, "cible", None)
            if cible:
                # Evite import circulaire: pas d'import en tête
                from gestion.models import EgliseLocale  # adapte le chemin
                if isinstance(cible, EgliseLocale):
                    region = getattr(cible, "region", None)
                    self._fill_scope_from(eglise=cible, region=region)
                    return
                # si tu as EgliseMissionnaire:
                # from gestion.models import EgliseMissionnaire
                # if isinstance(cible, EgliseMissionnaire):
                #     self.scope_level = self.scope_level or "national"
                #     return
        # 3) sinon: rien (on tombera sur set_scope_from_user dans save())

    def set_scope_from_user(self, user):
        # (ton code existant inchangé)
        if not user or not user.is_authenticated:
            return
        ra = user.role_assignments.order_by(
            models.Case(
                models.When(niveau="local", then=models.Value(0)),
                models.When(niveau="regional", then=models.Value(1)),
                models.When(niveau="national", then=models.Value(2)),
                default=models.Value(3),
                output_field=models.IntegerField(),
            )
        ).first()
        if not ra:
            return
        if not self.scope_level:
            self.scope_level = ra.niveau
        if not self.scope_region and ra.region_id:
            self.scope_region = ra.region
        if not self.scope_eglise and ra.eglise_id:
            self.scope_eglise = ra.eglise
        if not self.scope_institut and ra.institut_id:
            self.scope_institut = ra.institut

    def save(self, *args, **kwargs):
        user = get_current_user()
        if not self.pk and not self.created_by and user and user.is_authenticated:
            self.created_by = user
        if user and user.is_authenticated:
            self.updated_by = user

        # 1) tenter déduction structurelle (directe / via membre.cible GFK)
        self.infer_scope_from_instance()
        # 2) sinon, poser depuis le rôle utilisateur
        self.set_scope_from_user(user)

        super().save(*args, **kwargs)




class District(TimeStampedModel):
    code = models.CharField(max_length=100,null=True)
    nom = models.CharField(max_length=100)

    def __str__(self):
        return self.nom

class RegionCI(TimeStampedModel):
    code = models.CharField(max_length=100,null=True)
    nom = models.CharField(max_length=100)
    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name='regions')

    def __str__(self):
        return f"{self.nom} ({self.district.nom})"

class DepartementCI(TimeStampedModel):
    code = models.CharField(max_length=100,null=True)
    nom = models.CharField(max_length=100)
    region = models.ForeignKey(RegionCI, on_delete=models.CASCADE, related_name='departements')

    def __str__(self):
        return f"{self.nom} ({self.region.nom})"

class Subdivision(TimeStampedModel):
    TYPE_CHOICES = (
        ("sous_prefecture", "Sous-préfecture"),
        ("commune", "Commune"),
    )
    code = models.CharField(max_length=100,null=True)
    nom = models.CharField(max_length=100)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    departement = models.ForeignKey(
        DepartementCI,
        on_delete=models.CASCADE,
        related_name="subdivisions"
    )

    def __str__(self):
        return f"{self.nom} ({self.get_type_display()}) - {self.departement.nom}"


class Villages(TimeStampedModel):
    code = models.CharField(max_length=100,null=True)
    nom = models.CharField(max_length=100)
    Subdivision = models.ForeignKey(Subdivision, on_delete=models.CASCADE, related_name='villages')

    def __str__(self):
        return f"{self.nom} ({self.Subdivision.nom})"
    

class Eglisenationale(TimeStampedModel):
    nom = models.CharField(max_length=255) 
    cigle = models.CharField(max_length=100) 
    def __str__(self):
        return self.nom 

    class Meta:
        managed = True
        verbose_name = 'Eglisenationale'
        verbose_name_plural = 'Eglisenationales'

class Region(TimeStampedModel):
    eglisenationale = models.ForeignKey(Eglisenationale, on_delete=models.CASCADE)
    code = models.CharField(max_length=100)
    nom = models.CharField(max_length=255)
    cigle = models.CharField(max_length=100)

    def infer_scope_from_instance(self):
        self.scope_level = "regional"
        self.scope_region = self
        
    def __str__(self):
        return self.nom 

    class Meta:
        managed = True
        verbose_name = 'Region'
        verbose_name_plural = 'Regions'

class Localite(models.Model):
    type = models.CharField(choices=[('quartier','Quartier'), ('village','Village')], max_length=20,null=True)
    # subdivision = models.ForeignKey(Subdivision, on_delete=models.CASCADE, null=True)
    localite = models.ForeignKey(Villages, on_delete=models.CASCADE, null=True)
    region = models.ForeignKey(Region, on_delete=models.CASCADE,null=True)
    cout_m2 = models.DecimalField(max_digits=12, decimal_places=2,null=True,blank=True, help_text="Coût moyen par m² dans cette localité")
    def __str__(self):
        return f"{self.localite.nom} - ({self.type} )"

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'localite'
        verbose_name_plural = 'localites'



# models.py

class EgliseLocale(TimeStampedModel):
    statut = models.CharField(choices=[('assemblee_principale','Assemblée principale'),
                                       ('annexe','Annexe')], max_length=20, null=True)
    region = models.ForeignKey(Region, on_delete=models.CASCADE)
    code = models.CharField(max_length=100, null=True)
    localite = models.ForeignKey(Localite, on_delete=models.CASCADE)
    nom = models.CharField(max_length=255)
    nombre_fidel = models.IntegerField()

    # ✅ NE PAS attacher un self non sauvé
    def infer_scope_from_instance(self):
        # on pose le level si pas déjà défini
        if not self.scope_level:
            self.scope_level = "local"

        # region -> OK immédiatement (c’est déjà une FK persistée)
        if self.region_id and not self.scope_region_id:
            self.scope_region_id = self.region_id

        # ⚠️ self-FK uniquement si on a déjà un pk
        if self.pk and not self.scope_eglise_id:
            self.scope_eglise_id = self.pk

    def save(self, *args, **kwargs):
        creating = self.pk is None
        # laisse TimeStampedModel.save faire created_by/updated_by + infer + set_scope_from_user
        super().save(*args, **kwargs)

        # Première sauvegarde : on peut maintenant auto-référencer
        if creating and not self.scope_eglise_id:
            type(self).objects.filter(pk=self.pk).update(scope_eglise_id=self.pk)
            self.scope_eglise_id = self.pk  # garde l'état en mémoire

    def __str__(self):
        return self.nom

    class Meta:
        managed = True
        verbose_name = 'Eglise locale'
        verbose_name_plural = 'Eglises locales'



class Localisations(models.Model):
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE)
    nom = models.CharField(max_length=100)
    latitude = models.CharField(max_length=100)
    longitude = models.CharField(max_length=100)
    def __str__(self):
        return self.nom 

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'localisations'
        verbose_name_plural = 'localisationss'
        
        
class Statut(models.Model):
    libelle = models.CharField(max_length=255)
    def __str__(self):
        return self.libelle 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Statut'
        verbose_name_plural = 'Statut'

class StatutSocial(models.Model):
    libelle = models.CharField(max_length=255)
    def __str__(self):
        return self.libelle 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Statut Social'
        verbose_name_plural = 'Statuts Sociaux'




class Nationalite(TimeStampedModel):
    libelle = models.CharField(max_length=100)
    def __str__(self):
        return self.libelle 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'nationalite'
        verbose_name_plural = 'nationalites'


class Ethnie(models.Model):
    nationalite = models.ForeignKey(Nationalite, on_delete=models.CASCADE, related_name="ethnie",null=True)
    libelle = models.CharField(max_length=255)
    def __str__(self):
        return self.libelle 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Ethnie'
        verbose_name_plural = 'Ethnies'


# Champ de mission

class Continent(TimeStampedModel):
    nom = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = "Continent"
        verbose_name_plural = "Continents"
        ordering = ["nom"]

    def __str__(self):
        return self.nom


class Pays(TimeStampedModel):
    continent = models.ForeignKey(Continent, on_delete=models.CASCADE, related_name="pays")
    nom = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Pays"
        verbose_name_plural = "Pays"
        ordering = ["nom"]
        unique_together = ("continent", "nom")

    def __str__(self):
        return f"{self.nom} ({self.continent.nom})"


class Ville(TimeStampedModel):
    pays = models.ForeignKey(Pays, on_delete=models.CASCADE, related_name="villes")
    nom = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Ville"
        verbose_name_plural = "Villes"
        ordering = ["nom"]
        unique_together = ("pays", "nom")

    def __str__(self):
        return f"{self.nom} - {self.pays.nom}"

class EgliseMissionnaire(TimeStampedModel):
    ville = models.ForeignKey(Ville, on_delete=models.CASCADE)
    nom = models.CharField(max_length=255)
    nombre_fidel = models.IntegerField(verbose_name="Nombre de fidèles")
    def __str__(self):
        return self.nom

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'EgliseMissionnaire'
        verbose_name_plural = 'EgliseMissionnaires'




class Membre(TimeStampedModel):
    
    # Remplace "eglise" / "eglisemissionnaire" par une cible générique
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True, blank=True)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    cible = GenericForeignKey('content_type', 'object_id')   # Église locale OU Église missionnaire
    
    nom = models.CharField(max_length=255,verbose_name='Nom et Prénoms')
    domicile = models.CharField(max_length=100)
    contact1 = models.CharField(max_length=100)
    contact2 = models.CharField(max_length=100, null=True, blank=True)
    statutsocial  = models.ForeignKey(StatutSocial, on_delete=models.CASCADE, null=True,blank=True,verbose_name="Statut social") # statut sacerdotale
    emploi = models.CharField(max_length=255, null=True, blank=True)
    fonction = models.CharField(max_length=255, null=True, blank=True)
    matricule = models.CharField(max_length=255, null=True, blank=True)
    nationalite = models.ForeignKey(Nationalite, on_delete=models.CASCADE, related_name="nationalite",null=True)
    ethnie  = models.ForeignKey(Ethnie, on_delete=models.CASCADE, null=True, blank=True)
    photo = models.ImageField(upload_to="photos/", null=True, blank=True)
    ecodim = models.BooleanField(default=False,verbose_name="Ecole de dimanche")
    bapteme_eau = models.BooleanField(default=True,verbose_name="Baptême d'eau")
    bapteme_eau_date = models.DateField(verbose_name="Date du baptême d'eau", null=True, blank=True)
    bapteme_eau_lieu = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE, related_name="eglise",null=True, blank=True, verbose_name="Lieu du baptême d'eau")
    bapteme_se = models.BooleanField(default=True,verbose_name="Baptême du Saint-Esprit")
    civilite = models.CharField(
        choices=[('monsieur','Monsieur'), ('madame','Madame'), ('mademoiselle','Mademoiselle')],
        max_length=20
    )
    situationmatrimoniale = models.CharField(
        choices=[('marié','Marié(e)'), ('concubin','Concubin(e)'), ('fiancé','Fiancé(e)'), ('célibataire','Célibataire'), ('veuve','Veuve'), ('veuf','Veuf')],
        max_length=20
    )
    date_naissance = models.DateField()
    lieu_naissance = models.CharField(max_length=255, null=True, blank=True)
    # etat = models.CharField(
    #     choices=[('baptisé(e)','Baptisé(e)'),('nonbaptisé(e)','Non Baptisé(e)'),('ecodim','Ecodim')],
    #     max_length=20, null=True
    # )

    status  = models.ForeignKey(Statut, on_delete=models.CASCADE, null=True,verbose_name="Statut sacerdotale") # statut sacerdotale
    epouse_pasteur = models.BooleanField(default=False,verbose_name="Epouse de pasteur")
    enfant_pasteur = models.BooleanField(default=False,verbose_name="Enfant de pasteur")

    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="enfants"
    )
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,   # si on supprime le user, on ne casse pas le membre
        null=True,
        blank=True,
        related_name="membre"        # permet: request.user.membre
    )
    # --- 🔥 clé : déduire automatiquement le périmètre depuis la cible ---
    def infer_scope_from_instance(self):
        """
        Remplit scope_* automatiquement selon la cible:
        - EgliseLocale -> local + (scope_eglise, scope_region)
        - EgliseMissionnaire -> national (par défaut)
        """
        # remet à None si on change de cible
        self.scope_level   = None
        self.scope_eglise  = None
        self.scope_region  = None
        self.scope_institut= None

        cible = self.cible
        if not cible:
            return


        if isinstance(cible, EgliseLocale):
            # périmètre local = église + région
            self.scope_level  = "local"
            self.scope_eglise = cible
            # si l’église a une région, on la pose aussi
            try:
                if getattr(cible, "region_id", None):
                    self.scope_region = cible.region
            except Exception:
                pass

        elif isinstance(cible, EgliseMissionnaire):
            # pour le moment, on promeut au périmètre national
            # (tu pourras affiner plus tard par pays/ville si tu le souhaites)
            self.scope_level = "national"

    def __str__(self):
        lib_cible = str(self.cible) if self.cible else "—"
        return f"{self.nom} matricule : ({self.matricule})"


    class Meta:
        managed = True
        verbose_name = 'Membre'
        verbose_name_plural = 'Membres'
        indexes = [
        models.Index(fields=["content_type", "object_id"], name="membre_ct_oid_idx"),
        ]
        constraints = [
            # Unicité par structure (cible) + nom + naissance
            models.UniqueConstraint(
                fields=["content_type", "object_id", "nom", "date_naissance",'lieu_naissance'],
                name="unique_nom_naissance_par_structure"
            ),
            # Unicité du contact1 dans la même structure
            models.UniqueConstraint(
                fields=["content_type", "object_id", "contact1"],
                name="unique_contact1_par_structure"
            ),
            # Unicité du contact2 (si présent) dans la même structure
            models.UniqueConstraint(
                fields=["content_type", "object_id", "contact2"],
                condition=Q(contact2__isnull=False),
                name="unique_contact2_par_structure"
            ),
        ]



class Grade(TimeStampedModel): # pasteur ordonné...)
    grade = models.CharField(max_length=100)
    niveau = models.IntegerField(default=1) 
    ecole = models.BooleanField(default=0)
    nombre_annee_min = models.IntegerField(default=0)
    nombre_annee_max = models.IntegerField(default=0)
    montant = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,verbose_name="Quote-part aux veuves et orphelins")
    class Meta:
        ordering = ["niveau", "grade"]

    def __str__(self):
        if self.niveau:
            return f"{self.grade} (Niveau {self.niveau} : {self.nombre_annee_min}-{self.nombre_annee_max} ans)"
        return f"{self.grade} ({self.nombre_annee_min}-{self.nombre_annee_max} ans)"

class Institut(models.Model):
    nom = models.CharField(max_length=255)
    date_construction = models.DateField()
    photo = models.ImageField(upload_to="photos/", null=True, blank=True)
    capacite_accueil = models.IntegerField(default=0)
    def __str__(self):
        return self.nom

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Institut'
        verbose_name_plural = 'Instituts'



class Graduation(TimeStampedModel):
    pasteur = models.ForeignKey(Membre, on_delete=models.CASCADE)
    grade = models.ForeignKey(Grade, on_delete=models.CASCADE, null=True)
    institut = models.ForeignKey(Institut, on_delete=models.CASCADE, null=True, blank=True)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)
    grade_actuel = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)  # sauvegarde de la graduation

        # --- Mettre à jour le grade précédent ---
        precedent = (
            Graduation.objects.filter(
                pasteur=self.pasteur,
                date_debut__lt=self.date_debut
            ).order_by('-date_debut').first()
        )
        if precedent:
            precedent.date_fin = self.date_debut
            super(Graduation, precedent).save(update_fields=["date_fin"])

        # --- Identifier le grade actuel ---
        graduations = Graduation.objects.filter(pasteur=self.pasteur).order_by('-date_debut')
        if graduations.exists():
            dernier = graduations.first()
            Graduation.objects.filter(pasteur=self.pasteur).update(grade_actuel=False)
            dernier.grade_actuel = True
            super(Graduation, dernier).save(update_fields=["grade_actuel"])

            # 🔥 Mettre à jour IdentificationPasteur
            try:
                id_pasteur = IdentificationPasteur.objects.get(membre=self.pasteur)
                id_pasteur.grade = dernier.grade
                id_pasteur.save(update_fields=["grade"])
            except IdentificationPasteur.DoesNotExist:
                # si pas encore créé, on ignore ou on peut le créer automatiquement
                pass

    def __str__(self):
        return f"{self.pasteur.nom} - {self.grade}"

    class Meta:
        managed = True
        verbose_name = 'Graduation'
        verbose_name_plural = 'Graduations'


class Ministere(TimeStampedModel):
    libelle= models.CharField(max_length=100,verbose_name="Libellé du ministère")
    def __str__(self):
        return self.libelle

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Ministere'
        verbose_name_plural = 'Ministeres'

class IdentificationPasteur(TimeStampedModel):
    membre = models.OneToOneField(Membre, on_delete=models.CASCADE)
    matricule = models.CharField(max_length=10,null=True, blank=True,verbose_name="Matricule pastoral")
    ministere = models.ForeignKey(Ministere, on_delete=models.CASCADE,null=True,verbose_name="Ministère")
    date_naissance = models.DateField()
    lieu_naissance = models.CharField(max_length=255)
    grade = models.ForeignKey(Grade, on_delete=models.CASCADE,null=True, blank=True)
    date_entree_institut = models.DateField(null=True, blank=True)
    date_sortie_institut = models.DateField(null=True, blank=True)
    date_proposanat = models.DateField(null=True, blank=True)
    date_ordination = models.DateField(null=True, blank=True)
    nom_pere = models.CharField("Fils de", max_length=255)
    nom_mere = models.CharField("Et de", max_length=255)
    numero_cni_passeport = models.CharField(max_length=100)
    nationalite = models.ForeignKey(Nationalite, on_delete=models.CASCADE)
    email = models.EmailField()
    contacts = models.TextField(help_text="Saisir tous vos contacts")
    niveau_etude = models.CharField("Niveau d'étude (précisez le diplôme)", max_length=255)
    domaine_formation = models.CharField(max_length=255,null=True, blank=True)
    profession_avant_vocation = models.CharField(max_length=255,null=True, blank=True)
    declare_cnps = models.BooleanField("Êtes-vous déclaré à la CNPS ?")
    numero_cnps = models.CharField("N° CNPS", max_length=100, null=True, blank=True)
    nombre_annee = models.IntegerField(default=0)
    nombre_enfant = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.membre.nom}"


    @property
    def annees_experience(self):
        """Calcule le nombre d'années d'expérience en fonction de la date d'entrée"""
        if self.date_entree_institut:
            today = date.today()
            diff = today.year - self.date_entree_institut.year
            # Ajuster si la date d'anniversaire n'est pas encore passée cette année
            if (today.month, today.day) < (self.date_entree_institut.month, self.date_entree_institut.day):
                diff -= 1
            return diff
        return 0
    
    @property
    def grade_eligible(self):
        """Retourne le grade auquel le pasteur est éligible selon ses années d'expérience"""
        annees = self.annees_experience
        # Chercher le grade dont la plage correspond
        grade = Grade.objects.filter(
            nombre_annee_min__lte=annees,
            nombre_annee_max__gte=annees
        ).first()
        return grade

    @property
    def comparaison_grade(self):
        """
        Compare le grade actuel du pasteur et le grade auquel il est éligible.
        Retourne un message explicite.
        """
        if not self.grade:
            return "Aucun grade actuel enregistré"

        eligible = self.grade_eligible

        if not eligible:
            return f"Aucun grade défini pour {self.annees_experience} année(s)."

        if self.grade == eligible:
            return f"{self.membre.nom} est déjà au grade correct : {eligible.grade}."
        else:
            return f"{self.membre.nom} est actuellement {self.grade.grade}, mais il est éligible pour {eligible.grade}."

    def save(self, *args, **kwargs):
        # Mettre à jour le champ nombre_annee avant chaque sauvegarde
        self.nombre_annee = self.annees_experience
        super().save(*args, **kwargs)

    class Meta:
        managed = True
        verbose_name = "Identification du Pasteur"
        verbose_name_plural = "Identifications des Pasteurs"


class Sanctions(TimeStampedModel):
    TYPE_SANCTION_CHOICES = [
        ("SUSPENSION", "suspenssion"),
        ("RADIATION", "Radiation"),
    ]
    pasteur = models.ForeignKey(
        IdentificationPasteur,
        on_delete=models.CASCADE,
        related_name='sanction_disciplinaire'  # pour le pasteur stagiaire
    )
    
    Motif = models.TextField(null=True, blank=True)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)
    temps_ecoule = models.IntegerField(default=0,editable=False)
    type_sanction = models.CharField(max_length=20,choices=TYPE_SANCTION_CHOICES,null=True,blank=True,)
 
    def __str__(self):
        return F"Le pasteur {self.pasteur} est {self.type_sanction} pour {self.Motif}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'sanction'
        verbose_name_plural = 'sanctions'


class StageEcole(TimeStampedModel):
    pasteur = models.ForeignKey(
        IdentificationPasteur,
        on_delete=models.CASCADE,
        related_name='stages_en_tant_que_stagiaire'  # pour le pasteur stagiaire
    )
    institut = models.ForeignKey(Institut, on_delete=models.CASCADE)
    localite = models.ForeignKey(Localite, on_delete=models.CASCADE, null=True, blank=True)
    superviseur = models.ForeignKey(
        IdentificationPasteur,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='stages_en_tant_que_superviseur'  # pour le pasteur superviseur
    )
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.pasteur.membre.nom} - {self.institut.nom} ({self.date_debut} → {self.date_fin or 'en cours'})"


class RapportStage(TimeStampedModel):
    stage = models.OneToOneField(
        StageEcole,
        on_delete=models.CASCADE,
        related_name='rapport'
    )
    fichier = models.FileField(upload_to='rapports_stage/')
    commentaire = models.TextField(null=True, blank=True)
    date_soumission = models.DateField(auto_now_add=True)

    def __str__(self):
        return f"Rapport de {self.stage.pasteur.membre.nom} - {self.stage.institut.nom}"



class DossierMariage(TimeStampedModel):
    NOUVEAU = "NOUVEAU"
    REMARIAGE = "REMARIAGE"
    TYPE_MARIAGE_CHOICES = [
        (NOUVEAU, "Nouveau mariage"),
        (REMARIAGE, "Remariage"),
    ]
    # Infos mariage
    pasteur = models.ForeignKey(IdentificationPasteur, on_delete=models.CASCADE)
    date_mariage = models.DateField("Date de mariage", null=True, blank=True)
    type_mariage = models.CharField(
        "Précisez (Nouveau mariage ou Remariage)",
        max_length=10,
        choices=TYPE_MARIAGE_CHOICES,
        null=True,
        blank=True,
    )
 
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    date_naissance = models.DateField("Date de naissance de l’épouse", null=True, blank=True)
    niveau_etude = models.CharField("Niveau d’étude de l’épouse", max_length=150, null=True, blank=True)
    profession = models.CharField("Profession de l’épouse", max_length=150, null=True, blank=True)
    cni = models.CharField("N° CNI de l’épouse",max_length=50,unique=True,help_text="Numéro de la carte nationale d’identité",)
    contact = models.CharField("Contact de l’épouse",max_length=30,)
    nombre_enfants = models.PositiveIntegerField("Nombre d'enfants",default=0,)

    class Meta:
        verbose_name = "Dossier de mariage"
        verbose_name_plural = "Dossiers de mariage"
        ordering = ["-date_mariage"]
        constraints = [
            models.UniqueConstraint(fields=["pasteur", "membre"], name="unique_mariage_par_pasteur_et_epouse"),
        ]

    def clean(self):
        # Vérifier s'il existe déjà un mariage avec le même pasteur et la même épouse
        if DossierMariage.objects.exclude(pk=self.pk).filter(pasteur=self.pasteur, membre=self.membre).exists():
            raise ValidationError("Un dossier avec ce pasteur et cette épouse existe déjà.")

    def __str__(self):
        return f"{self.membre} — {self.get_type_mariage_display() or 'Non précisé'}"


class Enfant(TimeStampedModel):
    pasteur = models.ForeignKey(
        IdentificationPasteur,
        on_delete=models.CASCADE,
        related_name="enfants",
        null=True
    )
    dossier = models.ForeignKey(
        DossierMariage,
        on_delete=models.CASCADE,
        related_name="enfants"
    )
    enfant = models.ForeignKey(Membre, on_delete=models.CASCADE)
    date_naissance = models.DateField("Date de naissance", null=True, blank=True)
    niveau_etude_profession = models.CharField(
        "Niveau d'étude ou profession",
        max_length=150,
        null=True,
        blank=True
    )

    class Meta:
        verbose_name = "Enfant"
        verbose_name_plural = "Enfants"
        ordering = ["enfant"]
        constraints = [
            models.UniqueConstraint(fields=["pasteur", "enfant"], name="unique_enfant_par_pasteur"),
        ]

    def clean(self):
        # Vérifier s’il existe déjà le même enfant dans le dossier
        if Enfant.objects.exclude(pk=self.pk).filter(pasteur=self.pasteur, enfant=self.enfant).exists():
            raise ValidationError("Cet enfant est déjà enregistré pour ce dossier.")

    def __str__(self):
        return f"{self.enfant} ({self.date_naissance or 'Date inconnue'})"


class Listefonction(TimeStampedModel): # pasteur principal ...
    fonct = models.CharField(max_length=100)
    def __str__(self):
        return self.fonct 

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'listefonction'
        verbose_name_plural = 'listefonctions'

class Pasteurs(TimeStampedModel): # Historique de graduation des pasteurs
    pasteur = models.ForeignKey(Membre, on_delete=models.CASCADE,null=True)
    grade = models.ForeignKey(Grade, on_delete=models.CASCADE)

    def __str__(self):
        return self.pasteur.nom 

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Pasteurs'
        verbose_name_plural = 'Pasteurss'

class Postes(TimeStampedModel): #président national ...
    poste = models.CharField(max_length=100)
    def __str__(self):
        return self.poste 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Postes'
        verbose_name_plural = 'Postess'

class Mespostes(TimeStampedModel):
    pasteur = models.ForeignKey(Membre, on_delete=models.CASCADE,null=True)
    poste = models.ForeignKey(Postes, on_delete=models.CASCADE)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True)
    estnation = models.BooleanField()
    def __str__(self):
        return self.poste.poste 

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'mespostes'
        verbose_name_plural = 'mespostess'


class Postes_institut(models.Model):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    poste = models.ForeignKey(Postes, on_delete=models.CASCADE)
    institut = models.ForeignKey(Institut, on_delete=models.CASCADE)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True,blank=True)
    enseignant = models.BooleanField(default=False)
    def __str__(self):
        return F"{self.membre.nom} ({self.poste.poste} de l'institut de {self.institut.nom})"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Postes_institut'
        verbose_name_plural = 'Postes_instituts'


class fonctionmembre(TimeStampedModel):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    fonction = models.ForeignKey(Listefonction, on_delete=models.CASCADE)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True)
    def __str__(self):
        return self.fonction.fonct 

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'fonctionmembre'
        verbose_name_plural = 'fonctionmembres'

class Listeresponsabilite(TimeStampedModel):
    libelle = models.CharField(max_length=100)
    def __str__(self):
        return self.libelle or "Sans libellé"

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Listeresponsabilite'
        verbose_name_plural = 'Listeresponsabilites'

class Listedepartement(TimeStampedModel): # EEADCI
    nom = models.CharField(max_length=100)
    def __str__(self):
        return self.nom

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Listedepartement'
        verbose_name_plural = 'Listedepartements'

class Mesdepartements(TimeStampedModel):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    departement = models.ForeignKey(Listedepartement, on_delete=models.CASCADE)
    responsabilite = models.ForeignKey(Listeresponsabilite, on_delete=models.CASCADE)
    type = models.CharField(choices=[('nationale','Nationale'), ('regional','Régionale'), ('locale','Locale')], max_length=20,null=True)
    def __str__(self):
        return F"Le membre {self.membre.nom} appartient à {self.departement.nom}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Mesdepartement'
        verbose_name_plural = 'Mesdepartements'

class Responsabilite(TimeStampedModel):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    responsabilite = models.ForeignKey(Listeresponsabilite, on_delete=models.CASCADE)
    type = models.CharField(choices=[('nationale','Nationale'), ('regional','Régionale'), ('locale','Locale')], max_length=20,null=True)
    actif = models.BooleanField(default=False,verbose_name="Active")
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)
    def __str__(self):
        return self.responsabilite.libelle

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Responsabilite'
        verbose_name_plural = 'Responsabilites'

class Culte(TimeStampedModel):
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE)
    type = models.CharField(choices=[('lundi','Lundi'), ('mardi','Mardi'), ('mercredi','Mercredi'),('jeudi','Jeudi'),('vendredi','Vendredi'), ('samedi','Samedi'),  ('dimanche','Dimanche')], max_length=20)
    date = models.DateField()
    nombre_hommes = models.IntegerField(default=0)
    nombre_femmes = models.IntegerField(default=0)
    ecodim_enfants = models.IntegerField(default=0, blank=True)
    nombre_participants = models.IntegerField(default=0, editable=True)

    def clean(self):
        super().clean()

        if self.date and self.type:
            weekday = self.date.weekday()  # lundi=0, mardi=1, ..., dimanche=6

            mapping = {
                "lundi":0,
                "mardi": 1,
                "mercredi": 2,
                "jeudi": 3,
                "vendredi": 4,
                "samedi": 5,
                "dimanche": 6,
            }

            if mapping[self.type] != weekday:
                raise ValidationError({
                    "date": f"La date sélectionnée n’est pas un {self.type}."
                })
        # --- 🔥 clé : déduire automatiquement le périmètre depuis la cible ---
    def infer_scope_from_instance(self):
        """
        Remplit scope_* automatiquement selon la cible:
        - EgliseLocale -> local + (scope_eglise, scope_region)
        - EgliseMissionnaire -> national (par défaut)
        """
        # remet à None si on change de cible
        self.scope_level   = None
        self.scope_eglise  = None
        self.scope_region  = None
        self.scope_institut= None

        eglise = self.eglise
        if not eglise:
            return

        if isinstance(eglise, EgliseLocale):
            # périmètre local = église + région
            self.scope_level  = "local"
            self.scope_eglise = eglise
            # si l’église a une région, on la pose aussi
            try:
                if getattr(eglise, "region_id", None):
                    self.scope_region = eglise.region
            except Exception:
                pass

        elif isinstance(eglise, EgliseMissionnaire):
            # pour le moment, on promeut au périmètre national
            # (tu pourras affiner plus tard par pays/ville si tu le souhaites)
            self.scope_level = "national"


    def save(self, *args, **kwargs):
        # Calcul automatique du total
        self.nombre_participants = (
            (self.nombre_hommes or 0) +
            (self.nombre_femmes or 0) +
            (self.ecodim_enfants or 0)
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.eglise.nom} - {self.type} ({self.date})"

    class Meta:
        managed = True
        verbose_name = 'Culte'
        verbose_name_plural = 'Cultes'
        # contrainte d’unicité
        constraints = [
        models.CheckConstraint(
            check=Q(nombre_hommes__gte=0) & Q(nombre_femmes__gte=0) & Q(ecodim_enfants__gte=0),
            name="participants_non_negatifs"
        ),
        models.UniqueConstraint(
            fields=['eglise', 'date', 'type'],
            name='unique_culte_par_eglise_date_type'
        )
    ]


from decimal import Decimal
from django.core.exceptions import ValidationError

class Dime(TimeStampedModel):
    eglise  = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE, db_index=True)
    pasteur = models.ForeignKey(Membre, on_delete=models.CASCADE, null=True, blank=True, db_index=True)
    montant = models.DecimalField(max_digits=10, decimal_places=2)
    date    = models.DateField(db_index=True)

    def __str__(self):
        nom_pasteur = getattr(self.pasteur, "nom", "—")
        nom_eglise  = getattr(self.eglise, "nom", "—")
        return f"Dîme du pasteur {nom_pasteur} / {nom_eglise} ({self.date})"

    # ---------- Scope auto depuis église (et fallback via pasteur) ----------
    def infer_scope_from_instance(self):
        """
        1) Si l'église est connue -> scope local + région de l'église
        2) Sinon, tenter via le pasteur:
            - scope_* déjà imprimés sur Membre
            - sinon via Membre.cible (GFK) s'il pointe une EgliseLocale
        """
        # 1) chemin direct : on a l'église
        if self.eglise_id:
            region = getattr(self.eglise, "region", None)
            self._fill_scope_from(eglise=self.eglise, region=region)
            return

        # 2) fallback via pasteur
        m = getattr(self, "pasteur", None)
        if not m:
            return

        # 2a) si Membre a déjà son scope imprimé
        if m.scope_level or m.scope_eglise_id or m.scope_region_id or m.scope_institut_id:
            self._fill_scope_from(
                eglise=m.scope_eglise,
                region=m.scope_region,
                institut=m.scope_institut,
            )
            if not self.scope_level:
                self.scope_level = m.scope_level
            return

        # 2b) sinon, remonter via la cible (GFK)
        cible = getattr(m, "cible", None)
        if cible:
            if isinstance(cible, EgliseLocale):
                self._fill_scope_from(eglise=cible, region=getattr(cible, "region", None))
                return
            # Si tu as EgliseMissionnaire, tu peux forcer national ici
            # if isinstance(cible, EgliseMissionnaire):
            #     self.scope_level = self.scope_level or "national"

    # ---------- Validation douce ----------
    def clean(self):
        errors = {}
        # montant >= 0
        if self.montant is not None and Decimal(self.montant) < 0:
            errors["montant"] = "Le montant doit être positif."

        # cohérence pasteur / église (si on peut la déduire)
        if self.pasteur_id:
            # si le pasteur est attaché à une église via cible=EgliseLocale, on vérifie
            cible = getattr(self.pasteur, "cible", None)
            if isinstance(cible, EgliseLocale) and self.eglise_id and cible.pk != self.eglise_id:
                errors["pasteur"] = "Le pasteur sélectionné n’appartient pas à cette église."
            # si tu veux forcer le statut 'Pasteur'
            if getattr(self.pasteur, "status", None):
                lib = getattr(self.pasteur.status, "libelle", "")
                if lib and lib.lower() != "pasteur":
                    errors["pasteur"] = "Le membre sélectionné n’a pas le statut 'Pasteur'."

        if errors:
            raise ValidationError(errors)

    class Meta:
        managed = True
        verbose_name = "Dîme"
        verbose_name_plural = "Dîmes"
        indexes = [
            models.Index(fields=["eglise", "date"], name="idx_dime_eglise_date"),
            models.Index(fields=["scope_eglise", "date"], name="idx_dime_scopeeglise_date"),
        ]
        ordering = ["-date", "-id"]


class Bapteme(TimeStampedModel):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    date = models.DateField(null=True)
    annee = models.CharField(max_length=5)
    def __str__(self):
        return self.membre.nom

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Bapteme'
        verbose_name_plural = 'Baptemes'


class Mariage(TimeStampedModel):
    membre_homme = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name='mariage_homme')
    membre_femme = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name='mariage_femme')
    date = models.DateField()
    def __str__(self):
        return self.membre_homme.nom

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Mariage'
        verbose_name_plural = 'Mariages'


class Obseques(TimeStampedModel):
    CAUSE_CHOICES = [
        ("MALADIE_COURTE", "Des suites d'une courte maladie"),
        ("MALADIE_LONGUE", "Des suites d'une longue maladie"),
        ("ACCIDENT", "Accident"),
        ("NOYADE", "Noyade"),
        ("SINISTRE", "Sinistre"),
    ]
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE,null=True)
    date_deces = models.DateField()
    lieu_deces = models.CharField(max_length=250,null=True)
    cause_deces = models.CharField(max_length=20,choices=CAUSE_CHOICES,null=True,blank=True)
    def __str__(self):
        return F"{self.membre.nom} décédé le {self.date_deces}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Obseques'
        verbose_name_plural = 'Obsequess'

class Cotisation(TimeStampedModel):
    paiement_eglise = models.BooleanField(default=True)
    fonds_caisse = models.BooleanField(default=False)
    obseques = models.ForeignKey(Obseques, on_delete=models.CASCADE,null=True,blank=True)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE,null=True,blank=True)
    pasteur = models.ForeignKey(IdentificationPasteur, on_delete=models.CASCADE,null=True,blank=True)
    date = models.DateField()
    montant = models.DecimalField(max_digits=10, decimal_places=2)
    def __str__(self):
        return F"Cotisation pour le décès survenu le {self.obseques.date_deces} du pasteur {self.obseques.membre.nom}"

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Cotisation'
        verbose_name_plural = 'Cotisations'


class Affectation(TimeStampedModel):
    pasteur = models.ForeignKey(
        Membre, 
        on_delete=models.CASCADE, 
        related_name="affectations_pasteur"
    )
    region = models.ForeignKey(Region, on_delete=models.CASCADE,null=True)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE,null=True)
    poste = models.ForeignKey(Listefonction, on_delete=models.CASCADE,null=True)
    date_debut = models.DateField(verbose_name="Date de prise de fonction")
    date_fin = models.DateField(null=True, blank=True)
    superviseur = models.ForeignKey(
        Membre, 
        on_delete=models.CASCADE, 
        null=True, 
        related_name="affectations_superviseur"
    )
    def __str__(self):
        return self.pasteur.nom

    class Meta:
        # db_table = ''
        managed = True
        verbose_name = 'Affectation'
        verbose_name_plural = 'Affectations'


class Journal(TimeStampedModel):
    nom = models.CharField(max_length=255)
    prix = models.IntegerField(null=True,blank=True)
    photo = models.ImageField(upload_to="photos/", null=True, blank=True)

    def __str__(self):
        return self.nom

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Journal'
        verbose_name_plural = 'Journals'


class Rencontre(TimeStampedModel):
    type = models.CharField(choices=[('pastorale','Pastorale'), ('convention','Convention')], max_length=20)
    date_debut = models.DateField()
    date_fin = models.DateField(null=True, blank=True)
    logo = models.ImageField(upload_to="photos/", null=True, blank=True)
    lieu = models.CharField(max_length=100)
    montant_participation = models.IntegerField(null=True,blank=True)
    nombre_attendu = models.IntegerField(null=True)
    nombre_participant = models.IntegerField(null=True,blank=True,editable=False)
    montant_attendu = models.IntegerField(null=True,blank=True)
    montant_obtenu = models.IntegerField(null=True,blank=True,editable=False)
    def __str__(self):
        return f"{self.get_type_display()} -du {self.date_debut} au {self.date_fin} à {self.lieu}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Rencontre'
        verbose_name_plural = 'Rencontres'

class Kit(TimeStampedModel):
    libelle = models.CharField(max_length=255)
    prix = models.IntegerField(null=True,blank=True)
    def __str__(self):
        return self.libelle

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Kit'
        verbose_name_plural = 'Kits'

class Kit_rencontre(TimeStampedModel):
    rencontre = models.ForeignKey(Rencontre, on_delete=models.CASCADE)
    kit = models.ForeignKey(Kit, on_delete=models.CASCADE)
    def __str__(self):
        kit_libelle = self.kit.libelle if self.kit else "Kit inconnu"
        rencontre_type = self.rencontre.type if self.rencontre else "Rencontre inconnue"
        return f"{kit_libelle} de la {rencontre_type}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Kit_rencontre'
        verbose_name_plural = 'Kit_rencontres'
        


class JournalProd(TimeStampedModel):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE,verbose_name="Journal")
    quantite_pro = models.IntegerField(null=True,blank=True,verbose_name="Quantité produite")
    cout_unitaire_pro = models.IntegerField(null=True,blank=True,verbose_name="Coût unitaire de production")
    cout_total_pro = models.IntegerField(null=True,blank=True,verbose_name="Coût total de production")
    date_pro =  models.DateField(verbose_name="Date de production")
    quantite_vendue = models.IntegerField(null=True,blank=True,verbose_name="Quantité vendue")
    cout_total_vente = models.IntegerField(null=True,blank=True,verbose_name="Coût total des ventes")
    photo = models.ImageField(upload_to="photos/", null=True, blank=True)

    def __str__(self):
        return self.journal.nom

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Journal'
        verbose_name_plural = 'Journals'


class Journal_vendu(TimeStampedModel):
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE)
    rencontre = models.ForeignKey(Rencontre, on_delete=models.CASCADE,null=True)
    quantite_vendu = models.IntegerField(default=0)
    cout_total = models.IntegerField(null=True,blank=True)
    def __str__(self):
        pass

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Journal_vendu'
        verbose_name_plural = 'Journal_vendus'

class Journal_distribution(TimeStampedModel):
    type = models.CharField(choices=[('region','Région'), ('eglise','Eglise')], max_length=20)
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE)
    region = models.ForeignKey(Region, on_delete=models.CASCADE,null=True)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE,null=True)
    quantite_distribue = models.IntegerField(default=0)
    cout_total = models.IntegerField(null=True,blank=True)
    def __str__(self):
        return F"{self.quantite_distribue} Journaux {self.journal.nom}S envoyés" 

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Journal_distribution'
        verbose_name_plural = 'Journal_distributions'


class Detail_vente_journal(TimeStampedModel):
    journal = models.ForeignKey(Journal_vendu, on_delete=models.CASCADE)
    a_une_rencontre = models.BooleanField(default=True)
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    quantite = models.IntegerField(default=0)
    cout = models.IntegerField(null=True,blank=True)
    def __str__(self):
        pass

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Detail_vente_journal'
        verbose_name_plural = 'Detail_vente_journals'


from django.db import models, transaction
from django.db.models import Q, Sum
from django.urls import reverse
import uuid

class Inscription(TimeStampedModel):
    rencontre = models.ForeignKey(Rencontre, on_delete=models.CASCADE, db_index=True)
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE, db_index=True)
    a_paye = models.BooleanField(default=False)
    montant_paye = models.IntegerField(null=True, blank=True)
    type_paiement = models.CharField(
        choices=[('espece','Espèce'), ('enligne','En ligne')],
        max_length=20
    )
    token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('rencontre', 'membre'),
                name='unique_inscription_par_rencontre_membre'
            ),
        ]
        managed = True
        verbose_name = 'Inscription'
        verbose_name_plural = 'Inscriptions'

    def __str__(self):
        return f"{self.membre} - {self.rencontre}"

    # ---------- Logique métier ----------
    def _montant_participation_reference(self) -> int:
        """Montant de référence de la rencontre (fallback 0)."""
        return int(self.rencontre.montant_participation or 0)

    @transaction.atomic
    def save(self, *args, **kwargs):
        # 1) Ajuster montant_paye
        if self.a_paye:
            # Si l’appelant a fixé manuellement, on respecte.
            if self.montant_paye is None:
                self.montant_paye = self._montant_participation_reference()
        else:
            self.montant_paye = 0

        # 2) Sauvegarde
        super().save(*args, **kwargs)

        # 3) Répartition (facultatif: seulement si payé)
        self._repartir_montant(only_if_paid=True)

        # 4) Mettre à jour les stats de la rencontre
        self._update_rencontre_stats()

    @transaction.atomic
    def delete(self, *args, **kwargs):
        super().delete(*args, **kwargs)
        self._update_rencontre_stats()

    def _update_rencontre_stats(self):
        agg = (Inscription.objects
               .filter(rencontre=self.rencontre)
               .aggregate(
                   total_participants=models.Count('id'),
                   total_montant=Sum('montant_paye')
               ))
        self.rencontre.nombre_participant = agg['total_participants'] or 0
        self.rencontre.montant_obtenu = agg['total_montant'] or 0
        self.rencontre.save(update_fields=['nombre_participant', 'montant_obtenu'])

    def _repartir_montant(self, only_if_paid: bool = True):
        """
        Crée les lignes de Repartition_participation pour les kits de la rencontre.
        - Si only_if_paid=True: on ne répartit que si a_paye=True.
        - Montant par kit = prix du kit (comptabilité “au réel kit”).
        """
        if only_if_paid and not self.a_paye:
            Repartition_participation.objects.filter(inscription=self).delete()
            return

        # On repart de zéro pour rester idempotent
        Repartition_participation.objects.filter(inscription=self).delete()

        kits = Kit_rencontre.objects.filter(rencontre=self.rencontre).select_related('kit')

        # Somme théorique des kits (info utile pour contrôle)
        somme_kits = 0
        bulk = []
        for kr in kits:
            prix = int(kr.kit.prix or 0)
            somme_kits += prix
            bulk.append(Repartition_participation(
                inscription=self,
                kit_rencontre=kr,
                montant_paye=prix
            ))
        if bulk:
            Repartition_participation.objects.bulk_create(bulk)

        # Optionnel: si tu veux garder une cohérence info :
        # - on n’écrase pas montant_paye, mais on peut loguer un écart
        #   entre 'montant_paye' et 'somme_kits' (via un champ d’audit, un signal, etc.).
        # Exemple (log console):
        # if self.montant_paye and somme_kits != self.montant_paye:
        #     logger.warning("Ecart montant inscrit=%s vs somme_kits=%s (inscription=%s)",
        #                    self.montant_paye, somme_kits, self.pk)


# models.py
from django.db import models
from django.utils import timezone

class Paiement(TimeStampedModel):
    class Mode(models.TextChoices):
        CASH = "cash", "Espèces"
        WAVE   = "wave", "Wave"
        OM   = "om", "Orange Money"
        MOMO = "momo", "MTN MoMo"
        CARD = "card", "Carte bancaire"

    class Statut(models.TextChoices):
        PENDING = "pending", "En attente"
        SUCCESS = "success", "Réussi"
        FAILED  = "failed", "Échoué"

    inscription      = models.ForeignKey(Inscription, on_delete=models.CASCADE, related_name="paiements")
    mode             = models.CharField(max_length=10, choices=Mode.choices)
    montant          = models.PositiveIntegerField()
    reference        = models.CharField(max_length=64, unique=True)   # renvoyée par le PSP (ou générée côté serveur)
    provider_message = models.CharField(max_length=255, blank=True)
    statut           = models.CharField(max_length=10, choices=Statut.choices, default=Statut.PENDING)
    initiated_at     = models.DateTimeField(default=timezone.now)
    paid_at          = models.DateTimeField(null=True, blank=True)
    raw_payload      = models.JSONField(default=dict, blank=True)

    def mark_success(self, provider_msg="OK"):
        self.statut = self.Statut.SUCCESS
        self.paid_at = timezone.now()
        self.provider_message = provider_msg
        self.save(update_fields=["statut", "paid_at", "provider_message"])

        # >>> écriture cohérente sur l’inscription :
        ins = self.inscription
        ins.montant_paye = (ins.montant_paye or 0) + self.montant
        # si tu as un statut paiement sur Inscription :
        if hasattr(ins, "statut_paiement"):
            ins.statut_paiement = "PAID"
        ins.save(update_fields=["montant_paye"] + (["statut_paiement"] if hasattr(ins, "statut_paiement") else []))

    def mark_failed(self, provider_msg="FAILED"):
        self.statut = self.Statut.FAILED
        self.provider_message = provider_msg
        self.save(update_fields=["statut", "provider_message"])



class Repartition_participation(TimeStampedModel):
    inscription = models.ForeignKey(Inscription, on_delete=models.CASCADE)
    kit_rencontre = models.ForeignKey(Kit_rencontre, on_delete=models.CASCADE)
    montant_paye = models.IntegerField(null=True,blank=True)
    def __str__(self):
        return f"Montant de {self.kit_rencontre.kit.libelle} pour {self.inscription.rencontre.type} à {self.inscription.rencontre.lieu}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Repartition_participation'
        verbose_name_plural = 'Repartition_participations'

class Assurance(TimeStampedModel):
    libelle = models.CharField(max_length=255)
    assureur = models.CharField(max_length=255,null=True)
    montant_a_payer = models.IntegerField(null=True,blank=True)
    frequence = models.CharField(choices=[('mois','Par mois'), ('tirmestre','Par trimestre'), ('semestre','Par semestre'), ('année','Par an')], max_length=20,default='Par mois')
    age = models.IntegerField(default=65)

    def __str__(self):
        return self.libelle
    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Assurance'
        verbose_name_plural = 'Assurances'

class Assure(TimeStampedModel):
    assurance = models.ForeignKey(Assurance, on_delete=models.CASCADE)
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    montant_a_payer = models.IntegerField(null=True,blank=True)
    date_effet = models.DateField()
    def __str__(self):
        return self.membre.nom
    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Assure'
        verbose_name_plural = 'Assures'

class Ayant_droit(TimeStampedModel):
    assure = models.ForeignKey(Assure, on_delete=models.CASCADE)
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE)
    def __str__(self):
        return f"Ayant droit {self.membre.nom} de {self.assure.membre.nom} au projet {self.assure.assurance.libelle}"
    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Ayant_droit'
        verbose_name_plural = 'Ayant_droits'

class Paiement_assure(TimeStampedModel):
    assurance = models.ForeignKey(Assurance, on_delete=models.CASCADE,null=True)
    assure = models.ForeignKey(Assure, on_delete=models.CASCADE)
    montant_a_payer = models.IntegerField(null=True,blank=True)
    date_de_paiement = models.DateField()
    def __str__(self):
        return f"Paiement de {self.assure.membre.nom} pour {self.assure.assurance.libelle}"
    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'paiement_assure'
        verbose_name_plural = 'paiement_assures'
        indexes = [
            models.Index(fields=["assure", "date_de_paiement"], name="idx_paiement_assure_date"),
        ]


class Amadci(TimeStampedModel):
    eglise = models.ForeignKey(
        EgliseLocale,
        on_delete=models.CASCADE,
        verbose_name="Église locale"
    )
    responsable = models.ForeignKey(
        Membre,
        on_delete=models.CASCADE,
        verbose_name="Responsable"
    )

    montant_odh = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant ODH"
    )
    montant_eglise = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Contribution de l'église"
    )
    montant_pain_mission = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant pain missionnaire"
    )
    montant_journee = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant de la journée de l'AMDACI"
    )

    tournee_missionnaire = models.BooleanField(
        default=False,
        verbose_name="Tournée missionnaire",
        help_text="Cochez si c'est une tournée missionnaire"
    )
    montant_tourne = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant de la tournée"
    )
    missionnaire_destinataire = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        verbose_name="Missionnaire destinataire"
    )

    don = models.BooleanField(
        default=False,
        verbose_name="Don",
        help_text="Cochez si c'est un don"
    )
    montant_don = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant du don"
    )
    don_destinataire = models.CharField(
        max_length=100,
        null=True,
        blank=True,
        verbose_name="Destinataire du don"
    )

    montant_total = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant total"
    )
    date_de_paiement = models.DateField(
        verbose_name="Date de paiement"
    )

    def __str__(self):
        return f"AMADCI {self.id} - {self.eglise} - {self.date_de_paiement}"

    class Meta:
        db_table = 'amadci'
        managed = True
        verbose_name = 'AMADCI'
        verbose_name_plural = 'AMADCIs'



class Cnet(TimeStampedModel):
    eglise = models.ForeignKey(
        EgliseLocale,
        on_delete=models.CASCADE,
        verbose_name="Église locale"
    )
    responsable = models.ForeignKey(
        Membre,
        on_delete=models.CASCADE,
        verbose_name="Responsable"
    )

    montant_ami_institut = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant Amis de l'Institut"
    )
    montant_eglise = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Contribution de l'église"
    )
    montant_journee = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant de la journéed du CNET"
    )
    tournee_cnet = models.BooleanField(
        default=False,
        verbose_name="Tournée CNET",
        help_text="Cochez s'il y a eu une tournée CNET"
    )
    montant_tourne = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant de la tournée"
    )
    institut_tournee = models.ForeignKey(
    Institut, on_delete=models.CASCADE, null=True, blank=True, verbose_name="Campus en mission pour la tournée",related_name="cnet_tournees"
)
    don = models.BooleanField(
        default=False,
        verbose_name="Don",
        help_text="Cochez s'il y a eu un don"
    )
    montant_don = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant du don"
    )
    institut_don = models.ForeignKey(Institut, on_delete=models.CASCADE,null=True, blank=True,
                                     verbose_name="Campus destinataire du don",related_name="cnet_dons")

    montant_total = models.IntegerField(
        null=True,
        blank=True,
        verbose_name="Montant total"
    )
    date_de_paiement = models.DateField(
        verbose_name="Date de paiement"
    )

    def __str__(self):
        return f"Cnet {self.id} - {self.eglise} - {self.date_de_paiement} - Total: {self.montant_total or 0}"


    class Meta:
        db_table = 'cnet'
        managed = True
        verbose_name = 'Cnet'
        verbose_name_plural = 'Cnets'


class Projet(TimeStampedModel):
    typerepartition = models.CharField(choices=[('region','Par Région'), ('pasteur','Par Pasteur'), ('assemblee','Par Assemblée'), ('fidèle','Par Fidèle')], max_length=20,null=True)
    nom = models.CharField(max_length=255)
    cout = models.DecimalField(
    max_digits=12, decimal_places=2, null=True, blank=True
)
    date_demarrage = models.DateField()

    def __str__(self):
        return self.nom

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Projet'
        verbose_name_plural = 'Projets'


class Repartition(TimeStampedModel):
    projet = models.ForeignKey(Projet, on_delete=models.CASCADE)
    type_repartition = models.CharField(
        choices=[
            ('region','Par Région'),
            ('pasteur','Par Pasteur'),
            ('assemblee','Par Assemblée'),
            ('fidele','Par Fidèle')
        ],
        max_length=20
    )

    # Cible générique (Région, Pasteur, Assemblée, Fidèle, etc.)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    cible = GenericForeignKey('content_type', 'object_id')

    montant = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    # Parent (hiérarchie de répartition)
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="enfants"
    )

    def __str__(self):
        if self.parent:
            return f"{self.projet.nom} - {self.type_repartition} - {self.cible} (sous {self.parent.cible})"
        return f"{self.projet.nom} - {self.type_repartition} - {self.cible}"



class Montantgrade(TimeStampedModel):    
    projet = models.ForeignKey(Projet, on_delete=models.CASCADE)
    grade = models.ForeignKey(Grade, on_delete=models.CASCADE)
    montant = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    def __str__(self):
        return F"Un pasteur ayant {self.grade} paie le montant de {self.montant_eglise}"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Montantgrade'
        verbose_name_plural = 'Montantgrades'


class VersementProjet(TimeStampedModel):
    MOIS_CHOICES = [
    (1, "Janvier"),
    (2, "Février"),
    (3, "Mars"),
    (4, "Avril"),
    (5, "Mai"),
    (6, "Juin"),
    (7, "Juillet"),
    (8, "Août"),
    (9, "Septembre"),
    (10, "Octobre"),
    (11, "Novembre"),
    (12, "Décembre"),
]

    # On lie un versement à une répartition (pas directement au projet)
    repartition = models.ForeignKey(Repartition, on_delete=models.CASCADE, related_name="versements")
    montant = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    annee = models.PositiveIntegerField()
    mois = models.PositiveIntegerField(choices=MOIS_CHOICES)  # 1 -> Janvier, etc.
    
    date_versement = models.DateField()

    def __str__(self):
        mois_nom = calendar.month_name[self.mois]  # "January", "February" ...
        return f"{self.repartition} - {mois_nom} {self.annee} : {self.montant} FCFA"

    class Meta:
        verbose_name = "Versement Projet"
        verbose_name_plural = "Versements Projet"
        constraints = [
            models.UniqueConstraint(
                fields=["repartition", "annee", "mois"],
                name="unique_versement_repartition_annee_mois"
            )
        ]

class Service_eeadci(TimeStampedModel):
    service = models.CharField(max_length=255)
    niveau = models.CharField(
        choices=[
            ('national','National'),
            ('regional','Régional'),
            ('local','Local'),
        ],
        max_length=20,
        null=True, default='national',verbose_name="Niveau"
    )
    type = models.CharField(
        choices=[('medical','Médical'), ('educatif','Educatif'),('ecclesiastique','Ecclésiastique')],
        max_length=20, null=True
    )
    def __str__(self):
        return self.service

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Service_eeadci'
        verbose_name_plural = 'Service_eeadcis'


class fonctionpersonnel(TimeStampedModel):
    fonction = models.CharField(max_length=255)
    service = models.ForeignKey(Service_eeadci, on_delete=models.CASCADE, related_name='fonctions',null=True)

    def __str__(self):
        return self.fonction

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'fonctionpersonnel'
        verbose_name_plural = 'fonctionpersonnels'

class LieuDeTravail(TimeStampedModel):
    nom = models.CharField(max_length=255, null=True, blank=True)
    niveau = models.CharField(
    choices=[('national','National'), ('regional','Régional'), ('local','Local')],
    max_length=20, null=True, default='national',verbose_name="Niveau"
    )
    type = models.CharField(
        choices=[('medical','Médical'), ('educatif','Educatif'),('ecclesiastique','Ecclésiastique')],
        max_length=20, null=True
    )
    service = models.ForeignKey(Service_eeadci, on_delete=models.CASCADE, related_name='lieu',null=True)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.SET_NULL, null=True, blank=True)
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        eglise_nom = self.eglise.nom if getattr(self, "eglise", None) else "—"
        nom = self.nom or "Sans nom"
        return f"{nom} ({eglise_nom})"
    class Meta:
        managed = True
        verbose_name = 'Lieu de travail'
        verbose_name_plural = 'Lieux de travail'


class Personnel_EEADCI(TimeStampedModel):
    estchretien = models.BooleanField(default=True,verbose_name="Je suis chretien")
    estmembre = models.BooleanField(default=True,verbose_name="Je suis membre de l'EEADCI")
    personneleglise = models.BooleanField(default=False,verbose_name="Personnel à l'église")
    personnelregion = models.BooleanField(default=False,verbose_name="Personnel de la région")
    membre = models.ForeignKey(Membre, on_delete=models.SET_NULL, null=True, blank=True)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.SET_NULL, null=True, blank=True)
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True)
    nom = models.CharField(max_length=255,null=True,blank=True)
    votreeglise = models.CharField(max_length=255,null=True,blank=True,verbose_name="saisissez le nom de votre église")
    contact = models.CharField(max_length=20,null=True,blank=True)
    domicile = models.CharField(max_length=255,null=True,blank=True)
    service = models.ForeignKey(Service_eeadci, on_delete=models.CASCADE,null=True,blank=True)
    institut = models.ForeignKey(Institut, on_delete=models.CASCADE,null=True,blank=True)
    fonction = models.ForeignKey(fonctionpersonnel, on_delete=models.CASCADE)
    lieudetravail = models.ForeignKey(LieuDeTravail, on_delete=models.SET_NULL, null=True, blank=True,verbose_name="Lieu de travail")
    dateemboche = models.DateField(null=True,verbose_name="Date d'embauche")
    declare = models.BooleanField(default=False,verbose_name="est déclaré à la CNPS")
    n_cnps = models.CharField(max_length=255,null=True,blank=True,verbose_name="Numéro CNPS")

    def __str__(self):
        return self.nom


    def clean(self):
        # 1) estchretien False => estmembre False
        if self.estchretien is False and self.estmembre is True:
            self.estmembre = False  # on corrige “soft”
        # 2) cohérence lieudetravail vs service (voir section 2)
        self._validate_lt_vs_service()

    def _validate_lt_vs_service(self):
        """
        Valide que lieudetravail est cohérent avec le “niveau/scope” du service.
        Hypothèses:
          - Service_eeadci possède un champ `niveau` dans {'national','regional','local'}
          - LieuDeTravail possède: status ∈ {'national','regional','local'} (ou 'national' sinon),
            et éventuellement `region` / `eglise` (FK) utilisées par ton endpoint AJAX.
        Adapte les noms si besoin.
        """
        if not self.service or not self.lieudetravail:
            return

        service_niveau = getattr(self.service, "niveau", None)  # 'national' | 'regional' | 'local'
        lt = self.lieudetravail

        errors = {}

        if service_niveau == "national":
            # On attend un LT "national" (pas d’église/region forcées)
            if getattr(lt, "status", None) != "national":
                errors["lieudetravail"] = "Le lieu de travail doit être de niveau national pour ce service."
        elif service_niveau == "regional":
            if not self.region:
                errors["region"] = "La région est requise pour un service régional."
            # LT doit être dans la même région
            if getattr(lt, "region_id", None) != getattr(self, "region_id", None):
                errors["lieudetravail"] = "Le lieu de travail doit appartenir à la région sélectionnée."
        elif service_niveau == "local":
            if not self.eglise:
                errors["eglise"] = "L’église est requise pour un service local."
            # LT doit être dans la même église
            if getattr(lt, "eglise_id", None) != getattr(self, "eglise_id", None):
                errors["lieudetravail"] = "Le lieu de travail doit appartenir à l’église sélectionnée."

        if errors:
            raise ValidationError(errors)

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'Personnel_EEADCI'
        verbose_name_plural = 'Personnel_EEADCIs'
        constraints = [
            # existants …
            # estmembre ⇒ estchretien (équivalent logique: estchretien OR (NOT estmembre))
            models.CheckConstraint(
                check=models.Q(estchretien=True) | models.Q(estmembre=False),
                name="chk_estmembre_implies_estchretien",
            ),
        ] + [
            # tes UniqueConstraint existants
            models.UniqueConstraint(
                fields=["membre", "service", "fonction"],
                condition=models.Q(estmembre=True),
                name="unique_membre_service_fonction",
            ),
            models.UniqueConstraint(
                fields=["nom", "contact", "service", "fonction"],
                condition=models.Q(estmembre=False),
                name="unique_nom_contact_service_fonction",
            ),
        ]



class DetailLieuDeTravail(TimeStampedModel):
    Lieudetravail = models.ForeignKey(LieuDeTravail, on_delete=models.SET_NULL, null=True, blank=True,verbose_name="Lieu de travail")
    agent = models.ForeignKey(Personnel_EEADCI, on_delete=models.SET_NULL, null=True, blank=True)
    dateemboche = models.DateField(null=True)
    declare = models.BooleanField(default=False,verbose_name="est déclaré à la CNPS")
    n_cnps = models.CharField(max_length=255,null=True,blank=True)

    def __str__(self):
        return f"{self.agent.membre.nom} ({self.Lieudetravail.nom})"

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'DetailLieuDeTravail'
        verbose_name_plural = 'DetailLieuDeTravail'


class Document(TimeStampedModel):
    nom = models.CharField(max_length=255, unique=True)
    template = models.FileField(upload_to="templates_docs/")
    ampliation = models.TextField(
        null=True, blank=True,
        help_text="Liste des services destinataires, un par ligne"
    )

    def get_ampliation_list(self):
        """Retourne la liste des destinataires"""
        if self.ampliation:
            return [line.strip() for line in self.ampliation.splitlines() if line.strip()]
        return []

    def __str__(self):
        return self.nom



class DocumentDemande(TimeStampedModel):
    pasteur = models.ForeignKey(IdentificationPasteur, on_delete=models.CASCADE, related_name='demandes_documents')
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    date_demande = models.DateTimeField(default=timezone.now)
    statut_choices = [
        ('en_attente', 'En attente'),
        ('pret', 'Prêt'),
        ('refuse', 'Refusé'),
    ]
    statut = models.CharField(max_length=20, choices=statut_choices, default='en_attente')

    # Champs génériques pour tous types de documents
    champ_date1 = models.DateField(null=True, blank=True)
    champ_date2 = models.DateField(null=True, blank=True)
    champ_texte1 = models.CharField(max_length=255, null=True, blank=True)
    champ_texte2 = models.CharField(max_length=255, null=True, blank=True)
    champ_fichier = models.FileField(upload_to='documents/', null=True, blank=True)

    commentaire_admin = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"{self.pasteur.membre.nom} - {self.document.nom} ({self.get_statut_display()})"


    class Meta:
        verbose_name = "Demande de document"
        verbose_name_plural = "Demandes de documents"


class TypeBien(TimeStampedModel):
    CATEGORIES = [
        ('TERRAIN', 'Terrain'),
        ('LIEU_CULTE', 'Lieu de culte'),
        ('ETABLISSEMENT_SANITAIRE', 'Etablissement sanitaire'),
        ('INSTRUMENT', 'Instrument de musique'),
        ('ECOLE', 'École'),
        ('MAGASIN', 'Magasin'),
        ('ENERGIE', 'Énergie'),
        ('AUTRE', 'Autre'),
    ]

    nom = models.CharField(max_length=150)
    categorie = models.CharField(max_length=50, choices=CATEGORIES)
    est_immobilier = models.BooleanField(default=False, verbose_name='Bien immobilier')

    def __str__(self):
        return f"{self.nom} ({self.get_categorie_display()})"

    class Meta:
        verbose_name = 'Type de bien'
        verbose_name_plural = 'Types de biens'


class Patrimoine(TimeStampedModel):
    STATUS = [
        ('IMMOBILIER', 'Immobilier'),
        ('MOBILIER', 'Mobilier'),
    ]

    ETAT_BIEN = [
        ('BON', 'Bon'),
        ('MOINS_BON', 'Moins bon'),
        ('MAUVAIS', 'Mauvais'),
    ]
    ETAT_BATIMENT = [
        ('ACHEVE', 'Bâti et achevé'),
        ('CONSTRUCTION', 'En construction'),
        ('NON_BATI', 'Non encore bâti'),
        ('LOCATION', 'En location'),
    ]
    TYPE_PROPRIETE = [
        ('AUCUN', 'Aucun'),
        ('ATTESTATION', 'Attestation villageoise'),
        ('ATTRIBUTION', 'Lettre d’attribution'),
        ('CERTIFICAT_FONCIER', 'Certificat foncier'),
        ('TITRE_FONCIER', 'Titre foncier'),
        ('ACD', 'ACD'),
        ('AUTRE', 'Autres'),
    ]
    TYPES = [
        ('MAISON_BASSE', 'Maison basse'),
        ('IMMEUBLE', 'Immeuble'),
        ('AUTRE', 'Autre'),
    ]
    
    
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE, related_name="patrimoines")
    type_bien = models.ForeignKey(TypeBien, on_delete=models.CASCADE, related_name="patrimoines",verbose_name='Le bien')
    status = models.CharField(max_length=20, choices=STATUS,verbose_name='Statut')
    # Spécificités
    nombre = models.PositiveIntegerField(default=1)
    position = models.BooleanField(default=True, verbose_name='Sur place')
    localite = models.ForeignKey(Localite, on_delete=models.SET_NULL, null=True, blank=True, related_name="patrimoines",verbose_name='Localisation du bien')
    latitude = models.CharField(max_length=100, null=True, blank=True)
    longitude = models.CharField(max_length=100, null=True, blank=True)
    superficie_m2 = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Superficie en m² si terrain")
    type_batiment = models.CharField(max_length=50, choices=TYPES, null=True, blank=True)
    niveau = models.PositiveIntegerField(default=0, help_text="Nombre d’étages si immeuble (R+X). 0 = rez-de-chaussée",null=True, blank=True)

    etat_bien = models.CharField(max_length=20, choices=ETAT_BIEN, blank=True, null=True)
    etat_batiment = models.CharField(max_length=20, choices=ETAT_BATIMENT, blank=True, null=True)
    titre_propriete = models.CharField(max_length=20, choices=TYPE_PROPRIETE, blank=True, null=True)
    autre_titre = models.CharField(max_length=150, blank=True, null=True)

    commentaire = models.TextField(blank=True, null=True)

    def valeur_estimee(self):
        """Calcule automatiquement la valeur estimée si terrain avec superficie et localité définie"""
        if self.superficie_m2 and self.localite:
            return self.superficie_m2 * self.localite.cout_m2
        return None
    
    

    def __str__(self):
        base = f"{self.type_bien.nom} ({self.nombre})"
        if self.superficie_m2:
            return f"{base} - {self.superficie_m2} m² à {self.localite}"
        return base
    

class LogementPasteur(TimeStampedModel):
    ETAT_LOGEMENT = [
        ('ACHEVE', 'Bâti et achevé'),
        ('CONSTRUCTION', 'En construction'),
        ('LOCATION', 'En location'),
    ]

    pasteur = models.ForeignKey(IdentificationPasteur, on_delete=models.CASCADE, related_name="logements")
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE, related_name="logements")
    est_propriete_eglise = models.BooleanField(default=False,verbose_name="Propriété de l'église")
    etat = models.CharField(max_length=20, choices=ETAT_LOGEMENT, blank=True, null=True)
    titre_propriete = models.CharField(max_length=20, choices=Patrimoine.TYPE_PROPRIETE, blank=True, null=True,verbose_name="Titre de propriété")
    autre_titre = models.CharField(max_length=150, blank=True, null=True)

    def __str__(self):
        return f"Logement du pasteur {self.pasteur.membre.nom} ({self.eglise.nom})"




from django.http import JsonResponse, Http404
from .models import IdentificationPasteur

def pasteur_grade_montant(request, pk):
    try:
        p = IdentificationPasteur.objects.select_related('grade').get(pk=pk)
    except IdentificationPasteur.DoesNotExist:
        raise Http404("Pasteur introuvable")
    montant = None
    if p.grade and p.grade.montant is not None:
        montant = str(p.grade.montant)
    else:
        montant = "0.00"
    return JsonResponse({'montant': montant})


class Quote_part(TimeStampedModel):

    
    DESTINATION = [
        ('NATIONALE', 'Quote-part nationale (3%)'),
        ('REGIONALE', 'Quote-part régionale'),
        ('VEUVE_ORPHELIN_EGLISE', "Veuves et Orphelins (part de l'église : 1%)"),
        ('VEUVE_ORPHELIN_pasteur', 'Veuves et Orphelins (part du pasteur)'),
        ('OFFRANDE_BEN', 'Offrande de la journée du BEN'),
        ('OFFRANDE_1Dimanche', 'Offrande du 1er dimanche du mois'),
    ]
    destination = models.CharField(max_length=100, choices=DESTINATION,null=True)  # <-- champ manquant
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.CASCADE)
    pasteur = models.ForeignKey(IdentificationPasteur, on_delete=models.CASCADE, null=True, blank=True)
    montant = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    date_paiement = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"Quote-part {self.get_destination_display()} ({self.eglise.nom})"

    class Meta:
        db_table = 'quote_part'   # mets un vrai nom de table si besoin
        managed = True
        verbose_name = 'Quote-part'
        verbose_name_plural = 'Quote-parts'



class Ecole(TimeStampedModel):
    nom = models.CharField(max_length=255, unique=True)
    localite = models.CharField(max_length=255, blank=True, null=True)
    type_ecole = models.CharField(
        max_length=50,
        choices=[
        ("MATERNELLE", "Maternelle"),
        ("PRIMAIRE", "Primaire"),
        ("SECONDAIRE", "Secondaire"),
        ("SUPERIEUR", "Enseignement supérieur"),
        ("AUTRE", "Autre"),
        ],
        default="AUTRE"
    )

    def __str__(self):
        return self.nom




def get_annee_choices():
    """Retourne la liste [(valeur, affichage)] pour l'année scolaire en cours + suivante."""
    now = datetime.date.today()
    annee = now.year
    mois = now.month

    # si on est entre janvier et août → année scolaire précédente commence à annee-1
    if mois < 9:  # avant septembre
        debut = annee - 1
    else:
        debut = annee

    # année en cours + suivante
    choices = [
        (f"{debut}-{debut+1}", f"{debut}-{debut+1}"),
        (f"{debut+1}-{debut+2}", f"{debut+1}-{debut+2}"),
    ]
    return choices


class NiveauEtude(TimeStampedModel):
    """
    Référentiel des niveaux d’étude (géré par données).
    Exemple: CP1, CM2, 3e, Terminale, BTS, Licence 1, Master 2, Doctorat…
    """
    CYCLE_CHOICES = [
        ("MATERNELLE", "Maternelle"),
        ("PRIMAIRE", "Primaire"),
        ("SECONDAIRE", "Secondaire"),
        ("SUPERIEUR", "Enseignement supérieur"),
        ("AUTRE", "Autre"),
    ]

    code = models.CharField(max_length=50, unique=True)         # ex: "Licence2"
    libelle = models.CharField(max_length=100)                   # ex: "Licence 2"
    cycle = models.CharField(max_length=20, choices=CYCLE_CHOICES, default="AUTRE")
    ordre = models.PositiveIntegerField(default=0, help_text="Ordre d’affichage (croissant)")
    actif = models.BooleanField(default=True)

    class Meta:
        ordering = ["cycle", "ordre", "libelle"]
        constraints = [
            models.UniqueConstraint(fields=["libelle", "cycle"], name="uniq_libelle_cycle"),
        ]

    def __str__(self):
        return f"{self.libelle} ({self.cycle})"

    # NIVEAU_CHOICES = [
    #     ("CP1", "CP1"),
    #     ("CP2", "CP2"),
    #     ("CE1", "CE1"),
    #     ("CE2", "CE2"),
    #     ("CM1", "CM1"),
    #     ("CM2", "CM2"),
    #     ("6e", "6e"),
    #     ("5e", "5e"),
    #     ("4e", "4e"),
    #     ("3e", "3e"),
    #     ("2nde", "2nde"),
    #     ("1ère", "1ère"),
    #     ("Terminale", "Terminale"),
    #     ("BTS1", "1ère année BTS"),
    #     ("BTS2", "2ème année BTS"),
    #     ("Licence1", "Licence 1"),
    #     ("Licence2", "Licence 2"),
    #     ("Licence3", "Licence 3"),
    #     ("Master1", "Master 1"),
    #     ("Master2", "Master 2"),
    #     ("Doctorat", "Doctorat"),
    # ]

class Scolarite(TimeStampedModel):

    membre = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="scolarites")
    ecole = models.ForeignKey(Ecole, on_delete=models.CASCADE, related_name="inscriptions")
    niveau = models.ForeignKey(NiveauEtude, on_delete=models.PROTECT, related_name="scolarites")
    annee_scolaire = models.CharField(max_length=20, choices=get_annee_choices(), blank=True, null=True)
    date_debut = models.DateField(blank=True, null=True)
    date_fin = models.DateField(blank=True, null=True)

    class Meta:
        unique_together = ("membre", "ecole", "niveau", "annee_scolaire")

    def __str__(self):
        return f"{self.membre} - {self.ecole} - {self.niveau} [{self.annee_scolaire}]"


class Ecodim(TimeStampedModel):
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="child",verbose_name="Nom et prénom de l'enfant")
    date_naissance = models.DateField()
    lieu_naissance = models.CharField(max_length=255, null=True, blank=True)
    classe_ecodim = models.CharField(
        max_length=50,
        choices=[
        ("TOUT_PETIT", "Tout petits"),
        ("PETIT", "petits"),
        ("MOYEN", "Moyens"),
        ("JUNIOR", "Juniors"),
        ("ADO", "Adolescents"),
        ],
        default="ADO"
    )
    groupe_ecodim = models.CharField(max_length=255, null=True, blank=True)
    bapteme_se = models.BooleanField(default=True,verbose_name="Baptême du Saint-Esprit")
    est_a_ecole = models.BooleanField(default=True,verbose_name="A l'école")
    ecole = models.ForeignKey(Ecole, on_delete=models.CASCADE)
    niveau = models.ForeignKey(NiveauEtude, on_delete=models.PROTECT)
    annee_scolaire = models.CharField(max_length=20, choices=get_annee_choices(), blank=True, null=True)
    autre_occupation = models.CharField(max_length=255, null=True, blank=True)
    pere_eeadci = models.BooleanField(default=True,verbose_name="Père chretien eeadci")
    mere_eeadci = models.BooleanField(default=True,verbose_name="Mère chretienne eeadci")
    pere = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="pere",verbose_name="Père de l'enfant")
    mere = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="mere",verbose_name="mère de l'enfant")
    nom_pere = models.CharField(max_length=255, null=True, blank=True,verbose_name="Père de l'enfant")
    religion_pere = models.CharField(max_length=255, null=True, blank=True,verbose_name="Réligion du père")
    nom_mere = models.CharField(max_length=255, null=True, blank=True,verbose_name="mère de l'enfant")
    religion_mere = models.CharField(max_length=255, null=True, blank=True,verbose_name="Réligion de la mère")
    vient_a_eglise_avec = models.BooleanField(default=True,verbose_name="L'enfant fréquente la même assemblée locale que ses parents")
    tuteur = models.CharField(max_length=255, null=True, blank=True,verbose_name="Précisez le nom de la personne")
    domicile = models.CharField(max_length=255, null=True, blank=True)
    contacts = models.TextField(help_text="Saisir tous vos contacts", null=True, blank=True)
    def __str__(self):
        return self.membre.nom
    
from django.db import models, transaction
from django.contrib.auth import get_user_model
from django.utils import timezone
import uuid
from django.db.models import Q, F
from gestion.utils.managers import MouvementManager
# ... tes imports existants

class MotifMouvement(TimeStampedModel):
    libelle = models.CharField(max_length=250)
    def __str__(self):
        return self.libelle

    class Meta:
        db_table = ''
        managed = True
        verbose_name = 'MotifMouvement'
        verbose_name_plural = 'MotifMouvements'

User = get_user_model()

class MouvementMembre(TimeStampedModel):
    class TypeMouvement(models.TextChoices):
        DEFINITIF = "DEFINITIF", "Définitif"
        TEMPORAIRE = "TEMPORAIRE", "Temporaire"

    class Status(models.TextChoices):
        BROUILLON = "BROUILLON", "Brouillon"
        RECOMMANDATION_EMISE = "RECOMMANDATION_EMISE", "Recommandation émise"
        EN_ATTENTE_ACCUSE = "EN_ATTENTE_ACCUSE", "En attente d’accusé"
        # — nouveaux états pour la “vraie” église différente —
        DEMANDE_TRANSFERT = "DEMANDE_TRANSFERT", "Demande de transfert en attente (nouvelle église)"
        DEMANDE_VALIDEE = "DEMANDE_VALIDEE", "Demande de transfert validée (par source)"
        # — existants —
        ACCUSE_RECEPTION = "ACCUSE_RECEPTION", "Accusé de réception"
        VALIDE = "VALIDE", "Mouvement validé (effectué)"
        ANNULE = "ANNULE", "Annulé"
        REJETE = "REJETE", "Rejeté"

    membre = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="mouvements")
    eglise_source = models.ForeignKey(EgliseLocale, on_delete=models.PROTECT, related_name="mouvements_sortants")
    eglise_destination = models.ForeignKey(EgliseLocale, on_delete=models.PROTECT, related_name="mouvements_entrants")

    # si la “vraie” église est autre que la recommandation initiale
    eglise_destination_souhaitee = models.ForeignKey(
        EgliseLocale, on_delete=models.PROTECT, null=True, blank=True,
        related_name="demandes_transfert_souhaitees"
    )

    type_mouvement = models.CharField(max_length=12, choices=TypeMouvement.choices, default=TypeMouvement.DEFINITIF)
    statut = models.CharField(max_length=24, choices=Status.choices, default=Status.BROUILLON)

    # Lettre de recommandation
    numero_lettre = models.CharField(max_length=50, blank=True, null=True, db_index=True)
    date_recommandation = models.DateField(blank=True, null=True)
    fichier_lettre = models.FileField(upload_to="recommandations/", blank=True, null=True)

    # Accusé de réception (par l’église destinataire effective)
    accuse_reception_at = models.DateTimeField(blank=True, null=True)
    accuse_reception_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="accuses_mouvement")

    # Traçabilité application effective
    effectue = models.BooleanField(default=False)
    effectue_at = models.DateTimeField(blank=True, null=True)
    effectue_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="validations_mouvement")

    # Demande de transfert (nouvelle église)
    demande_transfert_at = models.DateTimeField(blank=True, null=True)
    demande_transfert_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="demandes_transfert_mouvement")
    demande_validation_at = models.DateTimeField(blank=True, null=True)
    demande_validation_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="validations_demande_transfert")
    motif_mouvement = models.ForeignKey(MotifMouvement, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Motif")
    motif = models.TextField(blank=True, null=True,verbose_name="Autre motif")

    class Meta:
        indexes = [
            models.Index(fields=["eglise_source", "statut"]),
            models.Index(fields=["eglise_destination", "statut"]),
            models.Index(fields=["statut"]),
        ]
        constraints = [
            # Un seul mouvement "ouvert" par membre
            models.UniqueConstraint(
                fields=["membre"],
                condition=~Q(statut__in=["VALIDE", "ANNULE", "REJETE"]),
                name="uniq_mouvement_ouvert_par_membre",
            ),
            models.CheckConstraint(
                check=~Q(eglise_source=F("eglise_destination")),
                name="check_source_diff_destination",
            ),
        ]
        ordering = ["-id"]


    objects = MouvementManager()  # <— Le manager personnalisé

    def __str__(self):
        return f"{self.membre} : {self.eglise_source} → {self.eglise_destination} ({self.type_mouvement}, {self.statut})"





from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError


class Cellule(TimeStampedModel):
    nom = models.CharField(max_length=50)
    eglise = models.ForeignKey(EgliseLocale, on_delete=models.PROTECT, related_name="cellules")
    localite = models.CharField(max_length=255, blank=True, default="")
    nombre_membre = models.PositiveIntegerField(default=0, editable=False, validators=[MinValueValidator(0)])
    active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.nom} – {self.eglise}"

    class Meta:
        db_table = "eeadci_cellule"
        verbose_name = "Cellule"
        verbose_name_plural = "Cellules"
        constraints = [
            models.UniqueConstraint(fields=["eglise", "nom"], name="uniq_cellule_nom_par_eglise"),
        ]

    @classmethod
    def recompute_count(cls, cellule_id: int):
        """Recalcule le nombre de membres ACTIFS pour une cellule donnée."""
        from .models import MembreCellule  # import local pour éviter les cycles
        actif_count = MembreCellule.objects.filter(cellule_id=cellule_id, actif=True).count()
        cls.objects.filter(id=cellule_id).update(nombre_membre=actif_count)


class MembreCellule(TimeStampedModel):
    cellule = models.ForeignKey(Cellule, on_delete=models.CASCADE, related_name="rattachements")
    membre = models.ForeignKey(Membre, on_delete=models.CASCADE, related_name="cellules")
    actif = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.membre} → {self.cellule} ({'actif' if self.actif else 'inactif'})"

    class Meta:
        db_table = "eeadci_membre_cellule"
        verbose_name = "Membre de cellule"
        verbose_name_plural = "Membres de cellule"
        constraints = [
            models.UniqueConstraint(fields=["cellule", "membre"], name="uniq_membre_par_cellule"),
        ]
        indexes = [
            models.Index(fields=["cellule", "actif"], name="idx_cellule_actif"),
        ]

# ---------- Mises à jour sans signaux ----------

    def _get_db_state(self):
        """
        Récupère l'état existant en base (cellule_id, actif) si l'objet existe.
        Retourne (None, None) si nouvel objet.
        """
        if not self.pk:
            return (None, None)
        try:
            old = MembreCellule.objects.only("cellule_id", "actif").get(pk=self.pk)
            return (old.cellule_id, old.actif)
        except MembreCellule.DoesNotExist:
            return (None, None)

    def save(self, *args, **kwargs):
        # État avant sauvegarde
        old_cellule_id, old_actif = self._get_db_state()

        # Sauvegarde normale
        super().save(*args, **kwargs)

        # Cellules à recalculer
        to_recompute = set()

        if old_cellule_id is None:
            # Création
            to_recompute.add(self.cellule_id)
        else:
            # Mise à jour
            if old_cellule_id != self.cellule_id:
                # Le rattachement a changé de cellule
                to_recompute.add(old_cellule_id)
                to_recompute.add(self.cellule_id)
            elif old_actif != self.actif:
                # Le statut actif a changé
                to_recompute.add(self.cellule_id)

        for cid in to_recompute:
            Cellule.recompute_count(cid)

    def delete(self, *args, **kwargs):
        cid = self.cellule_id
        super().delete(*args, **kwargs)
        if cid:
            Cellule.recompute_count(cid)