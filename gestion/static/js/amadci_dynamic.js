document.addEventListener("DOMContentLoaded", function () {

    function toggleField(idCheckbox, idsFields) {
        let checkbox = document.getElementById(idCheckbox);
        if (!checkbox) return;
        checkbox.addEventListener("change", function () {
            idsFields.forEach(id => {
                let field = document.getElementById(id);
                if (field) field.closest(".form-group").style.display = checkbox.checked ? "" : "none";
            });
        });
        // état initial
        idsFields.forEach(id => {
            let field = document.getElementById(id);
            if (field) field.closest(".form-group").style.display = checkbox.checked ? "" : "none";
        });
    }

    toggleField("id_tournee_missionnaire", ["id_montant_tourne", "id_missionnaire_destinataire"]);
    toggleField("id_don", ["id_montant_don", "id_don_destinataire"]);

    // Filtrage membres selon église
    let egliseSelect = document.getElementById("id_eglise");
    let responsableSelect = document.getElementById("id_responsable");
    if (egliseSelect && responsableSelect) {
        egliseSelect.addEventListener("change", function () {
            let egliseId = this.value;
            fetch(`/ajax/load-membres/?eglise=${egliseId}`)
                .then(r => r.json())
                .then(data => {
                    responsableSelect.innerHTML = "";
                    data.forEach(membre => {
                        let option = document.createElement("option");
                        option.value = membre.id;
                        option.textContent = membre.nom;
                        responsableSelect.appendChild(option);
                    });
                });
        });
    }

    // Addition des champs montant
    let montantTotalField = document.getElementById("id_montant_total");
    let montantFieldsIds = [
        "id_montant_tourne",
        "id_montant_don",
        "id_montant_odh",
        "id_montant_eglise",
        "id_montant_pain_mission",
        "id_montant_journee"
    ];

    function updateMontantTotal() {
        let total = 0;
        montantFieldsIds.forEach(id => {
            let field = document.getElementById(id);
            if (field && field.value) total += parseFloat(field.value) || 0;
        });
        if (montantTotalField) montantTotalField.value = total;
    }

    montantFieldsIds.forEach(id => {
        let field = document.getElementById(id);
        if (field) field.addEventListener("input", updateMontantTotal);
    });

    updateMontantTotal(); // initial
});
