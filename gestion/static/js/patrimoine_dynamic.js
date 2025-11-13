// static/js/patrimoine_dynamic.js
(function ($, window, document) {
  "use strict";

  // ---------- Helpers ----------
  function $pick(selArr) { for (const s of selArr) { const $el = $(s); if ($el.length) return $el; } return $(); }
  function exists($el)   { return $el && $el.length > 0; }
  function s2wrap($el)   { const $n = $el.next(); return ($n.hasClass("select2") || $n.hasClass("select2-container")) ? $n : $(); }
  function container($el){
    if (!exists($el)) return $();
    const $c1 = $el.closest(".mb-3, .form-group, .field, .form-row, .row, .form-item, .form-field, [class*='col-'], .col");
    if ($c1.length) return $c1;
    return $el.parent();
  }
  function showField($el){
    if (!exists($el)) return;
    const $c = container($el), $w = s2wrap($el);
    $c.removeClass("d-none hidden visually-hidden").show().css("display","");
    $el.show().css("display","");
    if ($w.length) $w.removeClass("d-none hidden visually-hidden").show().css("display","");
  }
  function hideField($el){
    if (!exists($el)) return;
    const $c = container($el), $w = s2wrap($el);
    $c.addClass("d-none").hide();
    $el.hide();
    if ($w.length) $w.addClass("d-none").hide();
  }
  function setRequired($el, on){
    if (!exists($el)) return;
    try { $el.prop("required", !!on); } catch(e){}
  }
  function clearValue($el){
    if (!exists($el)) return;
    // select (normal or select2)
    if ($el.is("select")) {
      $el.val("");
      $el.trigger($el.data("select2") ? "change.select2" : "change");
      return;
    }
    // input/textarea
    $el.val("");
  }
  function ensureSelect2($el){
    if (!exists($el)) return;
    if (!$el.hasClass("select2-hidden-accessible") && !$el.data("select2") && $.fn && $.fn.select2) {
      try { $el.select2({ width: "100%" }); } catch(e){}
    }
  }

  // ---------- Captures ----------
  const $typeBien   = $pick(["[data-role='patr-type-bien']", "#id_type_bien", "[name='type_bien']"]);
  const $status     = $pick(["[data-role='patr-status']", "#id_status", "[name='status']"]);

  const $superficie = $pick(["[data-role='patr-superficie']", "#id_superficie_m2", "[name='superficie_m2']"]);
  const $localite   = $pick(["[data-role='patr-localite']", "#id_localite", "[name='localite']"]);
  const $titre      = $pick(["[data-role='patr-titre']", "#id_titre_propriete", "[name='titre_propriete']"]);
  const $autreTitre = $pick(["[data-role='patr-autre-titre']", "#id_autre_titre", "[name='autre_titre']"]);
  const $typeBat    = $pick(["[data-role='patr-type-bat']", "#id_type_batiment", "[name='type_batiment']"]);
  const $niveau     = $pick(["[data-role='patr-niveau']", "#id_niveau", "[name='niveau']"]);
  const $etatBien   = $pick(["[data-role='patr-etat-bien']", "#id_etat_bien", "[name='etat_bien']"]);
  const $etatBat    = $pick(["[data-role='patr-etat-bat']", "#id_etat_batiment", "[name='etat_batiment']"]);
  const $comment    = $pick(["[data-role='patr-commentaire']", "#id_commentaire", "[name='commentaire']"]);
  const $nombre     = $pick(["[data-role='patr-nombre']", "#id_nombre", "[name='nombre']"]);
  const $position   = $pick(["[data-role='patr-position']", "#id_position", "[name='position']"]);
  const $eglise     = $pick(["[data-role='patr-eglise']", "#id_eglise", "[name='eglise']"]);

  // ---------- Init Select2 ----------
  [ $typeBien, $status, $localite, $titre, $typeBat, $etatBien, $etatBat ].forEach(ensureSelect2);

  // ---------- Métadonnées du Type de bien (data-* injectés par le widget) ----------
  function readTypeBienMeta(){
    if (!exists($typeBien)) return { cat:null, imm:null };
    const $opt = $typeBien.find("option:selected");
    return {
      cat: ($opt.attr("data-categorie") || "").toUpperCase(),           // 'TERRAIN', 'LIEU_CULTE', ...
      imm: $opt.attr("data-immobilier") === "1" ? true : ($opt.attr("data-immobilier") === "0" ? false : null)
    };
  }

  // ---------- Resets ----------
  function resetAll(){
    // masque & retire required (on ne vide pas ici — on vide au cas par cas)
    [$superficie,$localite,$titre,$autreTitre,$typeBat,$niveau,$etatBien,$etatBat].forEach(function($f){
      hideField($f); setRequired($f,false);
    });
  }

  // ---------- Règles dépendantes ----------
  function applyTitreAutre(){
    if (!exists($titre) || !exists($autreTitre)) return;
    const v = String($titre.val() || "").toUpperCase();
    if (v === "AUTRE" || v === "AUTRES") { showField($autreTitre); setRequired($autreTitre,true); }
    else { hideField($autreTitre); setRequired($autreTitre,false); clearValue($autreTitre); }
  }

  // IMPORTANT: ne rien faire si le bloc bâtiment est caché (ex. statut MOBILIER)
  function applyTypeBatiment(){
    if (!exists($typeBat) || !exists($niveau)) return;
    const wrap = s2wrap($typeBat);
    const isVisible = container($typeBat).is(":visible") || (wrap.length && wrap.is(":visible"));
    if (!isVisible) return; // ← évite de rallumer niveau en mode MOBILIER

    const tb = String($typeBat.val() || "");
    showField($niveau);
    setRequired($niveau, tb === "IMMEUBLE");
    if (tb !== "IMMEUBLE" && exists($niveau)) {
      // garde visible mais pas requis; si tu veux, tu peux remettre 0
      // $niveau.val("0");
    }
  }

  // ---------- Overlay statut MOBILIER ----------
  // Retourne true si le statut MOBILIER "prend la main"
  function overlayStatusIfMobilier(){
    if (!exists($status)) return false;
    const st = String(($status.val() || "")).toUpperCase();
    if (st !== "MOBILIER") return false;

    // MOBILIER → on ne gère QUE etat_bien
    hideField($superficie); clearValue($superficie); setRequired($superficie,false);
    hideField($localite);   // à toi de décider si on doit aussi clearValue($localite)
    hideField($titre);      clearValue($titre); setRequired($titre,false);
    hideField($autreTitre); clearValue($autreTitre); setRequired($autreTitre,false);

    hideField($typeBat);    clearValue($typeBat); setRequired($typeBat,false);
    hideField($niveau);     // niveau numérique → à laisser tel quel (back le mettra à 0 si tu veux)
    hideField($etatBat);    clearValue($etatBat); setRequired($etatBat,false);

    showField($etatBien);   setRequired($etatBien,true);
    return true;
  }

  // ---------- Cœur : application de la visibilité ----------
  function applyVisibility(){
    resetAll();

    // Priorité absolue: statut MOBILIER
    if (overlayStatusIfMobilier()) return;

    const meta = readTypeBienMeta();
    const cat  = meta.cat;

    // 1) TERRAIN
    if (cat === "TERRAIN") {
      showField($superficie); setRequired($superficie, false); // -> mets true si obligatoire chez toi
      showField($localite);   setRequired($localite,  true);
      showField($titre);      setRequired($titre,     false);
      applyTitreAutre();

      hideField($typeBat); setRequired($typeBat,false);
      hideField($niveau);  setRequired($niveau,false);
      hideField($etatBat); setRequired($etatBat,false);
      hideField($etatBien);
      return;
    }

    // 2) BÂTIMENTS
    const BUILDING = ["LIEU_CULTE","ECOLE","ETABLISSEMENT_SANITAIRE","MAGASIN"];
    if (BUILDING.includes(cat)) {
      showField($localite);   setRequired($localite, true);
      showField($titre);      setRequired($titre,    false);
      applyTitreAutre();

      showField($typeBat);    setRequired($typeBat,  true);
      // niveau: visible tout le temps ici; requis uniquement si IMMEUBLE (voir applyTypeBatiment)
      showField($niveau);     setRequired($niveau,   false);
      showField($etatBat);    setRequired($etatBat,  false);

      hideField($superficie); setRequired($superficie,false);
      hideField($etatBien);
      // attention: on n'appelle applyTypeBatiment() qu'après, et seulement si visible
      return;
    }

    // 3) AUTRES (INSTRUMENT, ENERGIE, AUTRE)
    showField($etatBien); setRequired($etatBien,true);
    // le reste reste masqué
  }

  // ---------- Bind des events ----------
  function bindEvents(){
    if (exists($typeBien)) $typeBien.on("change.patr", function(){
      applyVisibility();
      // Recalage du niveau si le bloc bâtiment est visible
      const wrap = s2wrap($typeBat);
      const vis = container($typeBat).is(":visible") || (wrap.length && wrap.is(":visible"));
      if (vis) applyTypeBatiment();
    });

    if (exists($status)) $status.on("change.patr", function(){
      applyVisibility();
      // idem
      const wrap = s2wrap($typeBat);
      const vis = container($typeBat).is(":visible") || (wrap.length && wrap.is(":visible"));
      if (vis) applyTypeBatiment();
    });

    if (exists($titre))  $titre.on("change.patr", applyTitreAutre);
    if (exists($typeBat)) $typeBat.on("change.patr", applyTypeBatiment);
  }

  // ---------- Init ----------
  $(function(){
    applyVisibility();
    applyTitreAutre();
    // N’applique le réglage des étages que si le champ bâtiment est visible
    (function(){
      const wrap = s2wrap($typeBat);
      const vis = container($typeBat).is(":visible") || (wrap.length && wrap.is(":visible"));
      if (vis) applyTypeBatiment();
    })();

    bindEvents();
  });

})(window.jQuery, window, document);
