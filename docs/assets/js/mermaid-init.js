/* Initialize Mermaid diagrams inside MkDocs Material pages. */
document$.subscribe(function () {
  if (typeof mermaid !== "undefined") {
    var scheme = document.body.getAttribute("data-md-color-scheme");
    mermaid.initialize({
      startOnLoad: false,
      theme: scheme === "slate" ? "dark" : "default",
    });
    mermaid.run({ querySelector: ".mermaid" });
  }
});
