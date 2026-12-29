// Runs before the first paint, so the page never flashes in another theme. The rest is in src/theme.ts.
// It's a file of its own because the server's content security policy blocks scripts inside the page.
try {
  document.documentElement.dataset.theme = localStorage.getItem("paperlens-theme") ?? "lunar";
} catch {
  document.documentElement.dataset.theme = "lunar"; // the browser doesn't allow storage
}
