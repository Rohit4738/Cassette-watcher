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
    target.innerHTML = '<div class="empty">' + esc(feedError || "No public Community posts are available right now.") + '</div>';
    $("creator-updated").textContent = "Source: VGaming public YouTube Posts tab.";
    return;
  }
  target.innerHTML = posts.slice(0,3).map((post, index) => {
    const image = post.images?.[0]
      ? '<a class="community-image" href="' + esc(post.url) + '" target="_blank" rel="noreferrer"><img src="' + esc(post.images[0]) + '" alt="Image attached to VGaming Community post" loading="lazy"></a>'
      : '';
    const poll = post.pollChoices?.length
      ? '<div class="community-poll"><small>COMMUNITY POLL</small>' + post.pollChoices.map(choice => '<div class="poll-choice">' + esc(choice) + '</div>').join('') + '</div>'
      : '';
    const body = post.text
      ? '<p class="community-text">' + esc(post.text) + '</p>'
      : (!image && !poll ? '<p class="community-text muted">Community post attachment</p>' : '');
    return '<article class="community-card"><div class="community-card-body"><small class="post-label">COMMUNITY POST ' + (index+1) + '</small>' + body + image + poll + '<div class="community-meta"><time>' + esc(post.publishedText || "Date not provided") + '</time><a href="' + esc(post.url) + '" target="_blank" rel="noreferrer">View post ↗</a></div></div></article>';
  }).join("");
  $("creator-updated").textContent = "Showing the 3 newest public Community posts · Posts tab checked during the latest scan.";
}
function renderSignals(items) {
  const target = $("signal-list");
  const preview = $("signal-preview");
  if (!items?.length) {
    preview.innerHTML = '<span class="muted">No new catalog changes in the latest scan.</span>';
    target.innerHTML = '<div class="empty">No new public catalog changes in the latest recorded scan.</div>';
    return;
  }
  preview.innerHTML = items.slice(0,2).map(x => '<div class="preview-line"><i></i><span>' + esc(x.message) + '</span></div>').join("");
  target.innerHTML = items.slice(0,20).map(x => '<article class="signal"><span class="dot"></span><div><strong>' + esc(x.message) + '</strong><p>' + esc(x.region) + ' · ' + esc(x.type) + (x.productId ? ' · ID ' + esc(x.productId) : '') + '</p></div><time>' + esc(fmt(x.at,"Asia/Kolkata")) + ' IST</time></article>').join("");
}
function renderRecords(items) {
  const target = $("record-list");
  const preview = $("record-preview");
  if (!items?.length) {
    preview.innerHTML = '<span class="muted">No promoted entries found.</span>';
    target.innerHTML = '<tr><td colspan="6" class="empty">No promoted entries found.</td></tr>';
    return;
  }
  preview.innerHTML = items.slice(0,3).map(x => '<div class="entry-preview"><span>' + esc(x.title) + '</span><small>' + esc(x.region) + '</small></div>').join("");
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
    renderSignals(latest.signals || []); renderRecords(latest.records || []); renderCreatorPosts(latest.communityPosts || [], latest.communityPostsError);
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
load();
setInterval(load,60000);
