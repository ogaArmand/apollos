document.addEventListener("DOMContentLoaded", function () {

    // Fonction pour afficher/cacher les champs liés à une checkbox
    function toggleField(idCheckbox, idsFields) {
        let checkbox = document.getElementById(idCheckbox);
        if (!checkbox) return;

        checkbox.addEventListener("change", function () {
            idsFields.forEach(id => {
                let field = document.getElementById(id);
                if (field) field.closest(".form-group").style.display = checkbox.checked ? "" : "none";
            });
            updateMontantTotal();
        });

        // état initial
        idsFields.forEach(id => {
            let field = document.getElementById(id);
            if (field) field.closest(".form-group").style.display = checkbox.checked ? "" : "none";
        });
    }

    // Appliquer le toggle aux checkboxes
    toggleField("id_tournee_cnet", ["id_montant_tourne", "id_institut_tournee"]);
    toggleField("id_don", ["id_montant_don", "id_institut_don"]);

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
        "id_montant_ami_institut",
        "id_montant_eglise",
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

    updateMontantTotal(); // calcul initial
});
