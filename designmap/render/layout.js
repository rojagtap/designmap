/* Shared offline layout: Node persists it; pages reuse the exact same geometry. */
(function (root) {
  'use strict';
  const options = direction => ({'elk.algorithm':'layered', 'elk.direction':direction,
    'elk.edgeRouting':'ORTHOGONAL', 'elk.hierarchyHandling':'INCLUDE_CHILDREN',
    'elk.spacing.nodeNode':'18', 'elk.layered.spacing.nodeNodeBetweenLayers':'32',
    'elk.spacing.edgeNode':'12', 'elk.spacing.edgeLabel':'2',
    'elk.padding':'[top=32,left=14,bottom=14,right=14]'});
  const shapeKind = e => e.kind === 'module' ? 'module' : e.tier === 2 ? 'helper' : e.kind;
  function size(elements, id, compact) {
    const versions = elements.filter(e => e.id === id);
    const w = Math.max(150,...versions.map(e => Math.max(e.name.length*8+(shapeKind(e) === 'helper' ? 84 : 50),e.role.length*6+28)));
    const members = versions.some(e => e.members.length);
    const helpers = elements.some(e => e.tier === 2 && versions.some(v => v.id === e.owner));
    return {width:w, height:compact ? 80 : 112+(members ? 24 : 0)+(helpers ? 24 : 0)};
  }
  function mergeLinks(links) {
    const merged = new Map();
    for (const l of links) {
      const id = l.from+'|'+l.to;
      if (!merged.has(id)) merged.set(id,{id,from:l.from,to:l.to,kinds:[],versions:[],kindsByVersion:{}});
      const m = merged.get(id), kind = l.label.replaceAll('-',' ');
      if (!m.kinds.includes(kind)) m.kinds.push(kind);
      for (const v of l.versions) {
        if (!m.versions.includes(v)) m.versions.push(v);
        const kinds = m.kindsByVersion[v] ||= [];
        if (!kinds.includes(kind)) kinds.push(kind);
      }
      if (l.move) m.move = true;
      if (l.text) m.text = l.text;
    }
    return [...merged.values()].sort((a,b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0)
      .map(l => ({...l,label:l.kinds.sort().join(', '),versions:l.versions.sort(),
        kindsByVersion:Object.fromEntries(Object.keys(l.kindsByVersion).sort().map(v => [v,l.kindsByVersion[v].sort()]))}));
  }
  function input(data, versions, ids, links, compact, direction) {
    const all = versions.flatMap(v => data.versions[v].elements);
    const elements = new Map(all.map(e => [e.id,e]));
    const components = new Map(versions.flatMap(v => data.versions[v].components).map(c => [c.id,c]));
    const frames = new Map(), nodes = new Map(), parents = {};
    function moduleFor(e) {
      const seen = new Set([e.id]);
      let owner = e.owner || e.parent;
      while (owner && !seen.has(owner)) {
        seen.add(owner);
        const parent = elements.get(owner);
        if (!parent || parent.component !== e.component) return null;
        if (parent.kind === 'module') return parent;
        owner = parent.owner || parent.parent;
      }
      return null;
    }
    function componentFrame(id) {
      if (!id || !components.has(id)) return null;
      const key = 'component:'+id;
      if (!frames.has(key)) frames.set(key,{id:key,entity:id,kind:'component',children:[],layoutOptions:options(direction)});
      return frames.get(key);
    }
    function moduleFrame(e) {
      if (frames.has(e.id)) return frames.get(e.id);
      const f = {id:e.id,entity:e.id,kind:'module',children:[],layoutOptions:options(direction)};
      frames.set(e.id,f);
      const parent = moduleFor(e), outer = parent ? moduleFrame(parent) : componentFrame(e.component);
      if (outer) {outer.children.push(f);parents[f.id]=outer.id;}
      return f;
    }
    if (!compact) {
      for (const id of components.keys()) if (versions.some(v => data.versions[v].notDescribed[id])) {
        const frame = componentFrame(id);
        frame.width = Math.max(220,components.get(id).name.length*8+160); frame.height = 64;
      }
      for (const e of elements.values()) if (e.kind === 'module' &&
          (versions.some(v => data.versions[v].notDescribed[e.id]) ||
           versions.some(v => data.versions[v].elements.some(n => n.id === e.id) &&
             !data.versions[v].elements.some(n => n.kind !== 'module' && n.component === e.component)))) {
        const frame = moduleFrame(e);
        frame.width = Math.max(220,e.name.length*8+160); frame.height = 64;
      }
    }
    for (const e of elements.values()) {
      if (!ids.has(e.id) || e.kind === 'module') continue;
      const n = {id:e.id,...size(all,e.id,compact)};
      nodes.set(e.id,n);
      const module = moduleFor(e), parent = module ? moduleFrame(module) : componentFrame(e.component);
      if (parent) {parent.children.push(n);parents[n.id]=parent.id;}
    }
    const aliases = {};
    for (const outer of [...frames.values()].filter(f => f.kind === 'component')) {
      const inner = outer.children.length === 1 ? outer.children[0] : null;
      if (!inner || inner.kind !== 'module' || elements.get(inner.entity)?.name !== components.get(outer.entity)?.name) continue;
      outer.children = inner.children;
      if (!inner.children.length) {outer.width = inner.width; outer.height = inner.height;}
      outer.moduleId = inner.entity;
      for (const child of inner.children) parents[child.id] = outer.id;
      delete parents[inner.id];
      frames.delete(inner.id);
      aliases[inner.id] = outer.id;
    }
    const present = new Set([...nodes.keys(),...frames.keys(),...Object.keys(aliases)]);
    const merged = mergeLinks(links).filter(l => present.has(l.from) && present.has(l.to));
    const edges = merged.map(l => ({id:l.id,sources:[aliases[l.from] || l.from],targets:[aliases[l.to] || l.to],
      labels:[{id:l.id+':label',text:l.label,width:l.label.length*7+8,height:18,
        layoutOptions:{'elk.edgeLabels.placement':'CENTER','elk.edgeLabels.inline':'true'}}]}));
    return {graph:{id:'root',layoutOptions:options(direction),
      children:[...frames.values(),...nodes.values()].filter(n => !parents[n.id]),edges},
      links:merged,elements,components,parents,aliases};
  }
  async function run(elk, source) {
    const graph = await elk.layout(source.graph), nodes = {}, frames = [], edges = {}, offsets = {root:{x:0,y:0}};
    function flatten(g, x=0, y=0) {
      for (const n of g.children || []) {
        const p = {x:x+n.x,y:y+n.y,w:n.width,h:n.height};
        offsets[n.id] = p;
        if (n.children) {
          frames.push({...p,id:n.entity,kind:n.kind,moduleId:n.moduleId,parent:source.parents[n.id],component:n.kind === 'component' ? n.entity : source.elements.get(n.entity)?.component});
          flatten(n,p.x,p.y);
        } else nodes[n.id] = {...p,parent:source.parents[n.id]};
      }
    }
    flatten(graph);
    function routes(g) {
      for (const e of g.edges || []) {
        const offset = offsets[e.container || g.id];
        edges[e.id] = {
          sections:(e.sections || []).map(s => [s.startPoint,...(s.bendPoints || []),s.endPoint].map(p => ({x:p.x+offset.x,y:p.y+offset.y}))),
          labels:(e.labels || []).map(l => ({x:l.x+offset.x,y:l.y+offset.y,w:l.width,h:l.height}))};
      }
      for (const n of g.children || []) routes(n);
    }
    routes(graph);
    const boxes = {...nodes,...Object.fromEntries(frames.map(f => [f.kind === 'component' ? 'component:'+f.id : f.id,f]))};
    const original = Object.fromEntries(Object.entries(boxes).map(([id,p]) => [id,{...p}]));
    function inside(id, parent) {
      for (let p = source.parents[id]; p; p = source.parents[p]) if (p === parent) return true;
      return false;
    }
    // Pins are literal overrides. Move compound descendants first, then leaf pins.
    for (const [id,p] of Object.entries(boxes).filter(([,p]) => p.kind)) {
      const entity = p.kind === 'component' ? source.components.get(p.id) : source.elements.get(id);
      if (!entity?.layoutOverride) continue;
      const dx = entity.layoutOverride.x-p.x, dy = entity.layoutOverride.y-p.y;
      p.x += dx;p.y += dy;
      for (const [child,c] of Object.entries(boxes)) if (inside(child,id)) {c.x += dx;c.y += dy;}
    }
    for (const [id,p] of Object.entries(nodes)) {
      const pin = source.elements.get(id)?.layoutOverride;
      if (pin) {p.x=pin.x;p.y=pin.y;}
    }
    for (const link of source.links) {
      const shift = id => {id = source.aliases[id] || id;return {x:boxes[id].x-original[id].x,y:boxes[id].y-original[id].y};};
      const a = shift(link.from), b = shift(link.to), route = edges[link.id];
      if (!a.x && !a.y && !b.x && !b.y) continue;
      if (a.x === b.x && a.y === b.y) {
        for (const points of route.sections) for (const p of points) {p.x += a.x;p.y += a.y;}
        for (const p of route.labels) {p.x += a.x;p.y += a.y;}
      } else {
        const first = route.sections[0], last = route.sections.at(-1);
        const vertical = Math.abs(first[1].x-first[0].x)<0.01;
        const endVertical = Math.abs(last.at(-2).x-last.at(-1).x)<0.01;
        first[0].x += a.x;first[0].y += a.y;
        last.at(-1).x += b.x;last.at(-1).y += b.y;
        if (first === last && first.length === 2) first.splice(1,0,vertical ? {x:first[0].x,y:first[1].y} : {x:first[1].x,y:first[0].y});
        else {
          if (vertical) first[1].x += a.x; else first[1].y += a.y;
          if (endVertical) last.at(-2).x += b.x; else last.at(-2).y += b.y;
        }
      }
    }
    return {nodes,frames,edges,links:source.links,
      width:Math.max(graph.width,...Object.values(boxes).map(n => n.x+n.w+14)),
      height:Math.max(graph.height,...Object.values(boxes).map(n => n.y+n.h+14))};
  }
  async function story(elk, data, a, b, card) {
    const ids = new Set(card.shown), links = [...card.links];
    for (const entry of card.entries.filter(e => e.fact.type === 'note-changed' && e.fact.field === 'owner')) {
      const old = data.versions[a].elements.find(e => e.id === entry.element)?.owner;
      const next = data.versions[b].elements.find(e => e.id === entry.element)?.owner;
      if (old !== next && ids.has(old) && ids.has(next)) links.push({from:old,to:next,label:'moved',versions:[b],move:true,text:entry.text});
    }
    const candidates = [];
    for (const direction of ['DOWN','RIGHT']) {
      const diagram = await run(elk,input(data,[a,b],ids,links,true,direction));
      candidates.push({...diagram,direction});
    }
    const chosen = candidates.sort((a,b) => Math.max(a.width,a.height)-Math.max(b.width,b.height))[0];
    chosen.candidates = candidates.map(d => ({direction:d.direction,width:d.width,height:d.height}));
    return chosen;
  }
  async function map(elk, data) {
    const versions = data.order, ids = new Set(versions.flatMap(v => data.versions[v].elements.map(e => e.id)));
    const links = Object.values(data.pairs).flatMap(p => p.links);
    const source = input(data,versions,ids,links,false,'DOWN');
    const key = JSON.stringify({versions,graph:source.graph,
      pins:[...source.elements.values(),...source.components.values()].map(e => [e.id,e.layoutOverride])});
    const diagram = data.layout.key === key && data.layout.map ? data.layout.map : await run(elk,source);
    data.layout = {key,map:diagram,
      elements:{...diagram.nodes,...Object.fromEntries(diagram.frames.filter(f => f.kind === 'module' || f.moduleId).map(f => [f.moduleId || f.id,f]))},
      components:Object.fromEntries(diagram.frames.filter(f => f.kind === 'component').map(f => [f.id,f]))};
    for (const v of Object.values(data.versions)) for (const e of [...v.elements,...v.components]) {
      const p = (e.kind === 'component' ? data.layout.components : data.layout.elements)[e.id];
      if (p) {e.x = p.x;e.y = p.y;}
    }
    return {mode:'elk-union',snapshotSet:[...versions]};
  }
  async function prepare(data, Elk) {
    const elk = new Elk({workerFactory:undefined});
    data.mapLayout = await map(elk,data);
    for (const [key,pair] of Object.entries(data.pairs)) {
      const [a,b] = key.split(':');
      for (const card of pair.cards) if (!card.diagram) card.diagram = await story(elk,data,a,b,card);
    }
    return data;
  }
  const api = {prepare,story,map,mergeLinks,shapeKind};
  if (typeof module !== 'undefined') module.exports = api;
  else root.DesignLayout = api;
})(typeof window !== 'undefined' ? window : globalThis);
