// js/Personnel_eeadci_dynamic.js
(function ($) {
  "use strict";

  $(function () {
    // -------- Helpers
    const getContainer = ($el) => $el.closest(".form-group, .mb-3, .field, .form-row, .col-12, .col-md-6");
    const showField = ($el) => getContainer($el).show();
    const hideField = ($el) => getContainer($el).hide();
    const ensureSelect2 = ($el) => {
      if (!$el.length) return;
      // n'initialise qu'une seule fois
      if (!$el.hasClass("select2-hidden-accessible") && $el.data("select2") === undefined) {
        try { $el.select2({ width: "100%" }); } catch (e) {}
      }
    };
    const safeVal = ($el) => ($el.val() == null ? "" : String($el.val()));

    // -------- STATUS → CIBLE (Select2 dynamique)
    const $status = $("#id_status");
    const $cible  = $("#id_cible");

    function updateCibleOptions() {
      if (!$status.length || !$cible.length) return;

      const current = safeVal($cible);
      $cible.prop("disabled", true);

      $.getJSON("/ajax/structures-membre/", { status: safeVal($status) })
        .done(function (data) {
          $cible.empty();
          // option vide (au cas où)
          $cible.append(new Option("", "", false, false));
          $.each(data || [], function (i, item) {
            // attend {id, nom}
            $cible.append(new Option(item.nom, item.id, false, false));
          });

          // si l'ancienne valeur existe encore, on la remet
          if (current && $cible.find(`option[value="${current}"]`).length) {
            $cible.val(current);
          }

          // Select2 : on notifie un vrai 'change'
          if ($cible.hasClass("select2-hidden-accessible")) {
            $cible.trigger("change");
          }
        })
        .fail(function () {
          // En cas d’erreur, on garde au moins une option vide
          $cible.empty().append(new Option("", "", false, false));
        })
        .always(function () {
          $cible.prop("disabled", false);
        });
    }

    $status.on("change", updateCibleOptions);
    // init sélecteurs
    ensureSelect2($cible);
    ensureSelect2($status);
    updateCibleOptions();

    // -------- EST MEMBRE (affiche/masque champs)
    const $estMembre = $("#id_estmembre");
    const $membre    = $("#id_membre");
    const $nom       = $("#id_nom");
    const $contact   = $("#id_contact");
    const $domicile  = $("#id_domicile");
    const $eglise    = $("#id_votreeglise");

    function toggleMembreFields() {
      const isChecked = $estMembre.prop("checked");
      if (isChecked) {
        showField($membre);
        hideField($nom);
        hideField($contact);
        hideField($domicile);
        hideField($eglise);
      } else {
        hideField($membre);
        showField($nom);
        showField($contact);
        showField($domicile);
        showField($eglise);
      }
    }

    $estMembre.on("change", toggleMembreFields);
    ensureSelect2($membre);
    toggleMembreFields();

    // -------- SERVICE → INSTITUT
    const $service           = $("#id_service");
    const $institut          = $("#id_institut");
    const $institutContainer = getContainer($institut);

    function toggleInstitut() {
      // On compare en string, sans .toLowerCase() (inutile et dangereux si vide)
      const v = safeVal($service);
      // Ajuste "2" => l’ID qui déclenche l’affichage
      if (v === "2") {
        $institutContainer.show();
        ensureSelect2($institut);
        // force un refresh select2 si déjà initialisé
        if ($institut.hasClass("select2-hidden-accessible")) {
          $institut.trigger("change");
        }
      } else {
        $institutContainer.hide();
      }
    }

    $service.on("change", toggleInstitut);
    ensureSelect2($service);
    toggleInstitut();

    // -------- PERSONNEL EGLISE / REGION
    const $persEglise  = $("#id_personneleglise");
    const $persRegion  = $("#id_personnelregion");
    const $egliseField = $("#id_eglise");
    const $regionField = $("#id_region");

    function togglePersonnel() {
      const isEglise = $persEglise.prop("checked");
      const isRegion = $persRegion.prop("checked");

      if (isEglise && !isRegion) {
        showField($egliseField);
        hideField($regionField);
      } else if (!isEglise && isRegion) {
        hideField($egliseField);
        showField($regionField);
      } else {
        // si les deux décochés (ou les deux cochés par erreur), on masque tout
        hideField($egliseField);
        hideField($regionField);
      }
    }

    $persEglise.on("change", togglePersonnel);
    $persRegion.on("change", togglePersonnel);
    ensureSelect2($egliseField);
    ensureSelect2($regionField);
    togglePersonnel();

    // -------- SERVICE → FONCTION (liste dépendante)
    const $fonction = $("#id_fonction");
    ensureSelect2($fonction);

    $service.on("change", function () {
      const serviceId = safeVal($service);
      const current   = safeVal($fonction);

      $fonction.prop("disabled", true).empty().append(new Option("", "", false, false));

      $.getJSON("/ajax/fonctions-par-service/", { service: serviceId })
        .done(function (data) {
          $.each(data || [], function (i, item) {
            // attend {id, fonction}
            $fonction.append(new Option(item.fonction, item.id, false, false));
          });

          if (current && $fonction.find(`option[value="${current}"]`).length) {
            $fonction.val(current);
          }

          if ($fonction.hasClass("select2-hidden-accessible")) {
            $fonction.trigger("change");
          } else {
            $fonction.trigger("change"); // au minimum
          }
        })
        .fail(function () {
          $fonction.empty().append(new Option("", "", false, false));
        })
        .always(function () {
          $fonction.prop("disabled", false);
        });
    });

    // Déclencher au chargement si une valeur de service existe déjà
    if (safeVal($service)) {
      $service.trigger("change");
    }
  });
})(jQuery);
