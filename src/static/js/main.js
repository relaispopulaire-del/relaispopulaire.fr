/* ==========================================================================
   Relais Populaire Média — scripts du site (aucune dépendance, aucun cookie)
   ========================================================================== */
(function () {
  'use strict';

  var doc = document.documentElement;
  doc.classList.add('js');

  function $(sel, ctx) { return (ctx || document).querySelector(sel); }
  function $$(sel, ctx) { return Array.prototype.slice.call((ctx || document).querySelectorAll(sel)); }

  var store = {
    get: function (k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { window.localStorage.setItem(k, v); } catch (e) { /* stockage indisponible */ } }
  };

  var reduceMotion = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  var isLocalFile = window.location.protocol === 'file:';
  var isPreview = doc.hasAttribute('data-preview');

  /* ------------------------------------------------------------------
     1. Animations : bouton pause / lecture (WCAG 2.2.2)
     ------------------------------------------------------------------ */
  var motionButtons = $$('[data-motion-toggle]');
  function applyMotion(on) {
    doc.setAttribute('data-motion', on ? 'on' : 'off');
    motionButtons.forEach(function (btn) {
      if (!btn.hasAttribute('aria-label')) return; // bouton avec son propre texte (pages d'offres)
      var label = on ? 'Mettre les animations en pause' : 'Relancer les animations';
      btn.setAttribute('aria-label', label);
      btn.setAttribute('title', label);
    });
  }
  var savedMotion = store.get('rpm-motion');
  applyMotion(savedMotion ? savedMotion === 'on' : !reduceMotion.matches);
  motionButtons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var on = doc.getAttribute('data-motion') !== 'on';
      applyMotion(on);
      store.set('rpm-motion', on ? 'on' : 'off');
    });
  });
  function motionOn() { return doc.getAttribute('data-motion') === 'on'; }

  /* ------------------------------------------------------------------
     2. En-tête : fond au défilement
     ------------------------------------------------------------------ */
  var header = $('.site-header');
  function onScrollHeader() {
    if (header) header.classList.toggle('is-scrolled', window.scrollY > 24);
  }
  onScrollHeader();
  window.addEventListener('scroll', onScrollHeader, { passive: true });

  /* ------------------------------------------------------------------
     3. Menu mobile
     ------------------------------------------------------------------ */
  var menuBtn = $('[data-menu-toggle]');
  var menu = $('#mobile-menu');
  if (menuBtn && menu) {
    var setMenu = function (open) {
      menuBtn.setAttribute('aria-expanded', String(open));
      menuBtn.setAttribute('aria-label', open ? 'Fermer le menu' : 'Ouvrir le menu');
      menu.classList.toggle('is-open', open);
      doc.classList.toggle('menu-open', open);
      document.body.classList.toggle('no-scroll', open);
      if ('inert' in menu) menu.inert = !open;
      menu.setAttribute('aria-hidden', String(!open));
    };
    setMenu(false);
    menuBtn.addEventListener('click', function () {
      setMenu(menuBtn.getAttribute('aria-expanded') !== 'true');
    });
    menu.addEventListener('click', function (e) {
      if (e.target.closest('a')) setMenu(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menu.classList.contains('is-open')) {
        setMenu(false);
        menuBtn.focus();
      }
    });
    if (window.matchMedia) {
      var desktop = window.matchMedia('(min-width: 921px)');
      var onDesktop = function (e) { if (e.matches) setMenu(false); };
      if (desktop.addEventListener) desktop.addEventListener('change', onDesktop);
    }
  }

  /* ------------------------------------------------------------------
     4. Vignettes des vidéos : repli élégant si l'image est absente
     ------------------------------------------------------------------ */
  function markFallback(img) {
    var host = img.closest('[data-thumb]');
    if (host) host.classList.add('is-fallback');
  }
  // Vignette absente : on retente avec la version standard de YouTube (hqdefault),
  // puis on affiche une carte-titre aux couleurs du média.
  function retryOrFallback(img) {
    var alt = img.getAttribute('data-fallback');
    if (alt && img.getAttribute('src') !== alt) {
      img.removeAttribute('srcset');
      img.removeAttribute('sizes');
      img.src = alt;
      return;
    }
    markFallback(img);
  }
  $$('img[data-yt-thumb]').forEach(function (img) {
    var check = function () {
      // YouTube renvoie une image grise de 120×90 quand la miniature n'existe pas. Avec « sizes »,
      // naturalWidth donne la largeur affichée et non celle du fichier : on relit donc l'image seule.
      var url = img.currentSrc || img.src;
      if (!img.naturalWidth || url.indexOf('//i.ytimg.com/') < 0) return;
      var probe = new Image();
      probe.onload = function () { if (probe.naturalWidth <= 120) retryOrFallback(img); };
      probe.src = url;
    };
    if (img.complete) {
      if (img.naturalWidth === 0 && img.getAttribute('loading') !== 'lazy') retryOrFallback(img);
      else check();
    }
    img.addEventListener('load', check);
    img.addEventListener('error', function () { retryOrFallback(img); });
  });

  /* Dates relatives : « il y a 2 h », « hier »… (la date reste lisible sans JS) */
  var rtf = window.Intl && Intl.RelativeTimeFormat ? new Intl.RelativeTimeFormat('fr', { numeric: 'auto' }) : null;
  $$('time[data-rel]').forEach(function (el) {
    var t = Date.parse(el.getAttribute('datetime'));
    if (!t) return;
    var mins = Math.round((Date.now() - t) / 60000);
    if (mins < 0) return;
    var label = null;
    if (mins < 60) label = mins < 2 ? 'À l’instant' : 'Il y a ' + mins + ' min';
    else if (mins < 24 * 60) label = 'Il y a ' + Math.round(mins / 60) + ' h';
    else if (rtf && mins < 7 * 24 * 60) {
      label = rtf.format(-Math.round(mins / 1440), 'day');
      label = label.charAt(0).toUpperCase() + label.slice(1);
    }
    if (label) el.textContent = label;
    if (mins < 48 * 60) el.classList.add('is-new');
  });

  /* ------------------------------------------------------------------
     5. Partage (WhatsApp en priorité, partage natif sur mobile)
     ------------------------------------------------------------------ */
  function whatsappUrl(text, url) {
    return 'https://wa.me/?text=' + encodeURIComponent(text + '\n' + url);
  }
  function facebookUrl(url) {
    return 'https://www.facebook.com/sharer/sharer.php?u=' + encodeURIComponent(url);
  }
  function flash(btn) {
    btn.classList.add('is-copied');
    window.setTimeout(function () { btn.classList.remove('is-copied'); }, 2200);
  }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-share]');
    if (!btn || isPreview) return;
    var url = btn.getAttribute('data-share-url') || window.location.href;
    var title = btn.getAttribute('data-share-title') || document.title;
    var text = title + ' — Relais Populaire';
    var mode = btn.getAttribute('data-share');
    e.preventDefault();
    if (mode === 'facebook') {
      window.open(facebookUrl(url), '_blank', 'noopener');
      return;
    }
    if (mode === 'native') {
      // Sur téléphone : Instagram, TikTok, Messenger, SMS… via le menu de partage du système
      if (navigator.share) {
        navigator.share({ title: title, text: text, url: url }).catch(function () { /* annulé */ });
        return;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { flash(btn); }, function () {
          window.open(url, '_blank', 'noopener');
        });
        return;
      }
      window.open(url, '_blank', 'noopener');
      return;
    }
    window.open(whatsappUrl(text, url), '_blank', 'noopener');
  });

  /* ------------------------------------------------------------------
     6. Lecteur vidéo (YouTube sans cookies, chargé uniquement au clic)
     ------------------------------------------------------------------ */
  var dialog = $('#player');
  var frame = dialog ? $('.player__frame', dialog) : null;
  var lastTrigger = null;

  function youtubeUrl(id, isShort) {
    return (isShort ? 'https://www.youtube.com/shorts/' : 'https://www.youtube.com/watch?v=') + id;
  }

  function openPlayer(id, title, isShort, trigger) {
    if (!dialog || !frame || typeof dialog.showModal !== 'function' || isLocalFile) {
      window.open(youtubeUrl(id, isShort), '_blank', 'noopener');
      return;
    }
    lastTrigger = trigger || null;
    frame.textContent = '';
    var iframe = document.createElement('iframe');
    iframe.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(id) +
      '?autoplay=1&rel=0&playsinline=1';
    iframe.title = title ? 'Vidéo : ' + title : 'Vidéo Relais Populaire';
    iframe.setAttribute('allow', 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share');
    iframe.setAttribute('allowfullscreen', '');
    iframe.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
    frame.appendChild(iframe);

    dialog.classList.toggle('is-short', !!isShort);
    var t = $('[data-player-title]', dialog);
    if (t) t.textContent = title || '';
    var link = $('[data-player-link]', dialog);
    if (link) link.href = youtubeUrl(id, isShort);
    $$('[data-player-share]', dialog).forEach(function (share) {
      var shareUrl = youtubeUrl(id, isShort);
      var mode = share.getAttribute('data-share');
      share.setAttribute('data-share-url', shareUrl);
      share.setAttribute('data-share-title', title || 'Relais Populaire');
      share.href = mode === 'facebook' ? facebookUrl(shareUrl)
        : mode === 'whatsapp' ? whatsappUrl((title || 'Relais Populaire') + ' — Relais Populaire', shareUrl)
        : shareUrl;
    });
    dialog.showModal();
  }

  if (dialog) {
    dialog.addEventListener('close', function () {
      if (frame) frame.textContent = '';
      if (lastTrigger && typeof lastTrigger.focus === 'function') lastTrigger.focus();
    });
    dialog.addEventListener('click', function (e) {
      if (e.target === dialog) dialog.close();
    });
    $$('[data-player-close]', dialog).forEach(function (b) {
      b.addEventListener('click', function () { dialog.close(); });
    });
  }

  document.addEventListener('click', function (e) {
    var a = e.target.closest('[data-yt]');
    if (!a || isPreview) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    openPlayer(a.getAttribute('data-yt'), a.getAttribute('data-title'), a.getAttribute('data-short') === '1', a);
  });

  /* Lecteur intégré « dernières publications » (playlist automatique) */
  $$('[data-embed-playlist]').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      if (isLocalFile || isPreview) return; // ouvre YouTube directement
      e.preventDefault();
      var box = btn.closest('.embed');
      var iframe = document.createElement('iframe');
      iframe.src = 'https://www.youtube-nocookie.com/embed/videoseries?list=' +
        encodeURIComponent(btn.getAttribute('data-embed-playlist')) + '&autoplay=1&rel=0&playsinline=1';
      iframe.title = btn.getAttribute('data-embed-title') || 'Dernières vidéos de Relais Populaire';
      iframe.setAttribute('allow', 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share');
      iframe.setAttribute('allowfullscreen', '');
      iframe.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
      box.textContent = '';
      box.appendChild(iframe);
    });
  });

  /* Page d'une vidéo : le lecteur se charge dans la page, au clic sur l'image
     ou sur un chapitre du sommaire (la lecture démarre alors au bon moment) */
  var watchBox = $('[data-watch-player]');
  if (watchBox) {
    $$('[data-embed-video]').forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        if (isLocalFile || isPreview) return; // ouvre YouTube directement
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
        e.preventDefault();
        var start = parseInt(btn.getAttribute('data-start'), 10) || 0;
        var iframe = document.createElement('iframe');
        iframe.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(btn.getAttribute('data-embed-video')) +
          '?autoplay=1&rel=0&playsinline=1' + (start ? '&start=' + start : '');
        iframe.title = 'Vidéo : ' + (btn.getAttribute('data-title') || 'Relais Populaire');
        iframe.setAttribute('allow', 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share');
        iframe.setAttribute('allowfullscreen', '');
        iframe.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
        watchBox.textContent = '';
        watchBox.appendChild(iframe);
        if (!watchBox.contains(btn) && watchBox.scrollIntoView) {
          watchBox.scrollIntoView({ behavior: motionOn() ? 'smooth' : 'auto', block: 'center' });
        }
      });
    });
  }

  /* Serveur de live RPM : dès qu'un direct commence, le site le met au premier plan.
     - accueil : le lecteur et le chat apparaissent tout en haut de la page ;
     - toutes les pages : pastille rouge « En direct » dans l'en-tête ;
     - page Live : notre lecteur (avec le chat) remplace celui de YouTube.
     Le serveur est interrogé toutes les 20 s (60 s si l'onglet est en arrière-plan). */
  var rpmUrl = (doc.getAttribute('data-rpm-server') || '').replace(/\/$/, '');
  if (rpmUrl && !isLocalFile && !isPreview && window.fetch) {
    var livePill = $('[data-live-pill]');
    var liveNow = $('[data-live-now]');
    var liveFrame = $('[data-live-frame]');
    var liveTitle = $('[data-live-title]');
    var liveViewers = $('[data-live-viewers]');
    var liveBox = $('[data-live-box]');
    var isLive = false;
    var liveTimer = null;
    var offSince = 0;

    var makeFrame = function () {
      var f = document.createElement('iframe');
      f.src = rpmUrl + '/embed?chat=1';
      f.title = 'Relais Populaire en direct';
      f.setAttribute('allow', 'autoplay; fullscreen; picture-in-picture');
      f.setAttribute('allowfullscreen', '');
      return f;
    };
    var viewersText = function (n) {
      return n > 0 ? n.toLocaleString('fr-FR') + (n > 1 ? ' spectateurs' : ' spectateur') : '';
    };
    var setLive = function (on, s) {
      if (s && liveTitle && s.title) liveTitle.textContent = s.title;
      if (liveViewers) {
        var t = on && s ? viewersText(s.viewers || 0) : '';
        liveViewers.textContent = t;
        liveViewers.hidden = !t;
      }
      if (on === isLive) return;
      isLive = on;
      doc.classList.toggle('is-live-now', on);
      if (livePill) livePill.hidden = !on;
      if (liveNow && liveFrame) {
        if (on) {
          liveFrame.textContent = '';
          liveFrame.appendChild(makeFrame());
          liveNow.hidden = false;
        } else {
          liveNow.hidden = true;
          liveFrame.textContent = ''; // coupe la vidéo
        }
      }
      if (on && liveBox && !liveBox.querySelector('iframe[src^="' + rpmUrl + '"]')) {
        liveBox.textContent = '';
        liveBox.appendChild(makeFrame());
        liveBox.classList.add('embed--rpm');
      }
    };
    var schedule = function () {
      clearTimeout(liveTimer);
      liveTimer = setTimeout(checkLive, document.hidden ? 60000 : 20000);
    };
    var checkLive = function () {
      fetch(rpmUrl + '/api/status', { cache: 'no-store', credentials: 'omit' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (s) {
          offSince = 0;
          // « live » reste vrai pendant 30 s si la YoloBox coupe (4G) : un « non » du serveur veut dire fin du direct
          setLive(Boolean(s && s.live), s);
        })
        .catch(function () {
          // Serveur injoignable : on attend un peu avant de retirer le direct (micro-coupure possible)
          if (!isLive) return;
          if (!offSince) offSince = Date.now();
          if (Date.now() - offSince > 45000) setLive(false, null);
        })
        .then(schedule, schedule);
    };
    // Le lecteur intégré prévient le site du nombre de spectateurs et de la fin du direct
    window.addEventListener('message', function (e) {
      if (e.origin !== rpmUrl || !e.data || e.data.type !== 'rpm-live') return;
      if (liveViewers && isLive) {
        var t = viewersText(e.data.viewers || 0);
        liveViewers.textContent = t;
        liveViewers.hidden = !t;
      }
      if (!e.data.live && isLive) checkLive();
    });
    document.addEventListener('visibilitychange', function () { if (!document.hidden) checkLive(); });
    checkLive();
  }

  /* ------------------------------------------------------------------
     7. Manifeste : les mots s'allument au fil du défilement
     ------------------------------------------------------------------ */
  var manifesto = $('[data-words]');
  if (manifesto) {
    var wrapWords = function (node) {
      Array.prototype.slice.call(node.childNodes).forEach(function (child) {
        if (child.nodeType === 3) {
          var frag = document.createDocumentFragment();
          child.textContent.split(/(\s+)/).forEach(function (part) {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
            var s = document.createElement('span');
            s.className = 'w';
            s.textContent = part;
            frag.appendChild(s);
          });
          child.parentNode.replaceChild(frag, child);
        } else if (child.nodeType === 1) {
          wrapWords(child);
        }
      });
    };
    wrapWords(manifesto);
    var words = $$('.w', manifesto);
    var ticking = false;
    var updateWords = function () {
      ticking = false;
      if (!motionOn()) { words.forEach(function (w) { w.classList.add('is-on'); }); return; }
      var r = manifesto.getBoundingClientRect();
      var vh = window.innerHeight || 800;
      var start = vh * 0.88;
      var end = vh * 0.5;
      var p = (start - r.top) / (start - end + r.height * 0.55);
      p = Math.max(0, Math.min(1, p));
      var n = Math.round(p * words.length);
      for (var i = 0; i < words.length; i++) words[i].classList.toggle('is-on', i < n);
    };
    var requestWords = function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(updateWords); }
    };
    updateWords();
    window.addEventListener('scroll', requestWords, { passive: true });
    window.addEventListener('resize', requestWords);
    motionButtons.forEach(function (b) { b.addEventListener('click', requestWords); });
  }

  /* ------------------------------------------------------------------
     8. Apparitions et compteurs
     ------------------------------------------------------------------ */
  function formatter(decimals) {
    if (!window.Intl) return { format: function (n) { return n.toFixed(decimals).replace('.', ','); } };
    return new Intl.NumberFormat('fr-FR', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  }
  function runCount(el) {
    var target = parseFloat(el.getAttribute('data-count')) || 0;
    var decimals = parseInt(el.getAttribute('data-decimals'), 10) || 0;
    var nf = formatter(decimals);
    var factor = Math.pow(10, decimals);
    var prefix = el.getAttribute('data-prefix') || '';
    var suffix = el.getAttribute('data-suffix') || '';
    if (!motionOn()) { el.textContent = prefix + nf.format(target) + suffix; return; }
    var t0 = null;
    var dur = 1800;
    var step = function (t) {
      if (t0 === null) t0 = t;
      var k = Math.min(1, (t - t0) / dur);
      var eased = 1 - Math.pow(1 - k, 4);
      el.textContent = prefix + nf.format(Math.round(target * eased * factor) / factor) + suffix;
      if (k < 1) window.requestAnimationFrame(step);
    };
    window.requestAnimationFrame(step);
  }

  var revealables = $$('[data-reveal], [data-count]');
  if ('IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var el = entry.target;
        el.classList.add('is-in');
        if (el.hasAttribute('data-count')) runCount(el);
        io.unobserve(el);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.12 });
    revealables.forEach(function (el) {
      if (el.hasAttribute('data-count') && motionOn()) {
        el.textContent = (el.getAttribute('data-prefix') || '') + '0' + (el.getAttribute('data-suffix') || '');
      }
      io.observe(el);
    });
  } else {
    revealables.forEach(function (el) { el.classList.add('is-in'); });
  }

  /* ------------------------------------------------------------------
     9. Orbite 3D : parallaxe à la souris, pause hors écran
     ------------------------------------------------------------------ */
  var orbit = $('.orbit');
  if (orbit) {
    var hero = orbit.closest('.hero') || orbit;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        orbit.classList.toggle('is-offscreen', !entries[0].isIntersecting);
      }).observe(hero);
    }
    if (window.matchMedia && window.matchMedia('(pointer: fine)').matches) {
      var raf = 0;
      hero.addEventListener('pointermove', function (e) {
        if (!motionOn()) return;
        window.cancelAnimationFrame(raf);
        raf = window.requestAnimationFrame(function () {
          var r = hero.getBoundingClientRect();
          var x = (e.clientX - r.left) / r.width - 0.5;
          var y = (e.clientY - r.top) / r.height - 0.5;
          orbit.style.setProperty('--px', (x * 10).toFixed(2) + 'deg');
          orbit.style.setProperty('--py', (y * -7).toFixed(2) + 'deg');
        });
      });
      hero.addEventListener('pointerleave', function () {
        orbit.style.setProperty('--px', '0deg');
        orbit.style.setProperty('--py', '0deg');
      });
    }
  }

  /* ------------------------------------------------------------------
     10. Filtres de la page vidéos
     ------------------------------------------------------------------ */
  var chips = $$('[data-filter]');
  if (chips.length) {
    var items = $$('[data-cat]');
    var status = $('[data-filter-status]');
    var applyFilter = function (f) {
      var shown = 0;
      chips.forEach(function (c) { c.setAttribute('aria-pressed', String(c.getAttribute('data-filter') === f)); });
      items.forEach(function (it) {
        var ok = f === 'all' || it.getAttribute('data-cat') === f;
        it.hidden = !ok;
        if (ok) shown++;
      });
      if (status) status.textContent = shown + (shown > 1 ? ' vidéos' : ' vidéo');
    };
    chips.forEach(function (chip) {
      chip.addEventListener('click', function () { applyFilter(chip.getAttribute('data-filter')); });
    });
    var params = new URLSearchParams(window.location.search);
    var initial = params.get('theme');
    if (initial && chips.some(function (c) { return c.getAttribute('data-filter') === initial; })) applyFilter(initial);
  }

  /* ------------------------------------------------------------------
     11. Formulaire de contact → ouvre WhatsApp ou la messagerie, rien n'est stocké
     ------------------------------------------------------------------ */
  var form = $('[data-mailto-form]');
  if (form) {
    var subjectSelect = form.querySelector('[name="objet"]');
    var q = new URLSearchParams(window.location.search).get('objet');
    if (q && subjectSelect) {
      Array.prototype.forEach.call(subjectSelect.options, function (o) { if (o.value === q) subjectSelect.value = q; });
    }
    // Deux boutons d'envoi : on retient celui qui a été choisi (WhatsApp ou e-mail)
    var sendVia = 'mail';
    Array.prototype.forEach.call(form.querySelectorAll('[data-send]'), function (b) {
      b.addEventListener('click', function () { sendVia = b.getAttribute('data-send'); });
    });
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (typeof form.reportValidity === 'function' && !form.reportValidity()) return;
      var d = new FormData(form);
      var objetLabel = subjectSelect ? subjectSelect.options[subjectSelect.selectedIndex].text : 'Message';
      var nom = (d.get('nom') || '').toString().trim();
      var email = (d.get('email') || '').toString().trim();
      var tel = (d.get('tel') || '').toString().trim();
      var message = (d.get('message') || '').toString().trim();
      var subject = objetLabel + (nom ? ' — ' + nom : '');
      var body = message + '\n\n— ' + nom + (email ? '\n' + email : '') + (tel ? '\n' + tel : '');
      var via = (e.submitter && e.submitter.getAttribute('data-send')) || sendVia;
      var wa = form.getAttribute('data-wa-form');
      if (via === 'whatsapp' && wa) {
        window.location.href = 'https://wa.me/' + wa + '?text=' + encodeURIComponent(objetLabel + '\n\n' + body);
        return;
      }
      var to = form.getAttribute('data-mailto-form');
      window.location.href = 'mailto:' + to + '?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(body);
      var note = form.querySelector('[data-form-note]');
      if (note) note.hidden = false;
    });
  }

  /* ------------------------------------------------------------------
     12. Pages d'offres : « Demander un devis » et « Réserver un appel » ouvrent chacun une petite fiche.
         Appel : comme le formulaire de contact, la fiche prépare WhatsApp ou un e-mail.
         Devis : l'adresse part vers l'envoi automatique (data-envoi), qui répond avec la proposition de
         prix ; tant qu'il n'est pas branché, la demande part par WhatsApp ou par e-mail.
         Lien de campagne : /offres/formation?campaign=linkedin. L'origine suit d'une offre
         à l'autre dans l'adresse et s'ajoute au message reçu (aucun cookie).
         Liens directs : /offres/formation#devis et /offres/formation#appel.
     ------------------------------------------------------------------ */
  var campaign = new URLSearchParams(window.location.search).get('campaign') || '';
  if (!/^[\w-]{2,40}$/.test(campaign)) campaign = '';
  if (campaign) {
    $$('a[href^="/offres/"]').forEach(function (a) { a.search = '?campaign=' + campaign; });
  }
  // Une étape franchie (fiche ouverte, demande envoyée) : comptée comme une visite, sans rien d'autre
  var step = function (name, form, choice) {
    var offre = choice || form.getAttribute('data-slug') || 'offres';
    document.dispatchEvent(new CustomEvent('rpm-etape', { detail: { name: name + '/' + offre, title: name.replace('-', ' ') + ' : ' + offre } }));
  };
  ['appel', 'devis'].forEach(function (name) {
    var box = document.getElementById(name);
    if (!box || typeof box.showModal !== 'function') return;
    var open = function () {
      $$('dialog[open]').forEach(function (other) { other.close(); });
      box.showModal();
      step(name + '-ouvert', $('form', box));
    };
    $$('[data-' + name + ']').forEach(function (a) {
      a.addEventListener('click', function (e) { e.preventDefault(); open(); });
    });
    $$('[data-close]', box).forEach(function (b) { b.addEventListener('click', function () { box.close(); }); });
    box.addEventListener('click', function (e) { if (e.target === box) box.close(); });
    if (window.location.hash === '#' + name) window.setTimeout(open, 0);
  });
  // Ouvre WhatsApp ou la messagerie, avec le message prêt à partir
  var handOver = function (form, e, subject, lines) {
    var text = lines.join('\n');
    var via = (e.submitter && e.submitter.getAttribute('data-send')) || (form.getAttribute('data-wa-form') ? 'whatsapp' : 'mail');
    if (via === 'whatsapp') {
      window.location.href = 'https://wa.me/' + form.getAttribute('data-wa-form') + '?text=' + encodeURIComponent(text);
      return;
    }
    window.location.href = 'mailto:' + form.getAttribute('data-mail-form') + '?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(text);
    $('[data-form-note]', form).hidden = false;
  };
  var reader = function (form) {
    var d = new FormData(form);
    return function (name) { return (d.get(name) || '').toString().trim(); };
  };

  var callForm = $('[data-appel-form]');
  if (callForm) {
    callForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var value = reader(callForm);
      var offre = callForm.getAttribute('data-offre');
      var lines = [
        'Bonjour Relais Populaire, je voudrais réserver un appel au sujet de ' + (offre ? 'l’offre « ' + offre + ' »' : 'vos offres') + '.',
        '', 'Nom : ' + value('nom'), 'Téléphone : ' + value('tel')
      ];
      if (value('moment')) lines.push('M’appeler : ' + value('moment'));
      if (value('besoin')) lines.push('Besoin : ' + value('besoin'));
      if (campaign) lines.push('Vu via : ' + campaign);
      step('appel-envoye', callForm);
      handOver(callForm, e, 'Réserver un appel' + (offre ? ' : ' + offre : ''), lines);
    });
  }

  var quoteForm = $('[data-devis-form]');
  if (quoteForm) {
    var quoteBox = quoteForm.parentNode;
    var quoteUrl = quoteForm.getAttribute('data-envoi');
    var quoteOk = $('[data-devis-ok]', quoteBox);
    quoteForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var value = reader(quoteForm);
      var picked = $('[name="offre"]:checked', quoteForm);
      var offre = quoteForm.getAttribute('data-offre') || (picked ? picked.getAttribute('data-nom') : '');
      var slug = quoteForm.getAttribute('data-slug') || value('offre');
      var email = value('email');
      if (!quoteUrl) {
        step('devis-envoye', quoteForm, slug);
        handOver(quoteForm, e, 'Demande de devis : ' + offre, [
          'Bonjour Relais Populaire, je voudrais recevoir votre proposition de prix pour l’offre « ' + offre + ' ».',
          '', 'Mon adresse e-mail : ' + email
        ].concat(campaign ? ['Vu via : ' + campaign] : []));
        return;
      }
      var button = $('[data-envoyer]', quoteForm);
      var label = button.textContent;
      var failed = $('[data-echec]', quoteForm);
      var already = $('[data-deja]', quoteForm);
      var stop = window.AbortController ? new AbortController() : null;
      var timer = window.setTimeout(function () { if (stop) stop.abort(); }, 30000);
      failed.hidden = already.hidden = true;
      button.disabled = true;
      button.textContent = 'Envoi en cours…';
      window.fetch(quoteUrl, {
        method: 'POST',
        signal: stop ? stop.signal : undefined,
        body: new URLSearchParams({ email: email, offre: slug, via: campaign, site: value('site') })
      }).then(function (answer) { return answer.json(); }).then(function (answer) {
        if (answer.raison === 'deja') { already.hidden = false; return; }
        if (!answer.ok) throw new Error(answer.raison || 'refus');
        $('[data-devis-mail]', quoteOk).textContent = email;
        quoteForm.hidden = true;
        quoteOk.hidden = false;
        quoteOk.focus();
        step('devis-envoye', quoteForm, slug);
      }).catch(function () { failed.hidden = false; }).then(function () {
        window.clearTimeout(timer);
        button.disabled = false;
        button.textContent = label;
      });
    });
    // Rouverte après un envoi, la fiche repart du début
    quoteBox.addEventListener('close', function () {
      if (!quoteOk || quoteOk.hidden) return;
      quoteOk.hidden = true;
      quoteForm.hidden = false;
      quoteForm.reset();
    });
  }

  /* ------------------------------------------------------------------
     13. Pages d'offres : l'ouverture animée (gabarit : partials/recit.html).
         Les scènes se suivent une fois, chacune avec son mot ; la dernière reste.
         Mouvement coupé (réglage du téléphone, bouton pause) : les mêmes scènes, en simple fondu.
     ------------------------------------------------------------------ */
  var story = $('[data-story]');
  if (story) {
    var stage = $('.stage', story);
    var orb = $('.stage__orb', stage);
    var beats = $$('[data-beat]', story);
    var scenes = story.getAttribute('data-story').split(' ');
    var counter = $('[data-compteur]', stage);
    var followers = counter ? parseInt(counter.getAttribute('data-compteur'), 10) : 0;
    var BEAT = 1500; // durée d'une scène
    var timers = [];
    var frameId = 0;
    var later = function (ms, fn) { timers.push(window.setTimeout(fn, ms)); };
    var showCount = function (part) {
      // Espace insécable simple : la police du site n'a pas l'espace fine
      counter.textContent = String(Math.round(followers * part / 1000) * 1000).replace(/\B(?=(\d{3})+$)/g, '\u00a0');
    };
    // Rejoue fn(0 → 1) pendant ms, avec un départ et une arrivée en douceur
    var run = function (ms, fn) {
      var start = 0;
      var step = function (now) {
        start = start || now;
        var t = Math.min(1, (now - start) / ms);
        fn(t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
        if (t < 1) frameId = window.requestAnimationFrame(step);
      };
      frameId = window.requestAnimationFrame(step);
    };
    // La boule se pose au départ d'un tracé (land ms), puis le suit
    var follow = function (name, land, ms, onStep) {
      var path = $('[data-trace="' + name + '"]', stage);
      var length = path.getTotalLength();
      var step = function (part) {
        var point = path.getPointAtLength(length * part);
        orb.style.setProperty('--x', point.x + 'px');
        orb.style.setProperty('--y', point.y + 'px');
        path.style.strokeDashoffset = 1 - part;
        if (onStep) onStep(part);
        if (part === 1) stage.classList.remove('is-tracing');
      };
      stage.classList.add('is-tracing');
      orb.style.transition = 'transform ' + land + 'ms ease-in-out';
      step(0);
      later(land, function () {
        orb.style.transition = 'none';
        run(ms, step);
      });
    };
    // Un voyage qui dure tout le récit, pendant que les textes s'ajoutent
    var tour = function (name, onStep) { follow(name, 550, scenes.length * BEAT - 800, onStep); };
    // Allume les n premiers éléments
    var light = function (items, n) {
      items.forEach(function (item, i) { item.classList.toggle('is-on', i < n); });
    };
    // Les éléments s'allument pendant que le nombre d'abonnés monte
    var spread = function (items, wait, ms) {
      showCount(0);
      light(items, 0);
      stage.classList.add('is-tracing');
      later(wait, function () {
        run(ms, function (part) {
          light(items, Math.round(part * items.length));
          showCount(part);
          if (part === 1) stage.classList.remove('is-tracing');
        });
      });
    };
    var enter = {
      montage: function () { later(380, function () { stage.classList.add('is-rolling'); }); },
      courbe: function () {
        var counts = scenes.indexOf('compteur') < 0;
        follow('courbe', 350, 1000, counts ? showCount : null);
      },
      compteur: function () { run(1100, showCount); },
      // Le bon cadrage : la boule quitte le centre pour un point fort de l'image
      cadrage: function () { later(620, function () { stage.classList.add('is-framed'); }); },
      // Un point pour mille abonnés, du centre vers le bord
      foule: function () { spread($$('.fan', stage), 300, 1500); },
      // La vidéo part sur un réseau, puis sur le suivant
      reseaux: function () { spread($$('.net', stage), 420, 1500); },
      // Un tour d'année : les douze mois, et un contact de plus à chaque trimestre
      annee: function () {
        var label = $('[data-mois]', stage);
        tour('annee', function (part) {
          var month = Math.min(12, Math.floor(part * 12 + 0.02) + 1);
          light($$('.month', stage), month);
          light($$('.contact', stage), Math.floor(part * 4 + 0.02));
          label.textContent = month;
        });
      },
      // Le tour de la Martinique : chaque commune s'allume au passage de la boule
      carte: function () {
        var towns = $$('.town', stage);
        var label = $('[data-communes]', stage);
        var unit = $('[data-unite]', stage);
        tour('carte', function (part) {
          var reached = towns.filter(function (town) { return parseFloat(town.getAttribute('data-at')) <= part + 0.001; }).length;
          light(towns, reached);
          label.textContent = reached;
          unit.textContent = reached > 1 ? 'communes' : 'commune';
        });
      }
    };
    // Arrête le mouvement en cours sur son image finale
    var settle = function () {
      window.cancelAnimationFrame(frameId);
      orb.removeAttribute('style');
      stage.classList.remove('is-tracing');
      $$('[data-trace]', stage).forEach(function (path) { path.removeAttribute('style'); });
    };
    var play = function () {
      var full = motionOn();
      timers.forEach(window.clearTimeout);
      timers = [];
      settle();
      story.classList.remove('is-live');
      stage.classList.remove('is-rolling', 'is-framed');
      stage.removeAttribute('data-scene');
      if (counter) showCount(1);
      beats.forEach(function (beat) { beat.classList.remove('is-on'); });
      void stage.getBoundingClientRect(); // la scène vide est posée avant de rallumer les transitions
      story.classList.add('is-live');
      scenes.forEach(function (name, i) {
        later(450 + i * BEAT, function () {
          beats.forEach(function (beat) { if (beat.getAttribute('data-beat') === String(i)) beat.classList.add('is-on'); });
          if (name === 'suite') return; // l'image continue, seul le texte s'ajoute
          settle();
          stage.setAttribute('data-scene', name);
          if (full && enter[name]) enter[name]();
        });
      });
    };
    play();
    motionButtons.forEach(function (b) { b.addEventListener('click', function () { if (motionOn()) play(); }); });
  }

  /* ------------------------------------------------------------------
     14. Compteur de visites (GoatCounter) : sans cookie, un envoi par page ouverte.
         Le bouton de la page Confidentialité le coupe sur l'appareil.
     ------------------------------------------------------------------ */
  var counterUrl = doc.getAttribute('data-compteur');
  var canonical = $('link[rel="canonical"]');
  if (counterUrl && canonical) {
    var OPT_OUT = 'skipgc'; // même clé que le script officiel de GoatCounter
    var page = new URL(canonical.href);
    var isRefused = function () { return store.get(OPT_OUT) === 't'; };
    var send = function (data) {
      data.s = window.screen.width;
      data.b = navigator.webdriver ? 153 : 0; // 153 : navigateur piloté par un robot
      data.rnd = Math.random().toString(36).slice(2, 7);
      var query = Object.keys(data).map(function (k) { return k + '=' + encodeURIComponent(data[k]); }).join('&');
      if (navigator.sendBeacon) navigator.sendBeacon(counterUrl + '?' + query);
    };
    var countVisit = function () {
      var ref = document.referrer;
      try { if (new URL(ref).hostname === page.hostname) ref = ''; } catch (e) { /* arrivée directe */ }
      send({ p: page.pathname, t: document.title, r: ref, q: window.location.search });
    };
    // Seulement sur le vrai site (pas en local ni dans un cadre), et quand la page est vraiment affichée
    if (window.location.hostname === page.hostname && window.top === window.self && !isRefused()) {
      if (document.visibilityState === 'hidden') document.addEventListener('visibilitychange', countVisit, { once: true });
      else countVisit();
      // Pages d'offres : fiches ouvertes et demandes envoyées (événements, sans nom ni adresse)
      document.addEventListener('rpm-etape', function (e) {
        if (!isRefused()) send({ p: e.detail.name, t: e.detail.title, e: true, q: window.location.search });
      });
    }
    var refuseBtn = $('[data-compteur-refus]');
    var refuseNote = $('[data-compteur-etat]');
    if (refuseBtn && refuseNote) {
      var showRefusal = function () {
        refuseBtn.textContent = isRefused() ? 'Compter à nouveau mes visites' : 'Ne pas compter mes visites';
        refuseNote.textContent = isRefused() ? 'Vos visites ne sont plus comptées sur cet appareil.' : '';
      };
      refuseBtn.addEventListener('click', function () {
        store.set(OPT_OUT, isRefused() ? '' : 't');
        showRefusal();
      });
      showRefusal();
    }
  }
})();
