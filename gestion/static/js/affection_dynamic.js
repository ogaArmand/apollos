
document.addEventListener('DOMContentLoaded', function () {
    const regionSelect = document.getElementById('id_region');
    const egliseSelect = document.getElementById('id_eglise');

    // On initialise Select2
    $('#id_region').select2({ width: '100%' });
    $('#id_eglise').select2({ width: '100%' });

    // On écoute le bon événement
    $('#id_region').on('change', function (e) {
        const regionId = this.value;

        // Efface les anciennes options
        egliseSelect.innerHTML = '<option value="">---------</option>';

        if (regionId) {
            fetch(`/get-eglises-by-region/${regionId}/`)
                .then(response => response.json())
                .then(data => {
                    data.forEach(eglise => {
                        
                        const option = new Option(eglise.nom, eglise.id, false, false);
                        $('#id_eglise').append(option);
                    });

                    // Très important : on déclenche un "refresh" de Select2
                    $('#id_eglise').trigger('change');
                });
        } else {
            // Réinitialise si aucune région n'est choisie
            $('#id_eglise').val(null).trigger('change');
        }
    });
});
