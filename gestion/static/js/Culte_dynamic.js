document.addEventListener("DOMContentLoaded", function() {
    const hommesField = document.getElementById("id_nombre_hommes");
    const femmesField = document.getElementById("id_nombre_femmes");
    const enfantsField = document.getElementById("id_ecodim_enfants");
    const totalField = document.getElementById("id_nombre_participants");

    function updateTotal() {
        const hommes = parseInt(hommesField.value) || 0;
        const femmes = parseInt(femmesField.value) || 0;
        const enfants = parseInt(enfantsField.value) || 0;

        totalField.value = hommes + femmes + enfants;
    }

    hommesField.addEventListener("input", updateTotal);
    femmesField.addEventListener("input", updateTotal);
    enfantsField.addEventListener("input", updateTotal);

    // Initialisation
    updateTotal();
});
