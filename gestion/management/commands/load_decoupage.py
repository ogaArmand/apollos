import pandas as pd
from django.core.management.base import BaseCommand
from gestion.models import District, RegionCI, DepartementCI, Subdivision, Villages

class Command(BaseCommand):
    help = "Charger le découpage administratif de la Côte d'Ivoire depuis un fichier Excel"

    def add_arguments(self, parser):
        parser.add_argument('fichier_excel', type=str, help="Chemin vers le fichier Excel")

    def handle(self, *args, **kwargs):
        fichier = kwargs['fichier_excel']
        df = pd.read_excel(fichier)

        for _, row in df.iterrows():
            # 1️⃣ District
            district, _ = District.objects.get_or_create(
                code=row['code_districts'],
                defaults={'nom': row['districts']}
            )

            # 2️⃣ Région
            region, _ = RegionCI.objects.get_or_create(
                code=row['code_region'],
                district=district,
                defaults={'nom': row['regions']}
            )

            # 3️⃣ Département
            departement, _ = DepartementCI.objects.get_or_create(
                code=row['code_departement'],
                region=region,
                defaults={'nom': row['departements']}
            )

            # 4️⃣ Sous-préfecture (Subdivision)
            if pd.notna(row['code_sous_prefecture']) and pd.notna(row['sous_prefecture']):
                subdivision, _ = Subdivision.objects.get_or_create(
                    code=row['code_sous_prefecture'],
                    departement=departement,
                    defaults={
                        'nom': row['sous_prefecture'],
                        'type': 'sous_prefecture'
                    }
                )
            else:
                subdivision = None

            # 5️⃣ Village
            if pd.notna(row['code_villages']) and pd.notna(row['Villages']) and subdivision:
                Villages.objects.get_or_create(
                    code=row['code_villages'],
                    Subdivision=subdivision,
                    defaults={'nom': row['Villages']}
                )

        self.stdout.write(self.style.SUCCESS("Découpage chargé avec succès ✅"))
