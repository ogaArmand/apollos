// static/js/paiement_assurance_dynamic.js
document.addEventListener("DOMContentLoaded", () => {
  const selectAssurance  = document.getElementById("id_assurance");
  const montantPayeInput = document.getElementById("id_montant_a_payer");
  if (!selectAssurance || !montantPayeInput) return;

  // 1) Lire JSON propre (grâce à json.dumps côté Python)
  let optionsData = [];
  try {
    const raw = selectAssurance.getAttribute("data-options") || "[]";
    optionsData = JSON.parse(raw);
  } catch (e) {
    console.error("Erreur parsing data-options :", e);
  }

  // 2) Map clé = string(id), valeur = number(montant)
  const montantMap = new Map(
    optionsData.map(o => [String(o.id), Number(o.montant || 0)])
  );

  function updateMontant() {
    const selectedId = String(selectAssurance.value || "");
    const montant = montantMap.get(selectedId) ?? 0;
    montantPayeInput.value = montant;
  }

  // 3) Événements (Select2 inclus si utilisé)
  selectAssurance.addEventListener("change", updateMontant);
  if (window.jQuery && window.jQuery.fn && window.jQuery.fn.select2) {
    window.jQuery(selectAssurance).on("change.select2 select2:select", updateMontant);
  }

  // 4) Init
  updateMontant();
});
