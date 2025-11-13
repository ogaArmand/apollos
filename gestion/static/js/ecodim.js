// static/js/ecodim.js
(function () {
  document.addEventListener('DOMContentLoaded', function () {
    // Helper pour récupérer un élément par id en tolérant l'absence
    function $id(name) { return document.getElementById(name) || null; }

    // IDs attendus (convention Django: id_<fieldname>)
    const id_est_a_ecole = $id('id_est_a_ecole');
    const id_ecole = $id('id_ecole');
    const id_niveau = $id('id_niveau');
    const id_annee_scolaire = $id('id_annee_scolaire');
    const id_autre_occupation = $id('id_autre_occupation');

    const id_pere_eeadci = $id('id_pere_eeadci');
    const id_pere = $id('id_pere');
    const id_nom_pere = $id('id_nom_pere');
    const id_religion_pere = $id('id_religion_pere');

    const id_mere_eeadci = $id('id_mere_eeadci');
    const id_mere = $id('id_mere');
    const id_nom_mere = $id('id_nom_mere');
    const id_religion_mere = $id('id_religion_mere');

    const id_vient_a_eglise_avec = $id('id_vient_a_eglise_avec');
    const id_tuteur = $id('id_tuteur'); // si tu as ce champ, sinon il sera ignoré
    const id_domicile = $id('id_domicile');
    const id_contacts = $id('id_contacts');

    // util pour show/hide un champ/form-group : on vise le parent le plus proche avec .form-group ou la balise parent
    function showField(elem) {
      if (!elem) return;
      const wrapper = findFieldWrapper(elem);
      if (wrapper) wrapper.style.display = '';
      else elem.style.display = '';
    }
    function hideField(elem) {
      if (!elem) return;
      const wrapper = findFieldWrapper(elem);
      if (wrapper) wrapper.style.display = 'none';
      else elem.style.display = 'none';
    }

    function findFieldWrapper(elem) {
      if (!elem) return null;
      // recherche ascendante d'un conteneur logique (form-group, mb-2, .field, .form-row...)
      let node = elem;
      for (let i = 0; i < 6 && node; i++) {
        if (node.classList && (node.classList.contains('mb-2') || node.classList.contains('form-group') || node.classList.contains('field'))) {
          return node;
        }
        node = node.parentElement;
      }
      // fallback : retourne le parent direct
      return elem.parentElement;
    }

    // --- Logique métier ---
    function handleEcoleToggle() {
      // est_a_ecole est un checkbox
      const isAtSchool = id_est_a_ecole ? id_est_a_ecole.checked : false;
      if (isAtSchool) {
        // afficher ecole, niveau, annee_scolaire ; masquer autre_occupation
        showField(id_ecole);
        showField(id_niveau);
        showField(id_annee_scolaire);
        hideField(id_autre_occupation);
      } else {
        hideField(id_ecole);
        hideField(id_niveau);
        hideField(id_annee_scolaire);
        showField(id_autre_occupation);
      }
    }

    function handlePereToggle() {
      const pereIsMember = id_pere_eeadci ? id_pere_eeadci.checked : false;
      if (pereIsMember) {
        showField(id_pere);
        hideField(id_nom_pere);
        hideField(id_religion_pere);
      } else {
        hideField(id_pere);
        showField(id_nom_pere);
        showField(id_religion_pere);
      }
    }

    function handleMereToggle() {
      const mereIsMember = id_mere_eeadci ? id_mere_eeadci.checked : false;
      if (mereIsMember) {
        showField(id_mere);
        hideField(id_nom_mere);
        hideField(id_religion_mere);
      } else {
        hideField(id_mere);
        showField(id_nom_mere);
        showField(id_religion_mere);
      }
    }

    function handleVientToggle() {
      const vient_a_eglise_avec = id_vient_a_eglise_avec ? id_vient_a_eglise_avec.checked : false;
      if (vient_a_eglise_avec) {
        hideField(id_tuteur);  
        hideField(id_domicile);
        hideField(id_contacts);
      } else {
        showField(id_tuteur);
        showField(id_domicile);
        showField(id_contacts);
      }
    }


    // --- Écouteurs ---
    if (id_est_a_ecole) id_est_a_ecole.addEventListener('change', handleEcoleToggle);
    if (id_pere_eeadci) id_pere_eeadci.addEventListener('change', handlePereToggle);
    if (id_mere_eeadci) id_mere_eeadci.addEventListener('change', handleMereToggle);
    if (id_vient_a_eglise_avec) id_vient_a_eglise_avec.addEventListener('change', handleVientToggle);

    // Select2 -> assure que 'change' natif est bien déclenché; mais on ajoute un observer sur le conteneur rendu en secours
    function addSelect2Observer(selectElem) {
      if (!selectElem) return;
      // container id : select2-<id>-container (ex: select2-id_vient_a_eglise_avec-container)
      const containerId = 'select2-' + selectElem.id + '-container';
      const container = document.getElementById(containerId);
      if (container) {
        const mo = new MutationObserver(function () {
          // appel générique des handlers dépendants
        //   if (selectElem === id_vient_a_eglise_avec) handleVientToggle();
          if (selectElem === id_pere) { /* nothing needed */ }
        });
        mo.observe(container, { childList: true, characterData: true, subtree: true });
      }
    }
    addSelect2Observer(id_vient_a_eglise_avec);

    // état initial
    // on laisse un petit délai pour permettre à Select2 d'initialiser si présent
    setTimeout(function () {
      handleEcoleToggle();
      handlePereToggle();
      handleMereToggle();
      handleVientToggle();
    }, 100);

  });
})();
