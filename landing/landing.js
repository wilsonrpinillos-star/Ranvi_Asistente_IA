/* Movimiento de la landing, con la regla de la marca: transiciones de 150 a 250 ms, curva (0.2, 0.8, 0.2, 1), nada decorativo continuo.
   Sin JavaScript o con «reducir movimiento» la página se ve completa y quieta. */
(function () {
  "use strict";
  var reducir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var ease = function (t) { return 1 - Math.pow(1 - t, 3); };

  /* ---------- Las seis funciones que se recorren en el esquema de inicio ---------- */
  var FUNC = [
    { n: "Mi día", t: "¿Sabes qué atender primero hoy?", d: "Ranvi ordena lo que importa y te propone el siguiente paso, con las acciones de siempre a un clic." },
    { n: "Plazos", t: "¿Se te pasó alguna fecha límite?", d: "Encuentra plazos en tus documentos, correos y calendario, y te avisa antes de que venzan." },
    { n: "Correos", t: "¿Qué correos llevan días sin respuesta?", d: "Prioriza los que debes contestar y prepara con Claude el borrador, solo con los que tú eliges." },
    { n: "Esperando", t: "¿Quién te debe una respuesta?", d: "Sigue las conversaciones que iniciaste para que ninguna se pierda." },
    { n: "Documentos", t: "¿Dónde quedó ese archivo?", d: "Propone dónde guardar cada descarga, busca rápido y aparta duplicados sin borrar nada." },
    { n: "Notas", t: "¿Qué no quieres olvidar?", d: "Conviértelo en recordatorio, tarea o reunión con una sola frase." }
  ];
  var BASE = [0.5, 0.42, 0.46, 0.4, 0.48, 0.38], PICO = 0.92;
  var C = { x: 210, y: 200, R: 140 }, NS = "http://www.w3.org/2000/svg";
  var pt = function (i, r) { var a = -Math.PI / 2 + 2 * Math.PI * i / 6; return [C.x + C.R * r * Math.cos(a), C.y + C.R * r * Math.sin(a)]; };
  var puntos = function (v) { return v.map(function (r, i) { var p = pt(i, r); return p[0].toFixed(1) + "," + p[1].toFixed(1); }).join(" "); };

  var radar = $(".radar"), cur, nodos = [], marcas = [], etiquetas = [];
  var estado = { i: 0, v: BASE.slice(), timer: null, pausa: false, anim: 0 };

  function montarRadar() {
    if (!radar) return;
    cur = $(".rd-cur", radar);
    nodos = $$(".rd-node", radar);
    $$(".rd-focus", radar).forEach(function (e) { e.remove(); });
    etiquetas = $$(".rd-label", radar);
    FUNC.forEach(function (f, i) {            // marcas sobre el anillo exterior: huecas, salvo la activa
      var p = pt(i, 1), g = document.createElementNS(NS, "g");
      g.setAttribute("class", "rd-m"); g.setAttribute("tabindex", "0"); g.setAttribute("role", "button");
      g.setAttribute("aria-label", "Ver " + f.n);
      var halo = document.createElementNS(NS, "circle"); halo.setAttribute("class", "rd-halo"); halo.setAttribute("cx", p[0]); halo.setAttribute("cy", p[1]); halo.setAttribute("r", 18);
      var c = document.createElementNS(NS, "circle"); c.setAttribute("class", "rd-marca"); c.setAttribute("cx", p[0]); c.setAttribute("cy", p[1]); c.setAttribute("r", 9);
      g.appendChild(halo); g.appendChild(c); radar.appendChild(g); marcas.push(g);
      g.addEventListener("click", function () { elegir(i, true); });
      g.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); elegir(i, true); } });
      if (etiquetas[i]) { etiquetas[i].style.cursor = "pointer"; etiquetas[i].addEventListener("click", function () { elegir(i, true); }); }
    });
    pintar(BASE.map(function (b, i) { return i === 0 ? PICO : b; }));
    marcar(0);
  }
  function pintar(v) {
    cur.setAttribute("points", puntos(v));
    nodos.forEach(function (n, i) { var p = pt(i, v[i]); n.setAttribute("cx", p[0]); n.setAttribute("cy", p[1]); });
  }
  function marcar(i) {
    marcas.forEach(function (m, k) { m.classList.toggle("on", k === i); });
    etiquetas.forEach(function (e, k) { e.classList.toggle("on", k === i); });
  }
  function meta(i) { return BASE.map(function (b, k) { return k === i ? PICO : b; }); }
  function mover(desde, hasta) {               // el área crece hacia la función activa (320 ms, la del «salto» de marca)
    cancelAnimationFrame(estado.anim);
    if (reducir) { estado.v = hasta; pintar(hasta); return; }
    var t0 = performance.now(), dur = 520;
    (function paso(ahora) {
      var k = Math.min(1, (ahora - t0) / dur), e = ease(k);
      estado.v = desde.map(function (a, n) { return a + (hasta[n] - a) * e; });
      pintar(estado.v);
      if (k < 1) estado.anim = requestAnimationFrame(paso);
    })(t0);
  }
  var et = $("#f-et"), tt = $("#f-t"), dd = $("#f-d"), cita = $(".cita");
  function texto(i) {
    var f = FUNC[i];
    if (reducir || !cita) { et.textContent = f.n; tt.textContent = f.t; dd.textContent = f.d; return; }
    cita.classList.add("sale");
    setTimeout(function () {
      et.textContent = f.n; tt.textContent = f.t; dd.textContent = f.d;
      cita.classList.remove("sale"); cita.classList.add("entra");
      setTimeout(function () { cita.classList.remove("entra"); }, 260);
    }, 160);
  }
  function elegir(i, manual) {
    if (i === estado.i && !manual) return;
    var desde = estado.v.slice(); estado.i = i;
    marcar(i); mover(desde, meta(i)); texto(i);
    if (manual) { clearInterval(estado.timer); if (!estado.pausa) arrancar(); }
  }
  function arrancar() {
    if (reducir || estado.pausa) return;
    clearInterval(estado.timer);
    estado.timer = setInterval(function () { elegir((estado.i + 1) % FUNC.length, false); }, 3800);
  }
  function detener() { clearInterval(estado.timer); }

  /* ---------- Esqueleto de carga: ~700 ms en la portada, y luego aparece con un leve ascenso ---------- */
  var cuerpo = $("#hero-cuerpo");
  function revelarPortada() {
    document.documentElement.classList.remove("cargando");
    if (cuerpo) cuerpo.setAttribute("aria-busy", "false");
    $$(".hero-texto, .hero > *").forEach(function () {});
  }
  if (cuerpo && !reducir) {
    document.documentElement.classList.add("cargando"); cuerpo.setAttribute("aria-busy", "true");
    var listo = function () { setTimeout(revelarPortada, 700); };
    if (document.readyState === "complete") listo(); else window.addEventListener("load", listo);
    setTimeout(revelarPortada, 3000);          // tope de seguridad
  }

  /* ---------- Aparición al desplazar (IntersectionObserver) ---------- */
  var revs = $$(".rev");
  if ("IntersectionObserver" in window && !reducir) {
    document.documentElement.classList.add("con-rev");
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) {
        if (!e.isIntersecting) return;
        io.unobserve(e.target); e.target.classList.add("vis");
        if (e.target.classList.contains("panel-oscuro")) contar(e.target);
      });
    }, { threshold: 0.15 });
    revs.forEach(function (r) {
      $$(":scope > *, .pasos > li, .dos > *, .panel-cols > *, .cifras > li, .faq > *", r).forEach(function (h, k) { h.style.setProperty("--i", k % 8); });
      io.observe(r);
    });
  } else { revs.forEach(function (r) { r.classList.add("vis"); }); }

  /* ---------- Cifras que cuentan desde 0 (900 ms), con números tabulares ---------- */
  var contado = false;
  function contar(panel) {
    if (contado) return; contado = true;
    $$(".cifra", panel).forEach(function (el) {
      var n = parseInt(el.getAttribute("data-n"), 10);
      if (reducir) { el.textContent = n; return; }
      el.textContent = "0"; var t0 = performance.now();
      (function paso(ahora) {
        var k = Math.min(1, (ahora - t0) / 900);
        el.textContent = Math.round(n * ease(k));
        if (k < 1) requestAnimationFrame(paso);
      })(t0);
    });
  }
  if (!("IntersectionObserver" in window) || reducir) $$(".cifra").forEach(function (e) { e.textContent = e.getAttribute("data-n"); });

  /* ---------- Versión y tamaño reales desde el último release, con esqueleto mientras llegan ---------- */
  var REPO = "wilsonrpinillos-star/Ranvi_Asistente_IA";
  function mb(b) { return (b / 1048576).toFixed(1).replace(".", ",") + " MB"; }
  var metas = [$("#meta-mac"), $("#meta-win")].filter(Boolean);
  if (window.fetch && metas.length) {
    metas.forEach(function (m) { m.classList.add("cargando-meta"); m.setAttribute("aria-busy", "true"); });
    var fin = function () { metas.forEach(function (m) { m.classList.remove("cargando-meta"); m.setAttribute("aria-busy", "false"); }); };
    var ctl = ("AbortController" in window) ? new AbortController() : null;
    var corte = setTimeout(function () { if (ctl) ctl.abort(); fin(); }, 6000);
    fetch("https://api.github.com/repos/" + REPO + "/releases/latest", ctl ? { signal: ctl.signal } : {})
      .then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (rel) {
        var v = String(rel.tag_name || "").replace(/^v/, "");
        [["-mac.dmg", "#meta-mac", "#d-mac"], ["-windows-setup.exe", "#meta-win", "#d-win"]].forEach(function (x) {
          var a = (rel.assets || []).filter(function (s) { return s.name.indexOf(x[0]) > -1; })[0];
          if (!a) return;
          $(x[1] + " .meta-t").textContent = "Versión " + v + " · " + mb(a.size);
          $(x[2]).setAttribute("href", a.browser_download_url);
        });
      })
      .catch(function () {})
      .then(function () { clearTimeout(corte); fin(); });
  }

  /* ---------- Arranque del esquema ---------- */
  montarRadar();
  if (radar && !reducir) {
    var pausaBtn = $("#pausa"); pausaBtn.hidden = false;
    pausaBtn.addEventListener("click", function () {
      estado.pausa = !estado.pausa; pausaBtn.setAttribute("aria-pressed", estado.pausa);
      pausaBtn.textContent = estado.pausa ? "Reanudar animación" : "Pausar animación";
      estado.pausa ? detener() : arrancar();
    });
    if (cuerpo) {
      cuerpo.addEventListener("mouseenter", detener);
      cuerpo.addEventListener("mouseleave", function () { if (!estado.pausa) arrancar(); });
      cuerpo.addEventListener("focusin", detener);
      cuerpo.addEventListener("focusout", function () { if (!estado.pausa) arrancar(); });
    }
    document.addEventListener("visibilitychange", function () { document.hidden ? detener() : (!estado.pausa && arrancar()); });
    setTimeout(arrancar, 1200);
  }
})();
