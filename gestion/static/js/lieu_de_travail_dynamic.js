// static/js/lieu_de_travail_dynamic.js
(function () {
  "use strict";
  console.log("[LD] lieu_de_travail_dynamic.js chargé");

  // --- helpers DOM
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function byAnyStatusSelector(root = document) {
    return (
      root.querySelector('[data-role="status-control"]') ||
      root.querySelector('#id_status') ||
      root.querySelector('select[name="status"], [name="status"]')
    );
  }
  function byAnyEgliseSelector(root = document) {
    return (
      root.querySelector('[data-role="eglise-field"]') ||
      root.querySelector('#id_eglise') ||
      root.querySelector('[name="eglise"]')
    );
  }
  function byAnyRegionSelector(root = document) {
    return (
      root.querySelector('[data-role="region-field"]') ||
      root.querySelector('#id_region') ||
      root.querySelector('[name="region"]')
    );
  }

  // Trouver un conteneur "form-group" / "mb-3"
  function findContainer(el) {
    if (!el) return null;
    let cur = el;
    while (cur && cur !== document.body) {
      if (
        cur.classList?.contains("mb-3") ||
        cur.classList?.contains("form-group") ||
        cur.matches?.(".form-row, .field-wrapper, .form-item")
      ) {
        return cur;
      }
      cur = cur.parentElement;
    }
    return el.parentElement || el;
  }

  function showBox(node) {
    if (!node) return;
    node.style.removeProperty("display");
    node.classList.remove("d-none");
    node.removeAttribute("aria-hidden");
  }

  function hideBox(node) {
    if (!node) return;
    node.style.display = "none";
    node.classList.add("d-none");
    node.setAttribute("aria-hidden", "true");
  }

  function clearAndDisable(input, shouldDisable) {
    if (!input) return;
    if (shouldDisable) {
      if (input.tagName === "SELECT") {
        input.selectedIndex = 0;
      } else {
        input.value = "";
      }
      input.setAttribute("disabled", "disabled");
    } else {
      input.removeAttribute("disabled");
    }
  }

  // État courant des éléments (références souples)
  let statusInput = byAnyStatusSelector();
  let egliseInput = byAnyEgliseSelector();
  let regionInput = byAnyRegionSelector();

  const egliseBox = findContainer(egliseInput);
  const regionBox = findContainer(regionInput);

  function normalizeStatus(v) {
    const raw = (v || "").toLowerCase();
    // enlève d’éventuels accents (sécurité)
    return raw.normalize("NFD").replace(/\p{Diacritic}/gu, "");
  }

  function applyVisibilityFrom(value) {
    const status = normalizeStatus(value);
    if (status === "regional") {
      showBox(regionBox);
      hideBox(egliseBox);
      clearAndDisable(regionInput, false);
      clearAndDisable(egliseInput, true);
    } else if (status === "local") {
      showBox(egliseBox);
      hideBox(regionBox);
      clearAndDisable(egliseInput, false);
      clearAndDisable(regionInput, true);
    } else {
      hideBox(egliseBox);
      hideBox(regionBox);
      clearAndDisable(egliseInput, true);
      clearAndDisable(regionInput, true);
    }
    console.log("[LD] STATUS:", status || "aucun");
  }

  function applyVisibility() {
    // rafraîchit les refs au cas où le DOM a été remplacé
    statusInput = byAnyStatusSelector() || statusInput;
    egliseInput = byAnyEgliseSelector() || egliseInput;
    regionInput = byAnyRegionSelector() || regionInput;
    applyVisibilityFrom(statusInput?.value);
  }

  // 1) Initialisation
  if (!statusInput) {
    console.warn("[LD] Champ status introuvable au chargement.");
    console.log(
      "Dump selects:",
      $$(".card-body select").map((s) => s.outerHTML.slice(0, 120) + "…")
    );
  }
  applyVisibility();

  // 2) Délégation d’événements : capte tout 'change' qui vient d’un select status (même s’il est recréé)
  document.addEventListener(
    "change",
    (e) => {
      const t =
        e.target.closest('[data-role="status-control"]') ||
        e.target.closest("#id_status") ||
        e.target.closest('select[name="status"], [name="status"]');
      if (t) {
        applyVisibilityFrom(t.value);
      }
    },
    true // capture pour passer avant certains widgets
  );

  // Certaines UI custom émettent 'input' plutôt que 'change'
  document.addEventListener(
    "input",
    (e) => {
      const t =
        e.target.closest('[data-role="status-control"]') ||
        e.target.closest("#id_status") ||
        e.target.closest('select[name="status"], [name="status"]');
      if (t) {
        applyVisibilityFrom(t.value);
      }
    },
    true
  );

  // 3) Observer : si le champ est remplacé par un plugin / rendu AJAX, on ré-applique
  const rootToObserve = document.querySelector(".card-body") || document.body;
  const mo = new MutationObserver((mutations) => {
    let shouldReapply = false;
    for (const m of mutations) {
      if (m.type === "childList" || m.type === "attributes") {
        if (
          (m.target && (m.target.id === "id_status" || m.target.getAttribute?.("name") === "status")) ||
          (m.addedNodes && m.addedNodes.length) ||
          (m.removedNodes && m.removedNodes.length)
        ) {
          shouldReapply = true;
        }
      }
    }
    if (shouldReapply) {
      // re-capture des refs + MAJ de l’affichage
      applyVisibility();
    }
  });
  mo.observe(rootToObserve, { subtree: true, childList: true, attributes: true });

  // 4) Filet de sécurité : petit polling si un widget ne propage pas 'change'/'input'
  let lastVal = statusInput?.value;
  setInterval(() => {
    const cur = byAnyStatusSelector();
    if (cur && cur.value !== lastVal) {
      lastVal = cur.value;
      applyVisibilityFrom(cur.value);
    }
  }, 400);
})();
