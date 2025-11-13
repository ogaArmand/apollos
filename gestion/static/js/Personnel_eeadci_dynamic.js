(function ($) {
  "use strict";

  $(function () {
    // ---------- Helpers ----------
    const pick   = (arr) => { for (const s of arr) { const $e = $(s); if ($e.length) return $e; } return $(); };
    const exists = ($el) => ($el && $el.length > 0);
    const safeVal = ($el) => ($el && $el.length && $el.val() != null ? String($el.val()) : "");
    const debounce = (fn, wait=250) => { let t=null; return function(){ clearTimeout(t); t=setTimeout(()=>fn.apply(this, arguments), wait); }; };

    const getContainer = ($el) => {
      if (!exists($el)) return $();
      let $box = $el.closest(`
        .mb-3, .form-group, .field, .form-row, .row, .form-item, .form-field,
        [class*="col-"], .col
      `.replace(/\s+/g,' '));
      if ($box.length) return $box;
      $box = $el.parent();
      for (let i=0; i<3 && $box.length && !$box.is('form, body'); i++) {
        if ($box.is('div, section, li')) return $box;
        $box = $box.parent();
      }
      return $el.parent();
    };

    const showField = ($el) => {
      if (!exists($el)) return;
      const $c = getContainer($el);
      const $s2 = $el.next();
      [$c, $el, $s2].forEach($n => { if (!$n || !$n.length) return;
        $n.removeClass("d-none hidden visually-hidden").show().css("display", "");
      });
    };
    const hideField = ($el) => {
      if (!exists($el)) return;
      const $c = getContainer($el);
      const $s2 = $el.next();
      [$c, $el, $s2].forEach($n => { if (!$n || !$n.length) return;
        $n.addClass("d-none").hide();
      });
    };

    const ensureSelect2 = ($el) => {
      if (!exists($el)) return;
      if (!$el.hasClass("select2-hidden-accessible") && $el.data("select2") === undefined) {
        try { $el.select2({ width: "100%" }); } catch (e) {}
      }
    };

    function isActuallyVisible($el){
      if (!exists($el)) return false;
      const $container = getContainer($el);
      const $s2 = $el.next();
      if ($s2.length && ($s2.hasClass("select2") || $s2.hasClass("select2-container"))) {
        return $s2.is(":visible");
      }
      if ($container.length) return $container.is(":visible");
      return $el.is(":visible");
    }

    // ---------- Captures ----------
    const $status = pick(["[data-role='status-control']", "#id_status", "[name='status']"]);
    const $cible  = pick(["#id_cible", "[name='cible']"]);

    const $estMembre = pick(["#id_estmembre", "[name='estmembre']"]);
    const $membre    = pick(["#id_membre", "[name='membre']"]);
    const $nom       = pick(["#id_nom", "[name='nom']"]);
    const $contact   = pick(["#id_contact", "[name='contact']"]);
    const $domicile  = pick(["#id_domicile", "[name='domicile']"]);
    const $egliseTxt = pick(["#id_votreeglise", "[name='votreeglise']"]);

    const $service  = pick(["#id_service", "[name='service']"]);
    const $institut = pick(["#id_institut", "[name='institut']"]);
    const $fonction = pick(["#id_fonction", "[name='fonction']"]);

    const $persEglise  = pick(["#id_personneleglise", "[name='personneleglise']"]);
    const $persRegion  = pick(["#id_personnelregion", "[name='personnelregion']"]);
    const $egliseField = pick(["[data-role='eglise-field']", "#id_eglise", "[name='eglise']"]);
    const $regionField = pick(["[data-role='region-field']", "#id_region", "[name='region']"]);

    const $declare = pick(["#id_declare","[name='declare']","input[type='checkbox'][name$='declare']"]);
    const $ncnps   = pick(["#id_n_cnps","[name='n_cnps']","input[name$='n_cnps']"]);

    const $lieuTravail = pick([
      "[data-role='lt-field']",
      "#id_lieu_de_travail","#id_lieu_travail","#id_lieudetravail",
      "[name='lieu_de_travail']","[name='lieu_travail']","[name='lieudetravail']"
    ]);

    // ---------- INIT Select2 ----------
    if (exists($cible)) ensureSelect2($cible);
    if (exists($status)) ensureSelect2($status);
    if (exists($membre)) ensureSelect2($membre);
    if (exists($service)) ensureSelect2($service);
    if (exists($institut)) ensureSelect2($institut);
    if (exists($fonction)) ensureSelect2($fonction);
    if (exists($egliseField)) ensureSelect2($egliseField);
    if (exists($regionField)) ensureSelect2($regionField);
    if (exists($lieuTravail)) ensureSelect2($lieuTravail);

    // ---------- LIEUX DE TRAVAIL (AJAX) ----------
    let LT_LOADING = false;

    function reloadLT(){
      if (!exists($lieuTravail) || LT_LOADING) return;

      const prev        = safeVal($lieuTravail);
      const egliseId    = exists($egliseField) ? safeVal($egliseField) : "";
      const regionId    = exists($regionField) ? safeVal($regionField) : "";
      const serviceId   = exists($service) ? safeVal($service) : ""; // [MAJ] on envoie le service aussi

      const params = {};
      if (serviceId) params.service = serviceId;      // [MAJ]
      if (egliseId)  params.eglise  = egliseId;
      else if (regionId) params.region = regionId;
      // sinon : API retournera les LT "nationaux" par défaut

      LT_LOADING = true;
      $.getJSON("/ajax/lieux-de-travail/", params)
        .done(function (data) {
          const opts = ['<option value=""></option>']
            .concat((data || []).map(it => `<option value="${it.id}">${it.nom}</option>`))
            .join("");
          $lieuTravail.html(opts);

          if (prev && $lieuTravail.find(`option[value="${prev}"]`).length) $lieuTravail.val(prev);

          const now = safeVal($lieuTravail);
          if (now !== prev) {
            if ($lieuTravail.data("select2")) $lieuTravail.trigger("change.select2");
            else $lieuTravail.trigger("change");
          }
        })
        .fail(function () {
          $lieuTravail.html('<option value=""></option>');
        })
        .always(function(){ LT_LOADING = false; });
    }

    if (exists($egliseField)) $egliseField.on("change.lt", reloadLT);
    if (exists($regionField)) $regionField.on("change.lt", reloadLT);

    // ---------- STATUS → CIBLE ----------
    function updateCibleOptions(){
      if (!exists($status) || !exists($cible)) return;
      const current = safeVal($cible);
      $cible.prop("disabled", true);

      $.getJSON("/ajax/structures-membre/", { status: safeVal($status) })
        .done(function (data) {
          $cible.empty().append(new Option("", "", false, false));
          $.each(data || [], function (i, item) {
            $cible.append(new Option(item.nom, item.id, false, false));
          });
          if (current && $cible.find(`option[value="${current}"]`).length) $cible.val(current);
          $cible.trigger("change");
        })
        .fail(function(){
          $cible.empty().append(new Option("", "", false, false));
        })
        .always(function(){ $cible.prop("disabled", false); });
    }
    if (exists($status)) { $status.on("change", updateCibleOptions); updateCibleOptions(); }

    // ---------- EST MEMBRE ----------
    function toggleMembreFields(){
      if (!exists($estMembre)) return;
      const on = $estMembre.prop("checked");
      if (on) {
        showField($membre);
        hideField($nom); hideField($contact); hideField($domicile); hideField($egliseTxt);
      } else {
        hideField($membre);
        showField($nom); showField($contact); showField($domicile); showField($egliseTxt);
      }
    }
    if (exists($estMembre)) { $estMembre.on("change", toggleMembreFields); toggleMembreFields(); }

    // ---------- SERVICE → INSTITUT (existant)
    const $institutContainer = exists($institut) ? getContainer($institut) : $();
    const INSTITUT_SERVICE_TRIGGER_ID = "2"; // adapte si besoin
    function toggleInstitut(){
      if (!exists($service) || !exists($institut)) return;
      const v = safeVal($service);
      if (v === INSTITUT_SERVICE_TRIGGER_ID) {
        if ($institutContainer.length) $institutContainer.show();
        ensureSelect2($institut);
        $institut.trigger("change");
      } else {
        if ($institutContainer.length) $institutContainer.hide();
      }
    }

    // ---------- STOCKAGE des options SERVICE (pour filtrage par niveau) ----------
    let SERVICE_ALL_OPTS = [];
    function snapshotServiceOptions(){
      if (!exists($service)) return;
      SERVICE_ALL_OPTS = [];
      $service.find("option").each(function(){
        const $o = $(this);
        SERVICE_ALL_OPTS.push({
          value: $o.attr("value") || "",
          text:  $o.text(),
          niveau: ($o.data("niveau") || $o.attr("data-niveau") || "").toString().toLowerCase()
        });
      });
    }
    snapshotServiceOptions();

    function rebuildServiceOptions(filterNiveau){
      if (!exists($service)) return;
      const prev = safeVal($service);
      const items = SERVICE_ALL_OPTS.filter(o => !filterNiveau || o.niveau === filterNiveau || o.value === "");
      const html = items.map(o => `<option value="${o.value}" data-niveau="${o.niveau}">${o.text}</option>`).join("");
      $service.html(html);

      if (prev && $service.find(`option[value="${prev}"]`).length) {
        $service.val(prev);
      } else {
        const $first = $service.find("option[value!='']").first();
        if ($first.length){ $service.val($first.val()); }
      }
      if ($service.data("select2")) $service.trigger("change.select2"); else $service.trigger("change");
    }

    // ---------- SERVICE → FONCTION (AJAX)
    function reloadFonctions(){
      if (!exists($fonction) || !exists($service)) return;
      const serviceId = safeVal($service);
      const current   = safeVal($fonction);

      $fonction.prop("disabled", true).empty().append(new Option("", "", false, false));

      $.getJSON("/ajax/fonctions-par-service/", { service: serviceId })
        .done(function (data) {
          $.each(data || [], function (i, item) {
            $fonction.append(new Option(item.fonction, item.id, false, false));
          });
          if (current && $fonction.find(`option[value="${current}"]`).length) $fonction.val(current);
          $fonction.trigger("change");
        })
        .fail(function(){
          $fonction.empty().append(new Option("", "", false, false));
        })
        .always(function(){ $fonction.prop("disabled", false); });
    }

    // ---------- Niveau depuis le service sélectionné
    function serviceNiveau() {
      if (!exists($service)) return null;
      const $opt = $service.find("option:selected");
      return ($opt.data("niveau") || $opt.attr("data-niveau") || "").toString().toLowerCase();
    }

    function setScopeUI(scope){
      if (scope === "local"){
        if (exists($regionField)) { $regionField.val(""); hideField($regionField); if ($regionField.data("select2")) $regionField.trigger("change.select2"); else $regionField.trigger("change"); }
        if (exists($egliseField)) { showField($egliseField); ensureSelect2($egliseField); }
      } else if (scope === "regional"){
        if (exists($egliseField)) { $egliseField.val(""); hideField($egliseField); if ($egliseField.data("select2")) $egliseField.trigger("change.select2"); else $egliseField.trigger("change"); }
        if (exists($regionField)) { showField($regionField); ensureSelect2($regionField); }
      } else {
        if (exists($egliseField)) { $egliseField.val(""); hideField($egliseField); if ($egliseField.data("select2")) $egliseField.trigger("change.select2"); else $egliseField.trigger("change"); }
        if (exists($regionField)) { $regionField.val(""); hideField($regionField); if ($regionField.data("select2")) $regionField.trigger("change.select2"); else $regionField.trigger("change"); }
      }
    }

    function currentScopeFromCheckboxes(){
      if (exists($persEglise) && $persEglise.prop("checked")) return "local";
      if (exists($persRegion) && $persRegion.prop("checked")) return "regional";
      return "national";
    }

    function applyScope(scope){
      // 1) Filtrer les services par niveau (national/regional/local)
      rebuildServiceOptions(scope === "local" ? "local" : scope);

      // 2) Ajuster l’UI (église/région)
      setScopeUI(scope);

      // 3) Recharger Fonctions et LT (avec service + eg/region)
      reloadFonctions();
      reloadLT();
    }

    function onCheckboxChange(e){
      // exclusivité
      if (exists($persEglise) && exists($persRegion)) {
        if ($(e.target).is($persEglise) && $persEglise.prop("checked")) $persRegion.prop("checked", false);
        else if ($(e.target).is($persRegion) && $persRegion.prop("checked")) $persEglise.prop("checked", false);
      }
      applyScope(currentScopeFromCheckboxes());
    }

    // ---------- Changement de SERVICE ⇒ adapter scope, fonctions et LT [MAJ] ----------
    function applyServiceScopeToLT() {
      const niveau = serviceNiveau();
      if (!niveau) return;

      if (niveau === "national") {
        if (exists($egliseField)) { $egliseField.val(""); hideField($egliseField); if ($egliseField.data("select2")) $egliseField.trigger("change.select2"); else $egliseField.trigger("change"); }
        if (exists($regionField)) { $regionField.val(""); hideField($regionField); if ($regionField.data("select2")) $regionField.trigger("change.select2"); else $regionField.trigger("change"); }
      } else if (niveau === "regional") {
        if (exists($egliseField)) { $egliseField.val(""); hideField($egliseField); if ($egliseField.data("select2")) $egliseField.trigger("change.select2"); else $egliseField.trigger("change"); }
        if (exists($regionField)) { showField($regionField); ensureSelect2($regionField); }
      } else if (niveau === "local") {
        if (exists($regionField)) { $regionField.val(""); hideField($regionField); if ($regionField.data("select2")) $regionField.trigger("change.select2"); else $regionField.trigger("change"); }
        if (exists($egliseField)) { showField($egliseField); ensureSelect2($egliseField); }
      }

      reloadFonctions();
      reloadLT(); // [MAJ] tient compte de service
    }

    // Brancher les events
    if (exists($persEglise)) $persEglise.on("change.scope", onCheckboxChange);
    if (exists($persRegion)) $persRegion.on("change.scope", onCheckboxChange);
    if (exists($service)) {
      $service.on("change", toggleInstitut);
      $service.on("change.fonctions", reloadFonctions);
      $service.on("change.niveau", applyServiceScopeToLT); // [MAJ]
    }

    // ---------- Au chargement : défaut national ----------
    (function initDefaults(){
      const initScope = currentScopeFromCheckboxes();
      applyScope(initScope);   // filtre services, set UI, charge fonctions + LT
      applyServiceScopeToLT(); // ajuste visuels selon le niveau réel du service courant
    })();

    // ---------- CNPS ----------

    function toggleCNPS(){
      if (!exists($declare) || !exists($ncnps)) return;
      const on = $declare.prop("checked");
      if (on) { showField($ncnps); $ncnps.prop("disabled", false); }
      else { hideField($ncnps); $ncnps.val("").prop("disabled", true); }
    }
    if (exists($declare)) { $declare.on("change", toggleCNPS); toggleCNPS(); }

    // ---------- MutationObserver ----------
    const root = document.querySelector(".card-body") || document.body;
    const mo = new MutationObserver(debounce(() => {
      toggleMembreFields();
      toggleInstitut();
      toggleCNPS();
    }, 150));
    mo.observe(root, { childList: true, subtree: true });
  });

})(jQuery);
