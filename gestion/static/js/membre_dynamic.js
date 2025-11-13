document.addEventListener("DOMContentLoaded", function () {
    const statusField = document.getElementById("id_status");
    const cibleField = document.getElementById("id_cible");

    // Initialisation Select2 (si tu veux l’utiliser)
    $('#id_status').select2({ width: '100%' });
    $('#id_cible').select2({ width: '100%' });

    // On écoute uniquement "change"
    $('#id_status').on('change', function () {
        const status = this.value;

        // Efface les anciennes options
        cibleField.innerHTML = "";

        if (status) {
            fetch(`/ajax/structures-membre/?status=${status}`)
                .then(response => response.json())
                .then(data => {
                    data.forEach(item => {
                        // Création d'option compatible Select2
                        const option = new Option(item.nom, item.id, false, false);
                        $('#id_cible').append(option);
                    });

                    // 🔄 Très important : mise à jour de Select2
                    $('#id_cible').trigger('change');
                });
        } else {
            // Si rien n’est sélectionné → on reset
            $('#id_cible').val(null).trigger('change');
        }
    });
});

