/* Designmap Map and Compare behavior using exact comparisons from data.js. */
(async function () {
  'use strict';
  const D = window.DesignData, V = D.versions, $ = id => document.getElementById(id);
  window.DesignmapReady = window.DesignLayout.prepare(D, window.ELK);
  await window.DesignmapReady;
  const page = document.body.dataset.page;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  const state = {a: D.order.at(-2) || D.latest, b: D.latest, component: null, everything: false, returnFocus: null};
  if (page === 'map') state.a = D.reviewedAt;
  const pair = () => D.pairs[state.a + ':' + state.b];
  const find = (version, id) => [...V[version].elements, ...V[version].components].find(e => e.id === id);
  const entity = id => find(state.b, id) || find(state.a, id);
  const shapeKind = window.DesignLayout.shapeKind;
  const typeLabel = e => shapeKind(e) === 'interface' ? '«interface»' : shapeKind(e);
  const typeIcons = {module:'▣',component:'▣',class:'□',interface:'◇',adapter:'◧',helper:'●',function:'ƒ'};
  const typeIcon = e => typeIcons[shapeKind(e)] || '□';
  const countLabel = (n, noun) => `${n} ${noun}${n === 1 ? '' : noun === 'class' ? 'es' : 's'}`;
  const change = id => pair().changes[id] || '';
  const legend = () => `<div class="map-legend" aria-label="Shapes, changes, arrows and status legend">
    ${['added','removed','changed'].map(c => `<span><i class="outline ${c}"></i>${c[0].toUpperCase()+c.slice(1)} box</span>`).join('')}
    ${['class','interface','adapter','helper','frame'].map(c => `<span><i class="shape-key ${c}"></i>${c === 'frame' ? 'Module / component frame' : c[0].toUpperCase()+c.slice(1)}</span>`).join('')}
    ${[['module','Module / package'],['class','Class'],['interface','Interface'],['adapter','Adapter'],['helper','Helper'],['function','Function']].map(([kind,label]) => `<span data-type-icon="${kind}">${typeIcons[kind]} ${label}</span>`).join('')}
    ${[['normal','Normal link'],['added','Added link'],['removed','Removed link'],['moved','Moved'],['missing','Link absent on this side'],['highlighted','Hover highlight']].map(([c,label]) => `<span data-edge-style="${c}"><svg class="arrow-key link ${c}" viewBox="0 0 42 14" aria-hidden="true"><path class="dependency ${c}" d="M1,7 H37 M31,3 L37,7 L31,11"/></svg>${label}</span>`).join('')}
    <span>⚠ Needs you</span><span>✓ Accepted trade-off</span></div>`;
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
  const defs = key => `<defs><marker id="arrow-${key}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8" fill="var(--muted)"/></marker></defs>`;
  function nodeShape(e, w, h) {
    const kind = shapeKind(e);
    return `<rect class="node-shape" width="${w}" height="${h}" rx="${kind === 'component' ? 12 : kind === 'helper' ? h/2 : 0}"/>` + (kind === 'adapter' ? `<path class="adapter-bar" d="M0,0 V${h}"/>` : '');
  }
  function routedEdge(link, route, marker, version) {
    const present = link.versions.includes(version), other = version === state.a ? state.b : state.a;
    const changed = present && JSON.stringify([...(link.kindsByVersion[version] || [])].sort()) !== JSON.stringify([...(link.kindsByVersion[other] || [])].sort());
    const cls = !present ? 'missing' : link.move ? 'moved' : changed ? (version === state.b ? 'added' : 'removed') : 'normal';
    const words = link.text || `${entity(link.from)?.name} ${link.label} ${entity(link.to)?.name}.${present ? '' : ' Absent on this side.'}`;
    const paths = route.sections.map(points => points.map((p,i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' '));
    return `<g class="link ${cls}" data-link="${esc(link.id)}" data-from="${esc(link.from)}" data-to="${esc(link.to)}" data-tip="${esc(words)}" tabindex="0" aria-label="${esc(words)}">${paths.map(path => `<path class="edge-hit" d="${path}"/><path class="dependency ${cls}" d="${path}" marker-end="url(#arrow-${marker})"/>`).join('')}${route.labels.map(p => `<text class="edge-label" x="${p.x+p.w/2}" y="${p.y+p.h/2}" dominant-baseline="central" text-anchor="middle">${esc(link.label)}</text>`).join('')}</g>`;
  }
  function frameMarkup(frames, version, map = false) {
    return frames.map(f => {
      const e = find(version,f.id) || entity(f.id), owner = f.parent?.replace(/^component:/,'') || '';
      const action = map && f.kind === 'component' ? ` data-component="${esc(f.id)}" tabindex="0" role="button"` : '';
      const folded = f.kind === 'component' ? V[version].elements.filter(e => e.component === f.id).reduce((n,e) => n + (V[version].notDescribed[e.id] || 0),V[version].notDescribed[f.id] || 0) : (V[version].notDescribed[f.id] || 0);
      return `<g class="${f.kind}-frame" data-match="${esc(f.id)}" data-owner="${esc(owner)}"${action}><rect x="${f.x}" y="${f.y}" width="${f.w}" height="${f.h}" rx="8"/><text x="${f.x+10}" y="${f.y+18}">${typeIcon(e || {kind:f.kind})} ${esc(e?.name || 'Not described yet')}${map && f.kind === 'component' ? ` · ${countLabel(V[version].elements.filter(e => e.component === f.id && e.kind !== 'module' && e.tier !== 2).length,'class')}` : ''}${folded ? ` · +${folded} not described` : ''}</text></g>`;
    }).join('');
  }
  function renderMap() {
    const diagram = D.layout.map, v = V[state.b];
    $('breadcrumb').innerHTML = state.component ? `<button data-system>System</button><span>›</span><strong>${esc(find(state.b,state.component)?.name)}</strong>` : '<strong>System</strong><span class="muted">Click a component frame to see its classes</span>';
    $('map-range').textContent = `Latest · ${state.b} · compared with ${state.a}`;
    if (state.component) {renderClasses();return;}
    if (!state.everything) {
      $('map-diagram').innerHTML = `<div class="component-overview">${v.components.map(c => {
        const elements = v.elements.filter(e => e.component === c.id);
        const folded = elements.reduce((n,e) => n + (v.notDescribed[e.id] || 0),v.notDescribed[c.id] || 0);
        return `<button class="card component-frame" data-component="${esc(c.id)}"><strong>▣ ${esc(c.name)}</strong><p>${esc(c.role)}</p><p>${countLabel(elements.filter(e => e.kind !== 'module' && e.tier !== 2).length,'class')}</p>${folded ? `<p>+${folded} not described</p>` : ''}</button>`;
      }).join('')}</div>`;
      return;
    }
    const shown = v.elements.filter(e => diagram.nodes[e.id]);
    const ids = new Set(shown.map(e => e.id));
    const frames = diagram.frames.filter(f => f.kind === 'component' ? v.components.some(c => c.id === f.id) : v.elements.some(e => e.id === f.id) || shown.some(e => {
      for (let p = diagram.nodes[e.id].parent; p; p = diagram.frames.find(f => (f.kind === 'component' ? 'component:'+f.id : f.id) === p)?.parent) if (p === f.id) return true;
      return false;
    }));
    const endpoints = new Set([...ids,...frames.flatMap(f => [f.id,f.moduleId].filter(Boolean))]);
    const paths = diagram.links.filter(l => endpoints.has(l.from) && endpoints.has(l.to) && l.versions.includes(state.b)).map(l => routedEdge(l,diagram.edges[l.id],'system',state.b)).join('');
    $('map-diagram').innerHTML = `<svg viewBox="0 0 ${diagram.width} ${diagram.height}" role="group" aria-label="Component map">${defs('system')}${frameMarkup(frames,state.b,true)}${paths}${shown.map(e => {
      const p = diagram.nodes[e.id];
      return `<g class="node kind-${shapeKind(e)} ${change(e.id)}" data-match="${esc(e.id)}" data-owner="${esc(e.component)}" data-component="${esc(e.component || '')}" tabindex="0" role="button" transform="translate(${p.x},${p.y})" aria-label="${esc(e.name)}. Open component classes.">${nodeShape(e,p.w,p.h)}<text class="kind-label" x="12" y="18">${esc(typeLabel(e))}</text><text class="node-name" x="12" y="42">${typeIcon(e)} ${esc(e.name)}</text><text class="node-role" x="12" y="64">${esc(e.role)}</text>${change(e.id) ? `<text class="node-summary" x="12" y="86">${esc(change(e.id))} since ${state.a}</text>` : ''}${e.members.length ? `<text class="node-summary" x="12" y="${change(e.id) ? 108 : 86}">▸ ${countLabel(e.members.length,'Member')}</text>` : ''}<text class="status-icon" x="${p.w-22}" y="18">${overallStatus(e.id)}</text></g>`;
    }).join('')}</svg>`;
  }
  function renderClasses() {
    const diagram = D.layout.map, component = diagram.frames.find(f => f.kind === 'component' && f.id === state.component);
    if (!component) { $('map-diagram').innerHTML = '<p class="card">No described elements in this component.</p>'; return; }
    const els = V[state.b].elements.filter(e => e.component === state.component && diagram.nodes[e.id]);
    const ids = new Set(els.map(e => e.id));
    const frames = diagram.frames.filter(f => f.component === state.component && (f.kind === 'component' || V[state.b].elements.some(e => e.id === f.id) || els.some(e => {
      for (let p = diagram.nodes[e.id].parent; p; p = diagram.frames.find(f => (f.kind === 'component' ? 'component:'+f.id : f.id) === p)?.parent) if (p === f.id) return true;
      return false;
    })));
    const endpoints = new Set([...ids,...frames.flatMap(f => [f.id,f.moduleId].filter(Boolean))]);
    const links = diagram.links.filter(l => l.versions.includes(state.b));
    const paths = links.filter(l => endpoints.has(l.from) && endpoints.has(l.to)).map(l => routedEdge(l,diagram.edges[l.id],'classes',state.b)).join('');
    const external = links.filter(l => ids.has(l.from) !== ids.has(l.to) && find(state.b,l.from) && find(state.b,l.to));
    $('map-diagram').innerHTML = `<div class="class-canvas" style="width:${component.w}px;height:${component.h}px"><svg viewBox="${component.x} ${component.y} ${component.w} ${component.h}" aria-label="Element dependencies">${defs('classes')}${frameMarkup(frames,state.b)}${paths}</svg>${els.map(e => {
      const p = diagram.nodes[e.id], helpers = new Map();
      for (const version of [state.a,state.b]) for (const h of V[version].elements) if (h.tier === 2 && h.owner === e.id) helpers.set(h.id,h);
      return `<article class="card element-card kind-${shapeKind(e)} ${change(e.id)}" data-match="${esc(e.id)}" data-owner="${esc(p.parent?.replace(/^component:/,'') || '')}" style="left:${p.x-component.x}px;top:${p.y-component.y}px;width:${p.w}px"><span class="card-status">${overallStatus(e.id)}</span><p class="kind-label">${esc(typeLabel(e))}</p><button class="element-title" data-element="${esc(e.id)}">${typeIcon(e)} ${esc(e.name)}</button><p class="card-role">${esc(e.role)}</p>${change(e.id) ? `<p class="change-caption">${change(e.id)} since ${state.a}</p>` : ''}${e.members.length ? `<details><summary>${countLabel(e.members.length,'Member')}</summary><ul>${e.members.map(m => `<li><code>${esc(m.name)} ${esc(m.signature)}</code></li>`).join('')}</ul></details>` : ''}${helpers.size ? `<details class="helpers"><summary>${countLabel(helpers.size,'helper / data item')}</summary><div class="helper-list">${[...helpers.values()].map(h => `<button class="kind-helper ${change(h.id)}" data-element="${esc(h.id)}" data-match="${esc(h.id)}" data-owner="${esc(e.id)}">${typeIcon(h)} ${esc(h.name)}${find(state.b,h.id)?.owner !== e.id ? ' · moved away ⇢' : ''} ${overallStatus(h.id)}</button>`).join('')}</div></details>` : ''}</article>`;
    }).join('')}</div><div class="external-links">Connections to other components: ${external.map(l => {
      const from = find(state.b,l.from), to = find(state.b,l.to), component = ids.has(l.from) ? to.component : from.component;
      return `<button data-component="${esc(component)}">${esc(from.name)} → ${esc(to.name)}</button>`;
    }).join('') || 'None.'}</div>`;
  }
  function memberLines(id, entries = pair().entries) {
    const lines = entries.filter(e => e.element === id && e.member && !e.fact.type.startsWith('edge-'));
    return `<pre class="member-diff">${lines.map(e => `<span class="${e.fact.type === 'element-added' ? 'added' : e.fact.type === 'element-removed' ? 'removed' : 'changed'}">${esc(e.text)}</span>`).join('\n') || 'No methods or fields changed.'}</pre>`;
  }
  function openElement(id) {
    const e = entity(id);
    if (!e) return;
    state.returnFocus = document.activeElement;
    const entries = pair().entries.filter(f => f.element === id);
    const stories = pair().cards.filter(c => c.entries.some(f => f.element === id) || c.seeds.includes(id));
    const dialog = $('class-popup');
    dialog.innerHTML = `<button class="close" data-close aria-label="Close class popup">×</button><p class="kind-label">${esc(typeLabel(e))}</p><h2 id="popup-title">${typeIcon(e)} ${esc(e.name)}</h2><p>${esc(e.role)}</p>${entries.length ? `<p class="popup-change">Compared with ${state.a}, at ${state.b}: ${esc(entries.filter(f => !f.member).map(f => f.text).join(' '))}</p>${memberLines(id)}${stories.map(c => `<p><a href="compare.html?a=${state.a}&b=${state.b}#${esc(c.slug)}">Why: ${esc(c.title)}</a></p>`).join('')}` : ''}<details><summary>Methods and fields</summary><ul>${e.members.map(m => `<li><code>${esc(m.kind)} ${esc(m.name)} ${esc(m.signature)}</code></li>`).join('') || '<li>None.</li>'}</ul></details>`;
    dialog.className = `class-popup kind-${shapeKind(e)}`;
    dialog.showModal();
    if (page === 'map') history.replaceState(null,'',`#${encodeURIComponent(id)}`);
  }
  function neighborhoodDiagram(card) {
    const {nodes:positions,frames,width,height,edges:routes,links} = card.diagram;
    const shown = card.shown.map(entity).filter(e => e && positions[e.id]);
    const scoped = new Set(card.entries.map(e => e.element));
    return `<p class="diagram-hint small">Scroll sideways to see both pictures.</p><div class="before-after">${[state.a,state.b].map((version,side) => {
      const marker = card.slug+'-'+side;
      const edges = links.map(l => routedEdge(l,routes[l.id],marker,version)).join('');
      return `<section><h4>${side ? 'After' : 'Before'} · ${version}</h4><div class="mini-scroll"><svg style="width:${width}px;min-width:${width}px" viewBox="0 0 ${width} ${height}" role="group" aria-label="${side ? 'After' : 'Before'} neighborhood at ${version}">${defs(marker)}${frameMarkup(frames,version)}${edges}${shown.map(e => {
        const current = find(version,e.id), p = positions[e.id], display = current || e;
        const cls = !current ? (side && change(e.id) === 'removed' ? 'removed' : 'absent') : scoped.has(e.id) ? change(e.id) : '';
        const owner = current?.tier === 2 ? current.owner : p.parent?.replace(/^component:/,'');
        return `<g class="node kind-${shapeKind(display)} ${cls}" data-match="${esc(e.id)}" data-owner="${esc(owner)}" transform="translate(${p.x},${p.y})" tabindex="0" ${current ? `data-element="${esc(e.id)}" role="button"` : ''} aria-label="${esc(e.name)}${current ? '' : ', not present'}">${nodeShape(display,p.w,p.h)}<text class="kind-label" x="12" y="16">${!current ? 'not present' : esc(typeLabel(display))}</text><text class="mini-name" x="12" y="38">${typeIcon(display)} ${esc(current?.name || e.name)}</text><text class="node-role" x="12" y="61">${esc(display.role)}</text><text class="status-icon" x="${p.w-22}" y="16">${current && scoped.has(e.id) ? statusIcon(card) : ''}</text></g>`;
      }).join('')}</svg></div></section>`;
    }).join('')}</div>`;
  }
  function storyCard(card) {
    const status = {approved:card.tradeoff ? '✓ Accepted trade-off' : '✓ Approved','needs-you':'⚠ Needs you','waiting-for-reason':'Waiting for a reason'}[card.status] || card.status || 'Status not specified';
    return `<article class="card story ${card.unexplained ? 'unexplained' : ''}" id="${esc(card.slug)}"><div class="story-heading"><h2><a href="#${esc(card.slug)}">${esc(card.title || 'Title not specified')}</a></h2><span class="story-status">${esc(status)}</span></div><p class="story-prose">${esc(card.prose || 'Not described yet.')}</p>${neighborhoodDiagram(card)}${card.tradeoff ? `<p class="tradeoff"><b>Trade-off:</b> ${esc(card.tradeoff)}</p>` : ''}<details class="finding exact-changes"><summary>Exact changes</summary><div class="body"><ul>${card.entries.map(e => `<li class="${e.text.startsWith('+') ? 'added' : e.text.startsWith('-') ? 'removed' : 'changed'}">${esc(e.text)}</li>`).join('')}</ul></div></details></article>`;
  }
  function renderCompare() {
    const cards = pair().cards, unexplained = cards.filter(c => c.unexplained).length;
    $('diff-headline').textContent = `${countLabel(cards.length-unexplained,'explained change')} and ${countLabel(unexplained,'unexplained change')} from ${state.a} to ${state.b}.`;
    if (pair().notDescribedUnexplained) $('diff-headline').textContent += ` ${pair().notDescribedUnexplained} unexplained facts in not described elements.`;
    $('delta-list').innerHTML = cards.map(storyCard).join('') || '<p class="card">There are no computed changes in this range.</p>';
    $('agreement-diff').innerHTML = pair().mapDiff ? `<details class="card agreement-diff"><summary>What we agreed changed</summary><pre>${esc(pair().mapDiff)}</pre></details>` : '';
    renderProgress();
  }
  function highlight(event) {
    const target = event.target.closest('[data-match], [data-link]'), region = target?.closest('.before-after, .class-canvas');
    if (!region) return;
    const id = target.dataset.match;
    const parents = new Set();
    if (id) for (const e of region.querySelectorAll('[data-match]')) if (e.dataset.match === id && e.dataset.owner) parents.add(e.dataset.owner);
    region.classList.add('highlighting');
    for (const e of region.querySelectorAll('[data-match], [data-link]')) {
      e.classList.toggle('highlighted', id ? e.dataset.match === id || parents.has(e.dataset.match) || e.dataset.from === id || e.dataset.to === id : e.dataset.link === target.dataset.link);
    }
    let tip = target.dataset.tip;
    if (id) {
      const e = entity(id), entries = pair().entries.filter(f => f.element === id);
      tip = `<b>${esc(e?.name)}</b><br>${esc(entries.filter(f => !f.member).map(f => f.text).join(' ') || (entries.length ? 'Members changed in this range.' : 'Unchanged in this range.'))}`;
      if (entries.some(f => f.fact.id && f.fact.id !== id)) tip += memberLines(id);
    } else tip = esc(tip);
    const rect = target.getBoundingClientRect();
    window.designmapTip?.show(event.type === 'focusin' ? {clientX:rect.right,clientY:rect.top} : event,tip);
  }
  function clearHighlight(event) {
    const region = event.target.closest('.before-after, .class-canvas');
    if (!region || event.relatedTarget?.closest('[data-match], [data-link]')?.closest('.before-after, .class-canvas') === region) return;
    region.classList.remove('highlighting');
    region.querySelectorAll('.highlighted').forEach(e => e.classList.remove('highlighted'));
    window.designmapTip?.hide();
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
  document.addEventListener('keydown',event => {
    if (['Enter',' '].includes(event.key) && event.target.matches('g[data-component], g[data-element]')) {event.preventDefault(); event.target.dispatchEvent(new MouseEvent('click',{bubbles:true}));}
  });
  for (const type of ['mouseover','mousemove','focusin']) document.addEventListener(type,highlight);
  for (const type of ['mouseout','focusout']) document.addEventListener(type,clearHighlight);
  $('class-popup').addEventListener('cancel',event => {event.preventDefault(); closePopup();});
  function openHash() {
    const id = decodeURIComponent(location.hash.slice(1));
    if (page === 'map' && entity(id)) {state.component = entity(id).component; renderMap(); openElement(id);}
    else if (id && $(id)) $(id).scrollIntoView({block:'start'});
  }
  if (page === 'compare') {
    const params = new URLSearchParams(location.search);
    if (V[params.get('a')]) state.a = params.get('a');
    if (V[params.get('b')]) state.b = params.get('b');
    for (const [id,version] of [['version-a',state.a],['version-b',state.b]]) {
      $(id).innerHTML = D.order.map(v => `<option>${v}</option>`).join(''); $(id).value = version;
      $(id).addEventListener('change',() => {state.a = $('version-a').value; state.b = $('version-b').value; history.replaceState(null,'',`?a=${state.a}&b=${state.b}${location.hash}`); renderCompare(); openHash();});
    }
    $('compare-legend').innerHTML = legend(); renderCompare();
  } else {
    $('system-intro').textContent = D.intro;
    $('map-legend').innerHTML = legend(); renderMap();
    $('show-everything').addEventListener('click',() => {state.everything = !state.everything; state.component = null; $('show-everything').setAttribute('aria-pressed',String(state.everything)); renderMap();});
    const missing = V[D.latest].elements.filter(e => !e.tier || !find(D.latest,e.component) || (e.tier === 2 && (!find(D.latest,e.owner) || find(D.latest,e.owner).tier !== 1)));
    $('undescribed').innerHTML = (V[D.latest].notDescribed.system ? `<p>+${V[D.latest].notDescribed.system} not described (outside described frames)</p>` : '') + (missing.length ? `<section class="card"><h2>Not grouped yet</h2>${missing.map(e => `<p><button data-element="${esc(e.id)}">${typeIcon(e)} ${esc(e.name)}</button> · ${esc(e.role)}</p>`).join('')}</section>` : '');
  }
  $('proposal-banner').hidden = !D.proposal;
  renderProgress(); openHash(); window.addEventListener('hashchange',openHash);
})();
