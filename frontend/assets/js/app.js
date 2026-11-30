(function () {
  'use strict';

  /* =========================================================================
     URL oficial de descarga del APK (editar aquí si cambia la versión o ruta)
     ========================================================================= */
  var APK_DOWNLOAD_URL = 'https://github.com/ISI-CORP/ISI-2026-2-G09/releases/latest/download/app-debug.apk';
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* Año actual en el footer */
  var yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  /* Sincronizar enlaces de descarga APK + renderizar código QR */
  document.querySelectorAll('[data-apk-link]').forEach(function (link) {
    link.setAttribute('href', APK_DOWNLOAD_URL);
  });

  var qrBox = document.getElementById('qrCodeBox');
  if (qrBox && window.UnixQR && typeof window.UnixQR.toSVG === 'function') {
    qrBox.innerHTML = window.UnixQR.toSVG(APK_DOWNLOAD_URL, {
      margin: 4,
      darkColor: '#0A2540',
      lightColor: '#FFFFFF',
      ariaLabel: 'Código QR para descargar UniX Driver Android APK'
    });
  }

  /* Copiar enlace de descarga con confirmación visual */
  var copyBtn = document.getElementById('copyApkBtn');
  var copyLabel = document.getElementById('copyApkLabel');
  if (copyBtn && copyLabel) {
    var copyTimer = null;
    copyBtn.addEventListener('click', function () {
      var confirmCopy = function () {
        copyLabel.textContent = 'Enlace copiado';
        copyBtn.classList.add('is-copied');
        if (copyTimer) clearTimeout(copyTimer);
        copyTimer = setTimeout(function () {
          copyLabel.textContent = 'Copiar enlace';
          copyBtn.classList.remove('is-copied');
        }, 2200);
      };

      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(APK_DOWNLOAD_URL).then(confirmCopy).catch(confirmCopy);
      } else {
        confirmCopy();
      }
    });
  }

  /* Encabezado flotante con transición al desplazarse */
  var header = document.getElementById('siteHeader');
  if (header) {
    var onScrollHeader = function () {
      header.classList.toggle('is-scrolled', window.scrollY > 12);
    };
    onScrollHeader();
    window.addEventListener('scroll', onScrollHeader, { passive: true });
  }

  /* Menú móvil accesible */
  var burger = document.getElementById('burger');
  var menu = document.getElementById('mobileMenu');
  var mqDesktop = window.matchMedia('(min-width: 1025px)');

  function closeMenu(restoreFocus) {
    if (!burger || !menu) return;
    var wasOpen = menu.classList.contains('is-open');
    burger.setAttribute('aria-expanded', 'false');
    burger.setAttribute('aria-label', 'Abrir menú de navegación');
    menu.classList.remove('is-open');
    if (restoreFocus && wasOpen) burger.focus();
  }

  function openMenu() {
    if (!burger || !menu) return;
    burger.setAttribute('aria-expanded', 'true');
    burger.setAttribute('aria-label', 'Cerrar menú de navegación');
    menu.classList.add('is-open');
  }

  if (burger && menu) {
    burger.addEventListener('click', function () {
      if (menu.classList.contains('is-open')) closeMenu(false);
      else openMenu();
    });
    menu.addEventListener('click', function (e) {
      if (e.target.closest('a')) closeMenu(false);
    });
    var onMq = function () { if (mqDesktop.matches) closeMenu(false); };
    if (mqDesktop.addEventListener) mqDesktop.addEventListener('change', onMq);
    else if (mqDesktop.addListener) mqDesktop.addListener(onMq);
  }

  /* Resaltado de sección activa en barra superior y en índice FAQ (solo #anclas) */
  function bindSectionSpy(selector) {
    var links = Array.prototype.slice.call(document.querySelectorAll(selector));
    var pairs = links.reduce(function (acc, link) {
      var href = link.getAttribute('href') || '';
      if (href.charAt(0) === '#' && href.length > 1) {
        var el = document.querySelector(href);
        if (el) acc.push({ link: link, section: el });
      }
      return acc;
    }, []);
    if (!('IntersectionObserver' in window) || !pairs.length) return;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        pairs.forEach(function (pair) {
          pair.link.classList.toggle('is-active', pair.section === en.target);
        });
      });
    }, { rootMargin: '-38% 0px -50% 0px' });
    pairs.forEach(function (p) { io.observe(p.section); });
  }

  bindSectionSpy('.nav__links .nav-link');
  bindSectionSpy('.faq-toc a');

  /* Scroll suave compensando la altura y margen de la navbar flotante */
  var headerOffset = function () {
    var h = getComputedStyle(document.documentElement).getPropertyValue('--nav-h').trim();
    var n = parseFloat(h);
    return (isNaN(n) ? 64 : n) + 18;
  };

  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[href^="#"]');
    if (!a) return;
    var id = a.getAttribute('href');
    if (!id || id === '#') return;
    var target = document.querySelector(id);
    if (!target) return;
    e.preventDefault();
    var top = target.getBoundingClientRect().top + window.pageYOffset - headerOffset();
    window.scrollTo({ top: top < 0 ? 0 : top, behavior: reduceMotion ? 'auto' : 'smooth' });
    if (history.replaceState) history.replaceState(null, '', id);
  });

  /* Exhibidor interactivo de pantallas (#la-app) */
  var showcaseTabs = Array.prototype.slice.call(document.querySelectorAll('.showcase-tab'));
  var showcaseThumbs = Array.prototype.slice.call(document.querySelectorAll('.showcase-thumb'));
  var showcaseImg = document.getElementById('showcaseMainImg');
  var showcaseTrigger = document.getElementById('showcaseStageTrigger');
  var showcaseCounter = document.getElementById('showcaseCounter');
  var prevBtn = document.getElementById('showcasePrev');
  var nextBtn = document.getElementById('showcaseNext');
  var zoomBtn = document.getElementById('showcaseZoomBtn');
  var activeScreen = 0;

  function setShowcaseIndex(nextIdx, focusTab) {
    if (!showcaseTabs.length) return;
    var count = showcaseTabs.length;
    activeScreen = ((nextIdx % count) + count) % count;
    var tab = showcaseTabs[activeScreen];

    showcaseTabs.forEach(function (t, i) {
      var active = i === activeScreen;
      t.classList.toggle('is-active', active);
      t.setAttribute('aria-selected', active ? 'true' : 'false');
    });

    showcaseThumbs.forEach(function (th, i) {
      th.classList.toggle('is-active', i === activeScreen);
    });

    if (showcaseCounter) {
      showcaseCounter.textContent = '0' + String(activeScreen + 1) + ' / 0' + String(count);
    }

    var src = tab.getAttribute('data-screen-src') || '';
    var title = tab.getAttribute('data-screen-title') || '';
    var desc = tab.getAttribute('data-screen-desc') || '';
    var alt = tab.getAttribute('data-screen-alt') || title;

    if (showcaseImg && src) {
      showcaseImg.classList.add('is-swapping');
      setTimeout(function () {
        showcaseImg.src = src;
        showcaseImg.alt = alt;
        showcaseImg.classList.remove('is-swapping');
      }, 90);
    }

    if (showcaseTrigger) {
      showcaseTrigger.setAttribute('data-lightbox-src', src);
      showcaseTrigger.setAttribute('data-lightbox-title', title);
      showcaseTrigger.setAttribute('data-lightbox-desc', desc);
    }

    if (focusTab) tab.focus();
  }

  if (showcaseTabs.length) {
    showcaseTabs.forEach(function (tab, idx) {
      tab.addEventListener('click', function () { setShowcaseIndex(idx, false); });
      tab.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown' || e.key === 'ArrowRight') {
          e.preventDefault();
          setShowcaseIndex(idx + 1, true);
        } else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') {
          e.preventDefault();
          setShowcaseIndex(idx - 1, true);
        } else if (e.key === 'Home') {
          e.preventDefault();
          setShowcaseIndex(0, true);
        } else if (e.key === 'End') {
          e.preventDefault();
          setShowcaseIndex(showcaseTabs.length - 1, true);
        }
      });
    });

    showcaseThumbs.forEach(function (thumb, idx) {
      thumb.addEventListener('click', function () { setShowcaseIndex(idx, false); });
    });

    if (prevBtn) prevBtn.addEventListener('click', function () { setShowcaseIndex(activeScreen - 1, false); });
    if (nextBtn) nextBtn.addEventListener('click', function () { setShowcaseIndex(activeScreen + 1, false); });
    if (zoomBtn && showcaseTrigger) {
      zoomBtn.addEventListener('click', function () { showcaseTrigger.click(); });
    }
  }

  /* Selector interactivo de corredores de Cartagena (#beneficios Bento) */
  var routeBtns = Array.prototype.slice.call(document.querySelectorAll('.ctg-route-btn'));
  var routePaths = Array.prototype.slice.call(document.querySelectorAll('[data-route-path]'));
  var routeNodes = Array.prototype.slice.call(document.querySelectorAll('[data-route-node]'));
  var routeNameEl = document.getElementById('ctgRouteName');
  var routeMetaEl = document.getElementById('ctgRouteMeta');

  if (routeBtns.length) {
    routeBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var id = btn.getAttribute('data-route-id');
        routeBtns.forEach(function (b) { b.classList.toggle('is-active', b === btn); });
        routePaths.forEach(function (p) { p.classList.toggle('is-active', p.getAttribute('data-route-path') === id); });
        routeNodes.forEach(function (n) { n.classList.toggle('is-active', n.getAttribute('data-route-node') === id); });
        if (routeNameEl) routeNameEl.textContent = btn.getAttribute('data-route-name') || '';
        if (routeMetaEl) routeMetaEl.textContent = btn.getAttribute('data-route-meta') || '';
      });
    });
  }

  /* Acordeón accesible para Preguntas Frecuentes (con navegación por teclado) */
  var faqTriggers = Array.prototype.slice.call(document.querySelectorAll('.faq-trigger'));
  if (faqTriggers.length) {
    faqTriggers.forEach(function (trigger, idx) {
      trigger.addEventListener('click', function () {
        var item = trigger.closest('.faq-item');
        if (!item) return;
        var nextOpen = !item.classList.contains('is-open');
        item.classList.toggle('is-open', nextOpen);
        trigger.setAttribute('aria-expanded', nextOpen ? 'true' : 'false');
      });

      trigger.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          faqTriggers[(idx + 1) % faqTriggers.length].focus();
        } else if (e.key === 'ArrowUp') {
          e.preventDefault();
          faqTriggers[(idx - 1 + faqTriggers.length) % faqTriggers.length].focus();
        } else if (e.key === 'Home') {
          e.preventDefault();
          faqTriggers[0].focus();
        } else if (e.key === 'End') {
          e.preventDefault();
          faqTriggers[faqTriggers.length - 1].focus();
        }
      });
    });
  }

  /* Scroll reveal suave con garantía de visibilidad para elementos superados */
  var reveals = Array.prototype.slice.call(document.querySelectorAll('.reveal'));
  if (!reduceMotion && 'IntersectionObserver' in window && reveals.length) {
    document.documentElement.classList.add('js-reveal-ready');

    var sweepVisible = function () {
      var vh = window.innerHeight || 800;
      reveals.forEach(function (el) {
        if (el.classList.contains('is-in')) return;
        var r = el.getBoundingClientRect();
        if (r.top <= vh * 0.96) el.classList.add('is-in');
      });
    };

    var revealIo = new IntersectionObserver(function (entries, observer) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add('is-in');
        observer.unobserve(en.target);
      });
    }, { rootMargin: '0px 0px -4% 0px', threshold: 0.04 });

    reveals.forEach(function (el) { revealIo.observe(el); });
    sweepVisible();
    window.addEventListener('scroll', sweepVisible, { passive: true });
  }

  /* Parallax discreto únicamente en capas decorativas de escritorio */
  var parallaxEls = Array.prototype.slice.call(document.querySelectorAll('[data-parallax]'));
  if (!reduceMotion && parallaxEls.length) {
    var parallaxPending = false;
    var updateParallax = function () {
      parallaxPending = false;
      if (!mqDesktop.matches) {
        parallaxEls.forEach(function (el) { el.style.setProperty('--py', '0px'); });
        return;
      }
      var vh = window.innerHeight || 800;
      parallaxEls.forEach(function (el) {
        var factor = parseFloat(el.getAttribute('data-parallax')) || 0;
        var rect = el.getBoundingClientRect();
        var centerOffset = (rect.top + rect.height * 0.5) - vh * 0.5;
        var py = Math.max(-18, Math.min(18, -centerOffset * factor * 0.14));
        el.style.setProperty('--py', py.toFixed(1) + 'px');
      });
    };

    updateParallax();
    window.addEventListener('scroll', function () {
      if (parallaxPending) return;
      parallaxPending = true;
      requestAnimationFrame(updateParallax);
    }, { passive: true });
  }

  /* Modal legal (Términos y Privacidad) */
  var LEGAL_TEXTOS = {
    terminos: {
      titulo: 'Términos y condiciones',
      html: '<p>Al utilizar la aplicación móvil <strong>UniX Driver</strong> aceptas las siguientes condiciones de uso en Cartagena de Indias:</p>' +
        '<h4>1. Naturaleza del servicio</h4>' +
        '<p>UniX Driver es una aplicación independiente para comparar alternativas referenciales de traslado sobre Uber, DiDi e inDrive, sin vínculo comercial oficial con dichas marcas.</p>' +
        '<h4>2. Rutas y tarifas estimadas</h4>' +
        '<p>Las distancias, duraciones y valores mostrados se calculan por enrutamiento vial antes de confirmar tu viaje y tienen carácter referencial.</p>' +
        '<h4>3. Uso responsable</h4>' +
        '<p>Las solicitudes confirmadas deben atenderse en el punto de recogida seleccionado dentro del tiempo de espera establecido.</p>'
    },
    privacidad: {
      titulo: 'Política de Privacidad',
      html: '<p>En <strong>UniX Driver</strong> tratamos tus datos personales conforme a la <strong>Ley 1581 de 2012 (Habeas Data)</strong> en Colombia:</p>' +
        '<h4>1. Datos utilizados</h4>' +
        '<p>Procesamos únicamente tu nombre, correo electrónico, teléfono opcional, origen y destino necesarios para gestionar tu sesión e historial de viajes.</p>' +
        '<h4>2. Ubicación GPS opcional</h4>' +
        '<p>El permiso de ubicación es opcional y se emplea únicamente si decides completar automáticamente tu punto de partida en Cartagena.</p>' +
        '<h4>3. Aislamiento por cuenta</h4>' +
        '<p>Tu historial de viajes está vinculado exclusivamente a tu cuenta y puedes cerrar sesión o editar tus datos desde tu perfil.</p>'
    }
  };

  var legalModal = document.getElementById('legalModal');
  var legalTitle = document.getElementById('legalModalTitle');
  var legalBody = document.getElementById('legalModalBody');
  var closeLegalBtn = document.getElementById('closeLegalModal');
  var lastTriggerEl = null;

  function closeLegal() {
    if (!legalModal || legalModal.classList.contains('hidden')) return;
    legalModal.classList.add('hidden');
    if (lastTriggerEl && typeof lastTriggerEl.focus === 'function') lastTriggerEl.focus();
  }

  document.querySelectorAll('[data-legal]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      lastTriggerEl = btn;
      var tipo = btn.getAttribute('data-legal') === 'privacidad' ? 'privacidad' : 'terminos';
      var info = LEGAL_TEXTOS[tipo];
      if (legalTitle) legalTitle.textContent = info.titulo;
      if (legalBody) legalBody.innerHTML = info.html;
      if (legalModal) {
        legalModal.classList.remove('hidden');
        if (closeLegalBtn) closeLegalBtn.focus();
      }
    });
  });

  ['closeLegalModal', 'confirmLegalModal'].forEach(function (id) {
    var b = document.getElementById(id);
    if (b) b.addEventListener('click', closeLegal);
  });
  if (legalModal) {
    legalModal.addEventListener('click', function (e) {
      if (e.target === legalModal) closeLegal();
    });
  }

  /* Lightbox para capturas de la aplicación */
  var lightboxModal = document.getElementById('lightboxModal');
  var lightboxImg = document.getElementById('lightboxImg');
  var lightboxTitle = document.getElementById('lightboxTitle');
  var lightboxDesc = document.getElementById('lightboxDesc');
  var closeLbBtn = document.getElementById('closeLightboxModal');

  function closeLightbox() {
    if (!lightboxModal || lightboxModal.classList.contains('hidden')) return;
    lightboxModal.classList.add('hidden');
    if (lightboxImg) lightboxImg.removeAttribute('src');
    if (lastTriggerEl && typeof lastTriggerEl.focus === 'function') lastTriggerEl.focus();
  }

  document.querySelectorAll('[data-lightbox-src]').forEach(function (trigger) {
    trigger.addEventListener('click', function () {
      lastTriggerEl = trigger;
      var src = trigger.getAttribute('data-lightbox-src') || '';
      var title = trigger.getAttribute('data-lightbox-title') || '';
      var desc = trigger.getAttribute('data-lightbox-desc') || '';
      if (lightboxImg) {
        lightboxImg.src = src;
        lightboxImg.alt = title;
      }
      if (lightboxTitle) lightboxTitle.textContent = title;
      if (lightboxDesc) lightboxDesc.textContent = desc;
      if (lightboxModal) {
        lightboxModal.classList.remove('hidden');
        if (closeLbBtn) closeLbBtn.focus();
      }
    });
  });

  if (closeLbBtn) closeLbBtn.addEventListener('click', closeLightbox);
  if (lightboxModal) {
    lightboxModal.addEventListener('click', function (e) {
      if (e.target === lightboxModal) closeLightbox();
    });
  }

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') {
      closeMenu(true);
      closeLegal();
      closeLightbox();
    }
  });

  /* Botón volver al inicio en el footer */
  var backToTopBtn = document.getElementById('backToTop');
  if (backToTopBtn) {
    backToTopBtn.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    });
  }
})();
