document.addEventListener("DOMContentLoaded", function () {
    const documentField = document.getElementById("id_document");

    const fieldDate1 = document.getElementById("id_champ_date1");
    const fieldDate2 = document.getElementById("id_champ_date2");
    const fieldTexte1 = document.getElementById("id_champ_texte1");
    const fieldTexte2 = document.getElementById("id_champ_texte2");

    function wrapField(el) {
        return el ? el.closest(".form-group") : null;
    }

    const fields = [
        wrapField(fieldDate1),
        wrapField(fieldDate2),
        wrapField(fieldTexte1),
        wrapField(fieldTexte2),
    ];

    function hideAll() {
        fields.forEach(el => {
            if (el) el.style.display = "none";
        });
    }

    function updateFields() {
        hideAll();
        if (!documentField) return;

        const selected = documentField.options[documentField.selectedIndex].text.toLowerCase();

        if (selected.includes("congé")) {
            if (fieldDate1) fieldDate1.closest(".form-group").style.display = "block";
            if (fieldDate2) fieldDate2.closest(".form-group").style.display = "block";
        } else if (selected.includes("ordre de mission")) {
            if (fieldDate1) fieldDate1.closest(".form-group").style.display = "block";
            if (fieldDate2) fieldDate2.closest(".form-group").style.display = "block";
            if (fieldTexte1) fieldTexte1.closest(".form-group").style.display = "block";
            if (fieldTexte2) fieldTexte2.closest(".form-group").style.display = "block";
        }
    }

    // Init
    updateFields();

    // Listener sur changement
    if (documentField) {
        documentField.addEventListener("change", updateFields);
    }
});
