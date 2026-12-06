const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const date = value => value ? new Date(value).toLocaleString() : "—";

function renderSignals(items) {
  const target = $("signal-list");
  if (!items?.length) { target.innerHTML = '<div class="empty">No new public catalog changes in the latest recorded scan.</div>'; return; }
  target.innerHTML = items.slice(0,20).map(x => '<article class="signal"><span class="dot"></span><div><strong>' + esc(x.message) + '</strong><p>' + esc(x.region) + ' · ' + esc(x.type) + (x.productId ? ' · ID ' + esc(x.productId) : '') + '</p></div><time>' + esc(date(x.at)) + '</time></article>').join("");
}
function renderRecords(items) {
  const target = $("record-list");
  if (!items?.length) { target.innerHTML = '<tr><td colspan="6" class="empty">No promoted entries found.</td></tr>'; return; }
  target.innerHTML = items.map(x => {
    const detected = x.firstDetectedAt;
    const recent = detected && (Date.now() - new Date(detected).getTime()) < 24 * 60 * 60 * 1000;
    return '<tr class="' + (recent ? "recent-entry" : "") + '"><td>' + esc(x.title) + (recent ? '<span class="new-tag">NEW</span>' : '') + '</td><td><span class="pill">' + esc(x.region) + '</span></td><td><span class="first-seen">' + esc(date(detected)) + '</span></td><td>' + esc(x.offerType || "Unknown") + '</td><td>' + (x.upcomingOffers || []).length + '</td><td>' + (x.storeUrl ? '<a class="store" href="' + esc(x.storeUrl) + '" target="_blank" rel="noreferrer">Open ↗</a>' : "—") + '</td></tr>';
  }).join("");
}
async function load() {
  $("error").textContent = "";
  try {
    const [a,b] = await Promise.all([
      fetch("data/latest.json?v="+Date.now(),{cache:"no-store"}),
      fetch("data/status.json?v="+Date.now(),{cache:"no-store"}).catch(()=>null)
    ]);
    if (!a.ok) throw new Error("Waiting for the first monitoring run.");
    const latest = await a.json(), status = b?.ok ? await b.json() : {};
    $("state").textContent = status.errors?.length ? "Feed warning" : (status.monitoringState || "Monitoring active");
    $("checked").textContent = "Last actual feed check: " + date(status.lastCheckedAt || latest.scannedAt);
    $("entries").textContent = latest.records?.length ?? 0;
    $("signals-count").textContent = latest.signals?.length ?? 0;
    renderSignals(latest.signals || []); renderRecords(latest.records || []);
    if (status.nextPromotionAt) {
      $("next-window").textContent = "Next monitoring window: " + date(status.windowStartsAt) + " · Promotion: " + date(status.nextPromotionAt);
    } else {
      $("next-window").textContent = "Next monitoring window will appear when Epic publishes a promotion date.";
    }
    if (status.errors?.length) $("error").textContent = status.errors.join(" · ");
  } catch(e) { $("state").textContent = "Waiting for first run"; $("error").textContent = e.message; }
}
$("refresh").addEventListener("click",load); load();
