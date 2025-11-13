// static/js/quote_part.js
(function () {
  document.addEventListener('DOMContentLoaded', function () {
    // Helpers
    function $id(id) { return document.getElementById(id) || null; }
    function show(el) { if (!el) return; const w = findWrapper(el); if (w) w.style.display = ''; else el.style.display = ''; }
    function hide(el) { if (!el) return; const w = findWrapper(el); if (w) w.style.display = 'none'; else el.style.display = 'none'; }
    function findWrapper(el) {
      if (!el) return null;
      let node = el;
      for (let i=0; i<6 && node; i++) {
        if (node.classList && (node.classList.contains('mb-2') || node.classList.contains('form-group') || node.classList.contains('field'))) return node;
        node = node.parentElement;
      }
      return el.parentElement;
    }
    function formatDecimal(v) {
      if (v === null || v === undefined || v === '') return '';
      // Ensure numeric string with 2 decimals
      const n = Number(v);
      if (Number.isNaN(n)) return v;
      return n.toFixed(2);
    }

    // Champs attendus (IDs Django standards)
    const selDestination = $id('id_destination');
    const fieldEglise = $id('id_eglise');
    const fieldPasteur = $id('id_pasteur');
    const inputMontant = $id('id_montant');

    // sécurité
    if (!selDestination) {
      console.warn('quote_part.js: id_destination introuvable');
      return;
    }
    if (!inputMontant) {
      console.warn('quote_part.js: id_montant introuvable');
      // on continue mais le comportement sera limité
    }

    // constante valeur choisie pour déclencher pasteur
    const DEST_PASTEUR = 'VEUVE_ORPHELIN_pasteur';

    // toggler visibilité selon destination
    function handleDestinationChange() {
      const val = (selDestination.value || '').trim();
      if (val === DEST_PASTEUR) {
        // cacher eglise, afficher pasteur
        if (fieldEglise) hide(fieldEglise);
        if (fieldPasteur) show(fieldPasteur);
        // si un pasteur déjà sélectionné, forcer la récupération du montant
        if (fieldPasteur && getSelectedOptionValue(fieldPasteur)) {
          handlePasteurChange();
        } else {
          // si aucun pasteur sélectionné, on vide le montant et laisse modifiable
          setMontantEditable('');
        }
      } else {
        // afficher eglise, cacher pasteur et rendre montant modifiable
        if (fieldEglise) show(fieldEglise);
        if (fieldPasteur) hide(fieldPasteur);
        setMontantEditable('', true);
      }
    }

    // récupère la valeur de l'option sélectionnée (id) d'un select
    function getSelectedOptionValue(selectEl) {
      if (!selectEl) return null;
      return selectEl.options[selectEl.selectedIndex] ? selectEl.options[selectEl.selectedIndex].value : null;
    }

    // retourne l'option sélectionnée DOM element
    function getSelectedOption(selectEl) {
      if (!selectEl) return null;
      return selectEl.options[selectEl.selectedIndex] || null;
    }

    // Définit le montant dans le champ et verrouille/déverrouille
    // locked = true => champ readonly & disabled
    function setMontantEditable(value, unlocked) {
      if (!inputMontant) return;
      inputMontant.value = formatDecimal(value);
      if (unlocked === undefined) unlocked = false; // default lock when value given via pasteur
      if (!unlocked) {
        inputMontant.readOnly = true;
        inputMontant.disabled = true;
        inputMontant.classList.add('readonly'); // helper class si besoin
      } else {
        inputMontant.readOnly = false;
        inputMontant.disabled = false;
        inputMontant.classList.remove('readonly');
      }
    }

    // Quand on sélectionne un pasteur -> try get montant from option[data-montant] else fetch API
    function handlePasteurChange() {
      if (!fieldPasteur) return;
      const opt = getSelectedOption(fieldPasteur);
      if (!opt) {
        // pas de pasteur choisi => rendre montant éditable vide
        setMontantEditable('', true);
        return;
      }

      // 1) essayer dataset.montant (si tu remplis les <option data-montant="..."> côté template)
      const dataMont = opt.dataset && opt.dataset.montant ? opt.dataset.montant : null;
      if (dataMont !== null) {
        setMontantEditable(dataMont, false);
        return;
      }

      // 2) fallback: fetch une route JSON côté serveur
      const pasteurId = opt.value;
      if (!pasteurId) {
        setMontantEditable('', true);
        return;
      }

      // URL attendue côté serveur : /identificationpasteur/<id>/grade-montant/ (voir snippet Django plus bas)
      const url = `/identificationpasteur/${encodeURIComponent(pasteurId)}/grade-montant/`;
      // show loading UX (optionnel)
      if (inputMontant) inputMontant.value = '...';

      fetch(url, {
        method: 'GET',
        headers: { 'Accept': 'application/json' },
        credentials: 'same-origin' // si tu utilises CSRF cookies ou auth
      })
      .then(function (resp) {
        if (!resp.ok) throw new Error('Erreur HTTP ' + resp.status);
        return resp.json();
      })
      .then(function (json) {
        // json doit contenir { montant: "123.45" } ou { montant: 0 }
        const m = (json && (json.montant !== undefined)) ? json.montant : '';
        setMontantEditable(m, false);
      })
      .catch(function (err) {
        console.warn('quote_part.js: impossible de récupérer montant pasteur:', err);
        // en cas d'erreur, laisser le champ modifiable et vider
        setMontantEditable('', true);
      });
    }

    // Écouteurs : destination change & pasteur change
    selDestination.addEventListener('change', handleDestinationChange);
    if (fieldPasteur) {
      fieldPasteur.addEventListener('change', handlePasteurChange);
      // select2 fallback : observe rendu select2 container s'il existe
      const s2container = document.getElementById('select2-' + fieldPasteur.id + '-container');
      if (s2container) {
        const mo = new MutationObserver(handlePasteurChange);
        mo.observe(s2container, { childList: true, characterData: true, subtree: true });
      }
    }

    // initial state (delay petit pour laisser select2 s'initialiser si présent)
    setTimeout(handleDestinationChange, 80);

  });
})();
