/* Designmap Map and Compare behavior using exact comparisons from data.js. */
(function () {
  'use strict';
  const D = window.DesignData, V = D.versions, $ = id => document.getElementById(id);
  const page = document.body.dataset.page;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const state = {a: D.order.at(-2) || D.latest, b: D.latest, component: null, returnFocus: null};
  if (page === 'map') state.a = D.reviewedAt;
  const pair = () => D.pairs[state.a + ':' + state.b];
  const find = (version, id) => [...V[version].elements, ...V[version].components].find(e => e.id === id);
  const entity = id => find(state.b, id) || find(state.a, id);
  const shapeKind = e => e.kind === 'module' ? 'module' : e.tier === 2 ? 'helper' : e.kind;
  const typeLabel = e => shapeKind(e);
  const typeIcons = {module:'▣',component:'▣',class:'□',interface:'◇',adapter:'◧',helper:'●',function:'ƒ'};
  const typeIcon = e => typeIcons[shapeKind(e)] || '□';
  const countLabel = (n, noun) => `${n} ${noun}${n === 1 ? '' : noun === 'class' ? 'es' : 's'}`;
  const change = id => pair().changes[id] || '';
  function statusIcon(card) {
    if (card.status === 'approved') return card.tradeoff ? '✓' : '';
    if (card.unexplained || card.status === 'proposed' || card.status === 'needs-you' || card.status === 'waiting-for-reason') return '⚠';
    return '';
  }
  function overallStatus(id) {
    const ids = new Set([id]);
    for (const v of [V[state.a], V[state.b]]) for (const e of v.elements) {
      if (e.component === id || e.owner === id) ids.add(e.id);
    }
    const cards = pair().cards.filter(c => c.entries.some(e => ids.has(e.element)));
    return cards.some(c => statusIcon(c) === '⚠') ? '⚠' : cards.some(c => statusIcon(c) === '✓') ? '✓' : '';
  }
  function renderProgress() {
    const count = D.pairs[D.reviewedAt + ':' + D.latest].cards.length;
    $('review-progress').textContent = `Reviewed up to ${D.reviewedAt}. ${countLabel(count,'change')} since.`;
    if ($('review-link')) {
      $('review-link').href = `compare.html?a=${D.reviewedAt}&b=${D.latest}`;
      $('review-link').textContent = `Since your last review at ${D.reviewedAt}: ${countLabel(count,'change')} →`;
    }
  }
  const image = (source, label) => source ? `<img class="design-image" src="${esc(source)}" alt="${esc(label)}">` : '';

  function renderMap() {
    const version = V[state.b];
    const component = version.components.find(c => c.id === state.component);
    $('breadcrumb').innerHTML = component
      ? `<button type="button" data-system>All components</button><strong>${esc(component.name)}</strong>`
      : '<strong>System</strong>';
    $('map-range').textContent = `Latest · ${state.b} · compared with ${state.a}`;
    $('map-art').innerHTML = component ? '' : image(D.mapImage, 'System design diagram');
    const components = component ? '' : version.components.map(c =>
      `<button class="card component-frame" data-component="${esc(c.id)}"><strong>${esc(c.name)}</strong><p>${esc(c.role)}</p></button>`
    ).join('');
    const elements = version.elements.filter(e => component ? e.component === component.id : !version.components.some(c => c.id === e.component));
    $('map-cards').innerHTML = components + elements.map(e =>
      `<article class="card element-card ${change(e.id)}"><span class="card-status">${overallStatus(e.id)}</span><p class="kind-label">${esc(typeLabel(e))}</p><button class="element-title" data-element="${esc(e.id)}">${typeIcon(e)} ${esc(e.name)}</button><p>${esc(e.role)}</p></article>`
    ).join('') || '<p>No part of the code has a note yet.</p>';
    $('undescribed').textContent = version.notDescribedCount ? `${version.notDescribedCount} parts of the code have no note yet` : '';
  }
  function memberLines(id, entries = pair().entries) {
    const lines = entries.filter(e => e.element === id && e.member && !e.fact.type.startsWith('edge-'));
    return `<pre class="member-diff">${lines.map(e => `<span class="${e.fact.type === 'element-added' ? 'added' : e.fact.type === 'element-removed' ? 'removed' : 'changed'}">${esc(e.text)}</span>`).join('\n') || 'No methods or fields changed.'}</pre>`;
  }
  // An overloaded member gets one row per declared overload, then its implementation if any.
  const memberRows = m => (m.overloads.length
    ? [...m.overloads.map(s => ['overload', s]), ...(m.signature ? [['implementation', m.signature]] : [])]
    : [['', m.signature]]
  ).map(([label, s]) => `<li><code>${esc(m.kind)} ${esc(m.name)}${label ? ' · ' + label : ''} ${esc(s)}</code></li>`);
  function openElement(id) {
    const e = entity(id);
    if (!e) return;
    const dialog = $('class-popup');
    if (!dialog.open) state.returnFocus = document.activeElement;
    const entries = pair().entries.filter(f => f.element === id);
    const stories = pair().cards.filter(c => c.entries.some(f => f.element === id) || c.seeds.includes(id));
    dialog.innerHTML = `<button class="close" data-close aria-label="Close class popup">×</button><p class="kind-label">${esc(typeLabel(e))}</p><h2 id="popup-title">${typeIcon(e)} ${esc(e.name)}</h2><p>${esc(e.role)}</p>${entries.length ? `<p class="popup-change">What changed from ${state.a} to ${state.b}: ${esc(entries.filter(f => !f.member).map(f => f.text).join(' '))}</p>${memberLines(id)}${stories.map(c => `<p><a href="compare.html?a=${state.a}&b=${state.b}#${esc(c.slug)}">Why: ${esc(c.title)}</a></p>`).join('')}` : ''}<details><summary>Methods and fields</summary><ul>${e.members.flatMap(memberRows).join('') || '<li>None.</li>'}</ul></details>`;
    dialog.className = `class-popup kind-${shapeKind(e)}`;
    if (!dialog.open) dialog.showModal();
    if (page === 'map') history.replaceState(null,'',`#${encodeURIComponent(id)}`);
  }
  function storyCard(card) {
    const status = {approved:card.tradeoff ? '✓ Approved, with a trade-off' : '✓ Approved',proposed:'⚠ Proposed, needs your approval','needs-you':'⚠ Needs your decision','waiting-for-reason':'Waiting for a reason'}[card.status] || card.status || 'Status not specified';
    return `<article class="card story ${card.unexplained ? 'unexplained' : ''}" id="${esc(card.slug)}"><div class="story-heading"><h2><a href="#${esc(card.slug)}">${esc(card.title || 'Title not specified')}</a></h2><span class="story-status">${esc(status)}</span></div><p class="story-prose">${esc(card.prose || 'Not described yet.')}</p>${image(card.image, card.title || 'Change diagram')}${card.seeds.map(id => {
      const element = entity(id);
      return element ? `<button data-element="${esc(id)}">${esc(element.name)}</button>` : '';
    }).join(' ')}${card.tradeoff ? `<p class="tradeoff"><b>Trade-off:</b> ${esc(card.tradeoff)}</p>` : ''}<details class="finding exact-changes"><summary>Exact code changes</summary><div class="body"><ul>${card.entries.map(e => `<li class="${e.text.startsWith('+') ? 'added' : e.text.startsWith('-') ? 'removed' : 'changed'}">${esc(e.text)}</li>`).join('')}</ul></div></details></article>`;
  }
  function renderCompare() {
    const cards = pair().cards, unexplained = cards.filter(c => c.unexplained).length;
    $('diff-headline').textContent = `From ${state.a} to ${state.b}: ${countLabel(cards.length-unexplained,'change')} with a story, ${unexplained} with no story yet.`;
    if (pair().notDescribedUnexplained) $('diff-headline').textContent += ` ${pair().notDescribedUnexplained} more changes are in parts of the code that have no note yet.`;
    $('delta-list').innerHTML = cards.map(storyCard).join('') || '<p class="card">No code changed between these two versions.</p>';
    $('agreement-diff').innerHTML = pair().mapDiff ? `<details class="card agreement-diff"><summary>Changes to the design summary (MAP.md)</summary><pre>${esc(pair().mapDiff)}</pre></details>` : '';
    renderProgress();
  }
  function closePopup() { $('class-popup').close(); state.returnFocus?.focus(); }
  document.addEventListener('click',event => {
    const el = event.target.closest('button, [data-component], [data-element]');
    if (!el) return;
    if (el.hasAttribute('data-system')) { state.component = null; renderMap(); }
    if (el.dataset.component) {state.component = el.dataset.component; renderMap();}
    if (el.dataset.element) openElement(el.dataset.element);
    if (el.hasAttribute('data-close')) closePopup();
  });
  $('class-popup').addEventListener('cancel',event => {event.preventDefault(); closePopup();});
  function openHash() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); }
    catch (error) { if (error instanceof URIError) return; throw error; }
    if (page === 'map' && entity(id)) {state.component = entity(id).component; renderMap(); openElement(id);}
    else if (id && $(id)) $(id).scrollIntoView({block:'start'});
  }
  if (page === 'compare') {
    const params = new URLSearchParams(location.search);
    if (D.order.includes(params.get('a'))) state.a = params.get('a');
    if (D.order.includes(params.get('b'))) state.b = params.get('b');
    for (const [id,version] of [['version-a',state.a],['version-b',state.b]]) {
      $(id).innerHTML = D.order.map(v => `<option>${v}</option>`).join(''); $(id).value = version;
      $(id).addEventListener('change',() => {state.a = $('version-a').value; state.b = $('version-b').value; history.replaceState(null,'',`?a=${state.a}&b=${state.b}${location.hash}`); renderCompare(); openHash();});
    }
    renderCompare();
  } else {
    $('system-intro').textContent = D.intro;
    renderMap();
  }
  $('proposal-banner').hidden = !D.proposal;
  renderProgress(); openHash(); window.addEventListener('hashchange',openHash);
})();
