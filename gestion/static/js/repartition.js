// static/js/repartition.js
(function () {
  document.addEventListener('DOMContentLoaded', function () {
    const selProjet = document.getElementById('id_projet');
    const selType = document.getElementById('id_type_repartition');
    const selCible = document.getElementById('id_cible'); // on suppose que tu as ajouté ce select manuel
    const URL_CIBLES = '/repartition/cibles/'; // endpoint JSON
    const URL_PROJET_TYPE_PREFIX = '/projet/'; // fallback -> /projet/<id>/type/

    function clearSelect(sel) {
      if (!sel) return;
      while (sel.options.length > 0) sel.remove(0);
    }
    function addOption(sel, value, text, selected) {
      const o = document.createElement('option');
      o.value = value;
      o.text = text;
      if (selected) o.selected = true;
      sel.add(o);
    }

    function populateCible(results) {
      if (!selCible) return;
      const prev = selCible.value;
      clearSelect(selCible);
      addOption(selCible, '', '---------');
      results.forEach(r => addOption(selCible, r.id, r.text, String(r.id) === String(prev)));
      // si Select2 est utilisé, on peut trigger un refresh
      if (window.jQuery && typeof jQuery.fn.select2 === 'function') {
        try { jQuery(selCible).trigger('change.select2'); } catch(e){}
      }
    }

    function fetchCibles(type) {
      if (!type) {
        populateCible([]);
        return;
      }
      fetch(URL_CIBLES + '?type=' + encodeURIComponent(type), { credentials: 'same-origin', headers: {'Accept':'application/json'} })
        .then(r => {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .then(json => populateCible(json.results || []))
        .catch(err => {
          console.error('repartition.js fetchCibles error', err);
          populateCible([]);
        })
    }

    function setTypeAndLoadCibles(typeVal) {
      if (!selType) return;
      selType.value = typeVal;
      // dispatch change in case server-side logic expects it
      selType.dispatchEvent(new Event('change', { bubbles: true }));
      fetchCibles(typeVal);
    }

    // fallback AJAX pour obtenir typerepartition si data-attr absent
    function getProjectTypeByAjax(projId) {
      if (!projId) { setTypeAndLoadCibles(''); return; }
      const url = URL_PROJET_TYPE_PREFIX + encodeURIComponent(projId) + '/type/';
      fetch(url, { credentials: 'same-origin', headers: {'Accept':'application/json'} })
        .then(r => {
          if (!r.ok) throw new Error('HTTP ' + r.status);
          return r.json();
        })
        .then(json => setTypeAndLoadCibles(json.typerepartition || ''))
        .catch(err => {
          console.warn('repartition.js: impossible de récupérer type de projet', err);
          setTypeAndLoadCibles('');
        });
    }

    function onProjetChange() {
      if (!selProjet) return;
      const opt = selProjet.options[selProjet.selectedIndex];
      if (!opt) { setTypeAndLoadCibles(''); return; }
      const dataType = opt.dataset ? opt.dataset.typerepartition : null;
      if (dataType) {
        setTypeAndLoadCibles(dataType);
      } else {
        // fallback AJAX vers /projet/<id>/type/
        const projId = opt.value;
        if (projId) getProjectTypeByAjax(projId);
        else setTypeAndLoadCibles('');
      }
    }

    // si user modifie manuellement type_repartition on recharge aussi les cibles
    function onTypeChange() {
      if (!selType) return;
      fetchCibles(selType.value);
    }

    if (selProjet) selProjet.addEventListener('change', onProjetChange);
    if (selType) selType.addEventListener('change', onTypeChange);

    // initialisation : si projet sélectionné, déclenche la logique
    setTimeout(function () {
      if (selProjet && selProjet.value) onProjetChange();
      else if (selType && selType.value) fetchCibles(selType.value);
    }, 80);

  });
})();
