// static/js/ecodim.js
(function () {
  document.addEventListener('DOMContentLoaded', function () {
    // Helper pour récupérer un élément par id en tolérant l'absence
    function $id(name) { return document.getElementById(name) || null; }

    // IDs attendus (convention Django: id_<fieldname>)
    const id_obseques = $id('id_obseques');
    const id_paiement_eglise = $id('id_paiement_eglise');
    const id_fonds_caisse = $id('id_fonds_caisse');
    const id_eglise = $id('id_eglise');
    const id_pasteur = $id('id_pasteur');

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
    function handlefondscaisseToggle() {
      // est_a_ecole est un checkbox
      const isAtfonds_caisse = id_fonds_caisse ? id_fonds_caisse.checked : false;
      if (isAtfonds_caisse) {
        // afficher ecole, niveau, annee_scolaire ; masquer autre_occupation
        hideField(id_obseques);
      } else {
        showField(id_obseques);
      }
    }

    function handleegliseToggle() {
      const ispaiement_eglise = id_paiement_eglise ? id_paiement_eglise.checked : false;
      if (ispaiement_eglise) {
        showField(id_eglise);
        hideField(id_pasteur);
      } else {
        hideField(id_eglise);
        showField(id_pasteur);
      }
    }


    // --- Écouteurs ---
    if (id_fonds_caisse) id_fonds_caisse.addEventListener('change', handlefondscaisseToggle);
    if (id_paiement_eglise) id_paiement_eglise.addEventListener('change', handleegliseToggle);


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
    addSelect2Observer(id_paiement_eglise);

    // état initial
    // on laisse un petit délai pour permettre à Select2 d'initialiser si présent
    setTimeout(function () {
      handlefondscaisseToggle();
      handleegliseToggle();
    }, 100);

  });
})();
