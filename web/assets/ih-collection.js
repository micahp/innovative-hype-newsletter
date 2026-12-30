/* Innovative Hype collection renderer.
 *
 * Every public section page is a thin shell: <main data-sections="watch"> and
 * this script. It reads /collection.json (APPROVED items only, written by
 * scripts/build_collection.py) and renders the items for its sections.
 *
 * Everything from the data is inserted with textContent or validated URLs,
 * never innerHTML: post text is third-party content.
 */
(function () {
  'use strict';

  // ---------- theme toggle (same storage key as index.html)
  function initTheme() {
    var btn = document.getElementById('modeToggle');
    if (!btn) return;
    btn.addEventListener('click', function () {
      var next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('ih-theme', next); } catch (e) {}
    });
  }

  // ---------- tiny DOM helpers
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function httpsOnly(url) {
    return typeof url === 'string' && /^https:\/\/[^\s]+$/.test(url) ? url : null;
  }
  function link(url, text) {
    var safe = httpsOnly(url);
    if (!safe) return null;
    var a = el('a', null, text);
    a.href = safe;
    a.target = '_blank';
    a.rel = 'noopener';
    return a;
  }
  function fmtDate(s) {
    if (!s) return '';
    var d = new Date(s);
    if (isNaN(d)) return '';
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  }
  function anchorId(id) { return id.replace(/:/g, '-'); }

  var KIND_LABEL = { post: 'Posted', repost: 'Reposted', reply: 'Replied', quote: 'Quoted' };

  // ---------- embeds
  var needs = { x: false, instagram: false };

  function embedNode(item) {
    var e = item.embed;
    if (!e || !e.provider) return null;
    var wrap = el('div', 'embed');
    if (e.provider === 'youtube' && /^[A-Za-z0-9_-]{11}$/.test(e.id)) {
      // Click-to-load: no YouTube request until the reader asks for the video.
      var b = el('button', 'yt');
      b.type = 'button';
      b.setAttribute('aria-label', 'Play video' + (item.title ? ': ' + item.title : ''));
      b.style.backgroundImage = 'url(https://i.ytimg.com/vi/' + e.id + '/hqdefault.jpg)';
      b.addEventListener('click', function () {
        var f = document.createElement('iframe');
        f.src = 'https://www.youtube-nocookie.com/embed/' + e.id + '?autoplay=1';
        f.allow = 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture';
        f.allowFullscreen = true;
        f.title = item.title || 'YouTube video';
        var box = el('div', 'yt');
        box.appendChild(f);
        b.replaceWith(box);
      }, { once: true });
      wrap.appendChild(b);
      return wrap;
    }
    if (e.provider === 'x' && /^\d+$/.test(e.id)) {
      needs.x = true;
      var bq = el('blockquote', 'twitter-tweet');
      bq.setAttribute('data-dnt', 'true');
      if (document.documentElement.dataset.theme === 'dark') bq.setAttribute('data-theme', 'dark');
      // The post's text stays inside the blockquote, which is what readers
      // see if X's script is blocked or the post has since been deleted.
      if (item.text) bq.appendChild(el('p', 'item-text', item.text));
      var a = el('a', null, 'View the post on X');
      a.href = 'https://twitter.com/x/status/' + e.id;
      bq.appendChild(a);
      wrap.appendChild(bq);
      return wrap;
    }
    if (e.provider === 'instagram' && httpsOnly(e.url)) {
      needs.instagram = true;
      var ig = el('blockquote', 'instagram-media');
      ig.setAttribute('data-instgrm-permalink', e.url);
      ig.setAttribute('data-instgrm-version', '14');
      var ia = el('a', null, 'View this post on Instagram');
      ia.href = e.url;
      ig.appendChild(ia);
      wrap.appendChild(ig);
      return wrap;
    }
    return null;
  }

  // ---------- cards
  function postCard(item) {
    var card = el('article', 'item');
    card.id = anchorId(item.id);
    var meta = el('div', 'item-meta');
    meta.appendChild(el('span', 'label', KIND_LABEL[item.kind] || 'Posted'));
    if (item.kind === 'repost' && item.reposted_from) meta.appendChild(el('span', null, 'from @' + item.reposted_from));
    meta.appendChild(el('span', null, fmtDate(item.date)));
    card.appendChild(meta);
    if (item.commentary) card.appendChild(el('p', 'item-commentary', item.commentary));
    var embed = embedNode(item);
    if (embed) {
      card.appendChild(embed);
    } else {
      card.appendChild(el('p', 'item-text', item.text));
      if (item.media && item.media.length) {
        var strip = el('div', 'media-strip');
        item.media.forEach(function (m) {
          var src = httpsOnly(m.url);
          if (!src) return;
          var img = document.createElement('img');
          img.loading = 'lazy';
          img.alt = '';
          img.src = src;
          strip.appendChild(img);
        });
        card.appendChild(strip);
      }
    }
    var links = el('div', 'item-links');
    var x = link(item.permalink, 'Open on X');
    if (x) links.appendChild(x);
    (item.urls || []).forEach(function (u) {
      var a = link(u, u.replace(/^https:\/\/(www\.)?/, '').slice(0, 48));
      if (a) links.appendChild(a);
    });
    card.appendChild(links);
    return card;
  }

  function entryCard(item) {
    var card = el('article', 'item');
    card.id = anchorId(item.id);
    var meta = el('div', 'item-meta');
    meta.appendChild(el('span', 'label', item.kind));
    if (item.year) meta.appendChild(el('span', null, item.year));
    card.appendChild(meta);
    card.appendChild(el('h3', 'item-title', item.title));
    if (item.commentary) card.appendChild(el('p', 'item-commentary', item.commentary));
    if (item.why) card.appendChild(el('p', 'item-why', item.why));
    var embed = embedNode(item);
    if (embed) card.appendChild(embed);

    var facts = [
      ['Published', item.publication_date],
      ['Source', item.source_name]
    ].filter(function (f) { return f[1]; });
    if (facts.length) {
      var dl = el('dl', 'facts');
      facts.forEach(function (f) { dl.appendChild(el('dt', null, f[0])); dl.appendChild(el('dd', null, f[1])); });
      card.appendChild(dl);
    }
    if (item.notes) card.appendChild(el('p', 'item-why', item.notes));

    var links = el('div', 'item-links');
    [['Original source', item.source_url], ['High-resolution viewer', item.viewer_url],
     ['Transcription', item.transcription_url]].forEach(function (p) {
      var a = link(p[1], p[0]);
      if (a) links.appendChild(a);
    });
    (item.links || []).forEach(function (l) {
      var a = link(l && l.url, l && l.label);
      if (a) links.appendChild(a);
    });
    if (links.childNodes.length) card.appendChild(links);
    return card;
  }

  // ---------- page renderers
  function renderShelves(root, items) {
    var shelves = {};
    var order = [];
    items.forEach(function (it) {
      var key = it.collection || 'Collection';
      if (!shelves[key]) { shelves[key] = []; order.push(key); }
      shelves[key].push(it);
    });
    order.forEach(function (key) {
      var sec = el('section', 'shelf');
      sec.appendChild(el('h2', 'shelf-title', key));
      var grid = el('div', 'grid');
      shelves[key].forEach(function (it) { grid.appendChild(entryCard(it)); });
      sec.appendChild(grid);
      root.appendChild(sec);
    });
  }

  function renderFeed(root, items) {
    var filters = el('div', 'filters');
    var list = el('div', 'feed-list');
    var current = 'all';
    var PAGE = 30;
    var shown = PAGE;
    var more = el('button', 'nav-pill', 'Show more');
    more.type = 'button';

    function draw() {
      list.textContent = '';
      var pool = items.filter(function (it) { return current === 'all' || it.kind === current; });
      pool.slice(0, shown).forEach(function (it) { list.appendChild(postCard(it)); });
      more.style.display = pool.length > shown ? '' : 'none';
      if (!pool.length) list.appendChild(el('p', 'empty', 'Nothing in this view yet.'));
      flushEmbeds();
    }
    [['all', 'All'], ['post', 'Posts'], ['repost', 'Reposts'], ['reply', 'Replies'], ['quote', 'Quotes']]
      .forEach(function (f) {
        var b = el('button', 'nav-pill' + (f[0] === 'all' ? ' active' : ''), f[1]);
        b.type = 'button';
        b.addEventListener('click', function () {
          current = f[0];
          shown = PAGE;
          filters.querySelectorAll('.nav-pill').forEach(function (x) { x.classList.toggle('active', x === b); });
          draw();
        });
        filters.appendChild(b);
      });
    more.addEventListener('click', function () { shown += PAGE; draw(); });
    root.appendChild(filters);
    root.appendChild(list);
    root.appendChild(more);
    draw();
  }

  function flushEmbeds() {
    if (needs.x) {
      if (window.twttr && window.twttr.widgets) window.twttr.widgets.load();
      else if (!document.getElementById('x-widgets')) {
        var s = document.createElement('script');
        s.id = 'x-widgets';
        s.async = true;
        s.src = 'https://platform.twitter.com/widgets.js';
        document.body.appendChild(s);
      }
    }
    if (needs.instagram) {
      if (window.instgrm && window.instgrm.Embeds) window.instgrm.Embeds.process();
      else if (!document.getElementById('ig-embed')) {
        var g = document.createElement('script');
        g.id = 'ig-embed';
        g.async = true;
        g.src = 'https://www.instagram.com/embed.js';
        document.body.appendChild(g);
      }
    }
  }

  function scrollToHash() {
    if (!location.hash) return;
    var t = document.getElementById(location.hash.slice(1));
    if (t) t.scrollIntoView();
  }

  async function init() {
    initTheme();
    var root = document.querySelector('[data-sections]');
    if (!root) return;
    var sections = root.dataset.sections.split(',');
    var emptyText = root.dataset.empty || 'Nothing here yet.';
    var items = [];
    try {
      var res = await fetch('/collection.json?t=' + Date.now());
      if (!res.ok) throw new Error('HTTP ' + res.status);
      var data = await res.json();
      items = (data.items || []).filter(function (it) { return sections.indexOf(it.section) !== -1; });
    } catch (e) {
      console.error('collection.json failed to load:', e);
      root.appendChild(el('p', 'empty', 'The collection could not be loaded. Try again in a moment.'));
      return;
    }
    if (!items.length) {
      root.appendChild(el('p', 'empty', emptyText));
      return;
    }
    if (sections.length === 1 && sections[0] === 'feed') renderFeed(root, items);
    else { renderShelves(root, items); flushEmbeds(); }
    scrollToHash();
  }

  window.IH = { init: init };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
