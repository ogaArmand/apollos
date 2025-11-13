// Attendre que le DOM soit entièrement chargé
document.addEventListener("DOMContentLoaded", function () {

    // Récupère le champ grade qui utilise Select2
    const gradeSelect = $("#id_grade");  

    // Récupère le conteneur du champ institut (label + input) pour pouvoir le cacher/afficher
    const institutField = $("#id_institut").closest('.form-group');  

    // Récupère l'input réel du champ institut
    const institutInput = $("#id_institut");

    // Fonction qui va vérifier le grade sélectionné et afficher/cacher le champ institut
    function checkGrade() {
        // Récupère la valeur sélectionnée dans Select2
        const gradeId = gradeSelect.val();  
        console.log("gradeId")
        console.log(gradeId)
        // Si aucun grade n'est sélectionné, cacher le champ institut
        if (!gradeId) {
            institutField.hide();           // cacher le champ + label
            institutInput.prop('required', false); // ne pas rendre le champ obligatoire
            institutInput.val('');         // vider la valeur
            return;                        // sortir de la fonction
        }

        // Appel AJAX pour récupérer les informations sur le grade
        fetch(`/grade_info/${gradeId}/`)
            .then(response => response.json())
            .then(data => {
                // Si le grade nécessite un institut (data.ecole = true)
                
                if (data.ecole) {
                    institutField.show();           // afficher le champ
                    institutInput.prop('required', true); // rendre le champ obligatoire
                } else {
                    // Sinon, cacher le champ et vider la valeur
                    institutField.hide();
                    institutInput.prop('required', false);
                    institutInput.val('');
                }
            });
    }

    // Écouter l'événement spécifique à Select2 pour détecter les changements
    gradeSelect.on('change.select2', checkGrade);

    // Appel initial pour vérifier la valeur sélectionnée au chargement du formulaire
    checkGrade();
});
