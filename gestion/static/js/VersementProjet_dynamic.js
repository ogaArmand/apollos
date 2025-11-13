document.addEventListener("DOMContentLoaded", function () {
    const repartitionField = document.getElementById("id_repartition");
    const montantField = document.getElementById("id_montant");

    const dateVersementField = document.getElementById("id_date_versement");
    const moisField = document.getElementById("id_mois");
    const anneeField = document.getElementById("id_annee");

    // 🔹 Mettre à jour le montant selon la répartition
    function updateMontant() {
        const repartitionId = repartitionField.value;
        if (!repartitionId) {
            montantField.value = "";
            return;
        }

        fetch(`/ajax/get_montant_repartition/?repartition_id=${repartitionId}`)
            .then(response => response.json())
            .then(data => {
                montantField.value = data.montant;
            })
            .catch(error => {
                console.error("Erreur fetch montant:", error);
            });
    }

    // 🔹 Extraire mois + année depuis la date de versement
    function updateMoisAnnee() {
        const dateValue = dateVersementField.value; // format YYYY-MM-DD
        if (!dateValue) {
            moisField.value = "";
            anneeField.value = "";
            return;
        }

        const dateObj = new Date(dateValue);
        if (!isNaN(dateObj)) {
            const mois = dateObj.getMonth() + 1; // JS: 0 = Janvier
            const annee = dateObj.getFullYear();

            moisField.value = mois;
            anneeField.value = annee;
        }
    }

    repartitionField.addEventListener("change", updateMontant);
    dateVersementField.addEventListener("change", updateMoisAnnee);

    // Si on édite un enregistrement existant
    if (repartitionField.value) updateMontant();
    if (dateVersementField.value) updateMoisAnnee();
});
