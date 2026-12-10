const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (value, zone) => {
  if (!value) return "Not provided by Epic";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "Not provided by Epic";
  return d.toLocaleString("en-IN", zone ? {timeZone:zone,dateStyle:"medium",timeStyle:"short"} : {dateStyle:"medium",timeStyle:"short"});
};

function renderCreatorPosts(posts, feedError) {
  const target = $("creator-posts");
  if (!posts?.length) {
    target.innerHTML = '<div class="empty">' + esc(feedError || "No public uploads are available right now.") + '</div>';
    $("creator-updated").textContent = "Source: VGaming public YouTube uploads feed.";
    return;
  }
  target.innerHTML = posts.slice(0,3).map((post, index) => {
    const thumb = post.thumbnail ? '<img src="' + esc(post.thumbnail) + '" alt="" loading="lazy">' : '<div class="creator-placeholder">VG</div>';
    return '<article class="creator-card"><a class="creator-thumb" href="' + esc(post.url) + '" target="_blank" rel="noreferrer">' + thumb + '<span>▶</span></a><div class="creator-card-body"><small>UPLOAD ' + (index+1) + '</small><a class="creator-title" href="' + esc(post.url) + '" target="_blank" rel="noreferrer">' + esc(post.title) + '</a><time>' + esc(fmt(post.publishedAt,"Asia/Kolkata")) + ' IST</time></div></article>';
  }).join("");
  $("creator-updated").textContent = "Showing the 3 newest public uploads · Feed checked with the latest Epic scan.";
}
function renderSignals(items) {
  const target = $("signal-list");
  if (!items?.length) { target.innerHTML = '<div class="empty">No new public catalog changes in the latest recorded scan.</div>'; return; }
  target.innerHTML = items.slice(0,20).map(x => '<article class="signal"><span class="dot"></span><div><strong>' + esc(x.message) + '</strong><p>' + esc(x.region) + ' · ' + esc(x.type) + (x.productId ? ' · ID ' + esc(x.productId) : '') + '</p></div><time>' + esc(fmt(x.at,"Asia/Kolkata")) + ' IST</time></article>').join("");
}
function renderRecords(items) {
  const target = $("record-list");
  if (!items?.length) { target.innerHTML = '<tr><td colspan="6" class="empty">No promoted entries found.</td></tr>'; return; }
  target.innerHTML = items.map(x => {
    const detected = x.firstDetectedAt;
    const recent = detected && (Date.now() - new Date(detected).getTime()) < 24 * 60 * 60 * 1000;
    return '<tr class="' + (recent ? "recent-entry" : "") + '"><td>' + esc(x.title) + (recent ? '<span class="new-tag">NEW</span>' : '') + '</td><td><span class="pill">' + esc(x.region) + '</span></td><td><span class="epic-time">' + esc(fmt(x.epicCreatedAt,"Asia/Kolkata")) + '</span></td><td><span class="epic-time">' + esc(fmt(x.epicUpdatedAt,"Asia/Kolkata")) + '</span></td><td><span class="first-seen">' + esc(fmt(detected,"Asia/Kolkata")) + ' IST</span></td><td>' + (x.storeUrl ? '<a class="store" href="' + esc(x.storeUrl) + '" target="_blank" rel="noreferrer">Open ↗</a>' : "—") + '</td></tr>';
  }).join("");
}
function renderPrediction(candidate) {
  const toast = $("prediction-toast");
  if (!candidate) {
    $("prediction-title").textContent = "No identifiable candidate yet";
    $("prediction-reason").textContent = "No upcoming 100% offer or mystery placeholder is currently visible in the public feed.";
    $("prediction-confidence").textContent = "NO PUBLIC SIGNAL";
    $("prediction-link").hidden = true;
  } else {
    $("prediction-title").textContent = candidate.title || "Mystery giveaway placeholder";
    $("prediction-reason").textContent = candidate.reason || "A public catalog clue was detected. This is not confirmation.";
    $("prediction-confidence").textContent = (candidate.confidence || "Unconfirmed").toUpperCase();
    const link = $("prediction-link");
    if (candidate.storeUrl) { link.href = candidate.storeUrl; link.hidden = false; } else link.hidden = true;
  }
  toast.hidden = false;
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
    $("checked").textContent = "Last actual feed check: " + fmt(status.lastCheckedAt || latest.scannedAt,"Asia/Kolkata") + " IST";
    $("entries").textContent = latest.records?.length ?? 0;
    $("signals-count").textContent = latest.signals?.length ?? 0;
    renderSignals(latest.signals || []); renderRecords(latest.records || []); renderCreatorPosts(latest.youtubePosts || [], latest.youtubeFeedError);
    $("next-window").textContent = "Continuous monitoring: 24 hours a day · Every 5 minutes";
    const mysteryFallback = (latest.records || []).find(x => /mystery|secret game/i.test(x.title || ""));
    const candidate = latest.suspectedFreeGame || (mysteryFallback ? {
      title: mysteryFallback.title, storeUrl: mysteryFallback.storeUrl,
      confidence: "Placeholder only",
      reason: "Epic has exposed a mystery-game placeholder, but the actual game's identity is not public yet."
    } : null);
    renderPrediction(candidate);
    if (status.errors?.length) $("error").textContent = status.errors.join(" · ");
  } catch(e) { $("state").textContent = "Waiting for first run"; $("error").textContent = e.message; }
}
$("refresh").addEventListener("click",load);
$("dismiss-toast").addEventListener("click",()=>$("prediction-toast").hidden=true);
load();
setInterval(load,60000);
