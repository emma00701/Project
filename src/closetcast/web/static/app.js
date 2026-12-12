// ClosetCast client script. No inline scripts are used anywhere (CSP script-src 'self').
// After HTMX puts an alert into the alert area, move keyboard focus to it so keyboard
// and screen-reader users notice it (WCAG 2.1: 3.3.1, 4.1.3).
document.addEventListener("htmx:afterSwap", function (event) {
  var target = event.detail && event.detail.target;
  if (!target || target.id !== "alerts") {
    return;
  }
  var alert = target.querySelector("[role='alert']");
  if (alert) {
    alert.setAttribute("tabindex", "-1");
    alert.focus();
  }
});

// Item form: suggest types that fit the chosen category. Without this script, the
// suggestions of the first category stay, and any text can still be typed.
document.addEventListener("change", function (event) {
  if (!event.target || event.target.id !== "item-category") {
    return;
  }
  var input = document.getElementById("item-subcategory");
  if (input && event.target.value) {
    input.setAttribute("list", "subcategories-" + event.target.value);
  }
});
