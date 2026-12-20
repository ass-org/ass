/* Initialize Mermaid diagrams in MkDocs Material with theme sync and pan/zoom lightbox. */
(function () {
  var renderSeq = 0;
  var observerStarted = false;
  var lastScheme = null;

  var lightbox = null;
  var lbStage = null;
  var lbCanvas = null;
  var lbZoomLabel = null;
  var lbState = { scale: 1, x: 0, y: 0, w: 0, h: 0, dragging: false, startX: 0, startY: 0, origX: 0, origY: 0 };

  function currentScheme() {
    return document.body.getAttribute("data-md-color-scheme") === "slate" ? "slate" : "default";
  }

  function themeConfig(scheme) {
    if (scheme === "slate") {
      return {
        theme: "base",
        themeVariables: {
          darkMode: true,
          background: "#1e2129",
          fontFamily: "system-ui, -apple-system, sans-serif",
          fontSize: "14px",
          primaryColor: "#2d3548",
          primaryTextColor: "#eef2ff",
          primaryBorderColor: "#7c8cff",
          secondaryColor: "#252b3b",
          secondaryTextColor: "#e2e8f0",
          secondaryBorderColor: "#64748b",
          tertiaryColor: "#1f2533",
          tertiaryTextColor: "#e2e8f0",
          tertiaryBorderColor: "#475569",
          lineColor: "#94a3b8",
          textColor: "#e2e8f0",
          mainBkg: "#2d3548",
          nodeBkg: "#2d3548",
          nodeBorder: "#7c8cff",
          clusterBkg: "#232836",
          clusterBorder: "#5b6b8c",
          titleColor: "#f8fafc",
          edgeLabelBackground: "#1e2129",
          actorBkg: "#2d3548",
          actorBorder: "#7c8cff",
          actorTextColor: "#f1f5f9",
          actorLineColor: "#64748b",
          signalColor: "#cbd5e1",
          signalTextColor: "#f1f5f9",
          labelBoxBkgColor: "#2d3548",
          labelBoxBorderColor: "#7c8cff",
          labelTextColor: "#f1f5f9",
          noteBkgColor: "#3b3522",
          noteTextColor: "#fef3c7",
          noteBorderColor: "#eab308",
          activationBkgColor: "#374151",
          activationBorderColor: "#94a3b8",
        },
      };
    }
    return {
      theme: "base",
      themeVariables: {
        darkMode: false,
        background: "#f8fafc",
        fontFamily: "system-ui, -apple-system, sans-serif",
        fontSize: "14px",
        primaryColor: "#e0e7ff",
        primaryTextColor: "#1e293b",
        primaryBorderColor: "#4f46e5",
        secondaryColor: "#f1f5f9",
        secondaryTextColor: "#1e293b",
        secondaryBorderColor: "#64748b",
        tertiaryColor: "#f8fafc",
        tertiaryTextColor: "#1e293b",
        tertiaryBorderColor: "#94a3b8",
        lineColor: "#475569",
        textColor: "#1e293b",
        mainBkg: "#e0e7ff",
        nodeBkg: "#e0e7ff",
        nodeBorder: "#4f46e5",
        clusterBkg: "#f1f5f9",
        clusterBorder: "#94a3b8",
        titleColor: "#0f172a",
        edgeLabelBackground: "#f8fafc",
        actorBkg: "#e0e7ff",
        actorBorder: "#4f46e5",
        actorTextColor: "#0f172a",
        actorLineColor: "#64748b",
        signalColor: "#334155",
        signalTextColor: "#0f172a",
        labelBoxBkgColor: "#e0e7ff",
        labelBoxBorderColor: "#4f46e5",
        labelTextColor: "#0f172a",
        noteBkgColor: "#fef9c3",
        noteTextColor: "#422006",
        noteBorderColor: "#ca8a04",
        activationBkgColor: "#e2e8f0",
        activationBorderColor: "#64748b",
      },
    };
  }

  function ensureLightbox() {
    if (lightbox) return;
    lightbox = document.createElement("div");
    lightbox.className = "mermaid-lightbox";
    lightbox.setAttribute("role", "dialog");
    lightbox.setAttribute("aria-modal", "true");
    lightbox.setAttribute("aria-label", "Diagram viewer");

    var bar = document.createElement("div");
    bar.className = "mermaid-lightbox-bar";

    function addBtn(label, title, onClick) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.title = title;
      b.addEventListener("click", onClick);
      bar.appendChild(b);
      return b;
    }

    addBtn("−", "Zoom out", function () { zoomAt(0.8); });
    lbZoomLabel = document.createElement("span");
    lbZoomLabel.className = "mermaid-lightbox-zoom";
    lbZoomLabel.textContent = "100%";
    bar.appendChild(lbZoomLabel);
    addBtn("+", "Zoom in", function () { zoomAt(1.25); });
    addBtn("Fit", "Fit to screen", fitLightbox);
    addBtn("100%", "Reset zoom to 100%", function () {
      lbState.scale = 1;
      centerLightbox();
    });
    addBtn("×", "Close (Esc)", closeLightbox);

    lbStage = document.createElement("div");
    lbStage.className = "mermaid-lightbox-stage";
    lbCanvas = document.createElement("div");
    lbCanvas.className = "mermaid-lightbox-canvas";
    lbStage.appendChild(lbCanvas);

    lightbox.appendChild(bar);
    lightbox.appendChild(lbStage);
    document.body.appendChild(lightbox);

    lbStage.addEventListener("wheel", function (ev) {
      ev.preventDefault();
      var rect = lbStage.getBoundingClientRect();
      var px = ev.clientX - rect.left;
      var py = ev.clientY - rect.top;
      zoomAt(ev.deltaY < 0 ? 1.15 : 1 / 1.15, px, py);
    }, { passive: false });

    lbStage.addEventListener("pointerdown", function (ev) {
      if (ev.button !== 0) return;
      lbState.dragging = true;
      lbState.startX = ev.clientX;
      lbState.startY = ev.clientY;
      lbState.origX = lbState.x;
      lbState.origY = lbState.y;
      lbStage.classList.add("is-dragging");
      lbStage.setPointerCapture(ev.pointerId);
    });

    lbStage.addEventListener("pointermove", function (ev) {
      if (!lbState.dragging) return;
      lbState.x = lbState.origX + (ev.clientX - lbState.startX);
      lbState.y = lbState.origY + (ev.clientY - lbState.startY);
      applyTransform();
    });

    function endDrag(ev) {
      if (!lbState.dragging) return;
      lbState.dragging = false;
      lbStage.classList.remove("is-dragging");
      if (ev.pointerId !== undefined && lbStage.hasPointerCapture(ev.pointerId)) {
        lbStage.releasePointerCapture(ev.pointerId);
      }
    }
    lbStage.addEventListener("pointerup", endDrag);
    lbStage.addEventListener("pointercancel", endDrag);

    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && lightbox.classList.contains("is-open")) {
        closeLightbox();
      }
    });
  }

  function applyTransform() {
    lbCanvas.style.transform =
      "translate(" + lbState.x.toFixed(1) + "px, " + lbState.y.toFixed(1) + "px) scale(" + lbState.scale.toFixed(4) + ")";
    lbZoomLabel.textContent = Math.round(lbState.scale * 100) + "%";
  }

  function centerLightbox() {
    var sw = lbStage.clientWidth;
    var sh = lbStage.clientHeight;
    lbState.x = (sw - lbState.w * lbState.scale) / 2;
    lbState.y = (sh - lbState.h * lbState.scale) / 2;
    applyTransform();
  }

  function fitLightbox() {
    var sw = Math.max(100, lbStage.clientWidth - 48);
    var sh = Math.max(100, lbStage.clientHeight - 48);
    if (lbState.w <= 0 || lbState.h <= 0) return;
    lbState.scale = Math.min(sw / lbState.w, sh / lbState.h, 2);
    centerLightbox();
  }

  function zoomAt(factor, px, py) {
    var oldScale = lbState.scale;
    var nextScale = Math.min(6, Math.max(0.15, oldScale * factor));
    var cx = px !== undefined ? px : lbStage.clientWidth / 2;
    var cy = py !== undefined ? py : lbStage.clientHeight / 2;
    var ratio = nextScale / oldScale;
    lbState.x = cx - (cx - lbState.x) * ratio;
    lbState.y = cy - (cy - lbState.y) * ratio;
    lbState.scale = nextScale;
    applyTransform();
  }

  function openLightbox(svgEl) {
    ensureLightbox();
    var clone = svgEl.cloneNode(true);
    clone.removeAttribute("style");
    lbCanvas.innerHTML = "";
    lbCanvas.appendChild(clone);
    lightbox.classList.add("is-open");
    document.body.style.overflow = "hidden";

    var vb = clone.viewBox && clone.viewBox.baseVal;
    if (vb && vb.width > 0 && vb.height > 0) {
      lbState.w = vb.width;
      lbState.h = vb.height;
      clone.setAttribute("width", String(vb.width));
      clone.setAttribute("height", String(vb.height));
    } else {
      var rect = clone.getBoundingClientRect();
      lbState.w = rect.width || 800;
      lbState.h = rect.height || 600;
    }
    fitLightbox();
  }

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove("is-open");
    lbCanvas.innerHTML = "";
    document.body.style.overflow = "";
  }

  function renderAllDiagrams() {
    if (typeof mermaid === "undefined") return;
    var scheme = currentScheme();
    lastScheme = scheme;
    var cfg = themeConfig(scheme);
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "loose",
      theme: cfg.theme,
      themeVariables: cfg.themeVariables,
      flowchart: { useMaxWidth: false, htmlLabels: true },
      sequence: { useMaxWidth: false },
    });

    var nodes = document.querySelectorAll(".mermaid, .mermaid-wrap");
    nodes.forEach(function (node) {
      var wrap = node.classList.contains("mermaid-wrap") ? node : null;
      var source = node.getAttribute("data-mermaid-source");
      if (!source) {
        source = (node.textContent || "").trim();
        if (!source) return;
        node.setAttribute("data-mermaid-source", source);
      }

      if (!wrap) {
        wrap = document.createElement("div");
        wrap.className = "mermaid-wrap";
        wrap.setAttribute("data-mermaid-source", source);
        node.parentNode.replaceChild(wrap, node);
      }

      var id = "mermaid-svg-" + ++renderSeq;
      mermaid.render(id, source).then(function (result) {
        wrap.innerHTML = "";
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mermaid-zoom-btn";
        btn.textContent = "Zoom";
        btn.title = "Open zoomable diagram viewer";
        wrap.appendChild(btn);

        var holder = document.createElement("div");
        holder.innerHTML = result.svg;
        var svg = holder.querySelector("svg");
        if (svg) {
          svg.removeAttribute("style");
          var vb = svg.viewBox && svg.viewBox.baseVal;
          if (vb && vb.width > 0 && vb.height > 0) {
            svg.setAttribute("width", String(Math.ceil(vb.width)));
            svg.setAttribute("height", String(Math.ceil(vb.height)));
          }
          wrap.appendChild(svg);
          if (typeof result.bindFunctions === "function") {
            result.bindFunctions(svg);
          }
          btn.addEventListener("click", function (ev) {
            ev.stopPropagation();
            openLightbox(svg);
          });
          wrap.onclick = function () {
            openLightbox(svg);
          };
        }
      });
    });
  }

  function startObserver() {
    if (observerStarted) return;
    observerStarted = true;
    var obs = new MutationObserver(function () {
      var scheme = currentScheme();
      if (scheme !== lastScheme) {
        renderAllDiagrams();
      }
    });
    obs.observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(function () {
      startObserver();
      renderAllDiagrams();
    });
  } else {
    document.addEventListener("DOMContentLoaded", function () {
      startObserver();
      renderAllDiagrams();
    });
  }
})();
