document.addEventListener("DOMContentLoaded", function () {

    // Filtrage membres selon église
    let egliseSelect = document.getElementById("id_eglise");
    let responsableSelect = document.getElementById("id_pasteur");
    if (egliseSelect && responsableSelect) {
        egliseSelect.addEventListener("change", function () {
            let egliseId = this.value;
            fetch(`/ajax/load-pasteurs/?eglise=${egliseId}`)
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
});
