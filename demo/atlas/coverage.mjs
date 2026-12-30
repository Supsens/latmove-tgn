let feedDay=24;

function feedDetail(){
  const d=COVERAGE.coverage[feedDay];
  return `<b>Day ${d.day} · ${d.split}</b> &nbsp; ${num(d.direct)} of ${num(d.rows)} sign-ins had a direct match (${(d.direct/d.rows*100).toFixed(3)}%). Another ${num(d.historyOnly)} had evidence only in their history. ${d.tags?`${d.directTags+d.historyOnlyTags} of ${d.tags} tagged events had either kind of evidence.`:"There were no tagged events that day."}`;
}
function setFeedDay(n){
  feedDay=n;
  $("feed-day").value=n;
  $("feed-caption").innerHTML=feedDetail();
  document.querySelectorAll("[data-feed]").forEach(el=>el.setAttribute("aria-pressed",String(+el.dataset.feed===feedDay)));
}
document.addEventListener("click",e=>{
  const bar=e.target.closest("[data-feed]");
  if(bar)setFeedDay(+bar.dataset.feed);
});
function flowExposure(){
  const all=COVERAGE.coverage;
  const line=all.map(d=>`<button data-feed="${d.day}" aria-pressed="${d.day===feedDay}" aria-label="Day ${d.day}, ${d.split}, ${d.direct} direct matches" title="Day ${d.day} · ${num(d.direct)} matches"><span style="height:${1000*d.direct/d.rows}%"></span></button>`).join("");
  return `<section class="panel section" id="flow-history">
  <div class="row"><h2>When was flow evidence available?</h2>
  ${select("feed-day","Inspect day",all.map(d=>[d.day,"Day "+d.day]),feedDay)}</div>
  <p>Direct matches per day as a share of sampled sign-ins. Select a bar to see the records covered by earlier host activity.</p>
  <div class="feed-plot"><div><small>10%</small><small>5%</small><small>0%</small></div><div class="feed-bars">${line}</div></div>
  <div class="feed-axis"><span>Training · 0–13</span><span>Val · 14–20</span><span>Test · 21–29</span></div>
  <p id="feed-caption" aria-live="polite">${feedDetail()}</p>
  <p>Only three of the 165,408 sign-ins on days 24–29 matched a completed flow. Missing matches alone cannot tell us whether a sensor was offline.</p>
  <h3>Remove the flow feed after training</h3>
  <p>8,714 test scores changed for each model. None of the 50 tagged events had any flow evidence, even in the four previous sign-ins at each host. Every changed alert was untagged.</p>
  <div class="scroll"><table><thead><tr><th>Joint fit</th><th>Original AP</th><th>Masked AP</th><th>Alerts added</th><th>Alerts removed</th></tr></thead>
  <tbody>${COVERAGE.summary.map(r=>`<tr><th>${r.model}</th><td>${r.originalAP.toFixed(5)}</td><td>${r.maskedAP.toFixed(5)}</td><td>${r.added}</td><td>${r.removed}</td></tr>`).join("")}</tbody></table></div>
  <p class="context-note">The model and cutoff stay fixed within each row. Input masking removes flow fields from both the current event and its history. AP means average precision.</p></section>`;
}
