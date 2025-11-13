(function () {
  "use strict";

  // --- DOM ready helper ---
  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  ready(function () {
    // --- Elements ---
    var selectEl       = document.getElementById("id_rencontre");        // <select> de la rencontre
    var inputMontant   = document.getElementById("id_montant_paye");     // champ désactivé (lecture seule)
    var cbAPaye        = document.getElementById("id_a_paye");           // checkbox (optionnelle)

    var modePaiement   = document.querySelector('[name="mode_paiement"]');
    var telPaiement    = document.querySelector('[name="telephone_paiement"]');

    var blocMontant    = document.getElementById("montant-du");          // bloc info montant (optionnel)
    var spanMontantVal = document.getElementById("montant-value");       // <strong id="montant-value">

    // jQuery / Select2 (facultatif)
    var $ = (window.jQuery && window.jQuery.fn) ? window.jQuery : null;
    var $selectRencontre = ($ && $.fn && $.fn.select2 && selectEl) ? $(selectEl) : null;
    var $selectMode      = ($ && $.fn && $.fn.select2 && modePaiement) ? $(modePaiement) : null;

    // ---- Helpers d'affichage (prennent en compte Bootstrap .d-none) ----
    function showEl(el) {
      if (!el) return;
      el.classList.remove("d-none");
      el.style.removeProperty("display");
      el.hidden = false;
    }
    function hideEl(el) {
      if (!el) return;
      el.classList.add("d-none");
      el.style.display = "none";
      el.hidden = true;
    }

    // ---- Trouver un wrapper propre pour le champ téléphone ----
    function getFieldWrap(input) {
      if (!input) return null;
      // priorité au wrapper explicite, sinon form-group / mb-3
      var w = input.closest('[data-field-wrap="telephone_paiement"]');
      if (!w) w = input.closest(".form-group, .mb-3");
      if (!w || /^(FORM|BODY|HTML)$/i.test(w.tagName)) w = input.parentElement || input;
      return w;
    }
    var wrapTel = getFieldWrap(telPaiement);

    // ---- Construire la map id -> montant depuis l'attribut data-options du <select> ----
    function buildMontantMapFromDataAttr() {
      if (!selectEl) return {};
      try {
        var raw = selectEl.getAttribute("data-options") || "[]";
        var arr = JSON.parse(raw);
        var map = {};
        for (var i = 0; i < arr.length; i++) {
          var o = arr[i] || {};
          if (o.id != null) map[String(o.id)] = Number(o.montant || 0);
        }
        return map;
      } catch (e) {
        console.warn("inscription.js: parse data-options failed:", e);
        return {};
      }
    }
    var montantMap = buildMontantMapFromDataAttr();

    // ---- Helpers Rencontre ----
    function getSelectedRencontreId() {
      if ($selectRencontre) return String($selectRencontre.val() || "");
      return String((selectEl && selectEl.value) || "");
    }
    function getMontantDu() {
      var id = getSelectedRencontreId();
      return montantMap[id] || 0;
    }

    // ---- UI montant (affichage + copie dans montant_paye si a_paye) ----
    function updateMontantUI() {
      var montant = getMontantDu();
      if (spanMontantVal) spanMontantVal.textContent = (montant || 0).toLocaleString("fr-FR");
      if (blocMontant) blocMontant.hidden = !montant;

      if (inputMontant) {
        if (cbAPaye && !cbAPaye.checked) inputMontant.value = 0;
        else inputMontant.value = montant;
      }
    }

    // ---- Téléphone requis pour modes OM / MoMo / Wave ----
    function toggleTelephone() {
      if (!modePaiement || !telPaiement) return;
      var val = String(modePaiement.value || "").toLowerCase().trim();
      var need = (val === "om" || val === "momo" || val === "wave"); // adapte si d'autres valeurs
      if (need) showEl(wrapTel);
      else {
        hideEl(wrapTel);
        telPaiement.value = "";
      }
      telPaiement.required = need;
    }

    // ---- Wiring des événements ----
    if ($selectRencontre) {
      // Écoute Select2 pour Rencontre
      $selectRencontre.on("change.select2", updateMontantUI);
      $selectRencontre.on("select2:clear", updateMontantUI);
      $selectRencontre.on("select2:select", function (ev) {
        // Si AJAX renvoie {id, text, montant}, on enrichit la map
        var d = ev && ev.params && ev.params.data;
        if (d && d.id != null && d.montant != null) {
          montantMap[String(d.id)] = Number(d.montant || 0);
        }
        updateMontantUI();
      });
    } else if (selectEl) {
      // Fallback natif
      selectEl.addEventListener("change", updateMontantUI);
    }

    if (cbAPaye) cbAPaye.addEventListener("change", updateMontantUI);

    if (modePaiement) {
      // Change natif
      modePaiement.addEventListener("change", toggleTelephone);
      // Select2 éventuel sur mode_paiement
      if ($selectMode) $selectMode.on("change.select2 select2:select", toggleTelephone);
    }

    // ---- Init (après que Select2 ait pu fixer la valeur) ----
    setTimeout(function () {
      updateMontantUI();
      toggleTelephone();
    }, 0);
  });
})();
