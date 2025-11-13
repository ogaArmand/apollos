
const VAPID_PUBLIC_KEY = "{{ settings.VAPID_PUBLIC_KEY|default:'' }}"; // ou injecte via contexte
async function urlBase64ToUint8Array(base64) {
  const pad = "=".repeat((4 - base64.length % 4) % 4);
  const b64 = (base64 + pad).replace(/\-/g, "+").replace(/_/g, "/");
  const raw = atob(b64); const arr = new Uint8Array(raw.length);
  for (let i=0;i<raw.length;i++) arr[i]=raw.charCodeAt(i); return arr;
}
document.getElementById("btnNotify")?.addEventListener("click", async ()=>{
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) { alert("Push non supporté"); return; }
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: await urlBase64ToUint8Array(VAPID_PUBLIC_KEY)
  });
  await fetch("{% url 'pwa_sub' %}", {method:"POST", headers:{"Content-Type":"application/json","X-CSRFToken":"{{ csrf_token }}"},
    body: JSON.stringify({subscription: sub})
  });
  alert("Notifications activées !");
});
