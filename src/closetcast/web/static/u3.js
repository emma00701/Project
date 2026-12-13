// U3 pages (Today, Occasions). Loaded from those pages only; no inline scripts (CSP).
// 1. A form marked data-busy disables its buttons while its AI request runs and says
//    so in its status region (FD 2.3: "Choosing your outfit…").
// 2. A textarea marked data-counter shows how many characters are used.
// Without this script the forms still submit and the server checks every limit.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!form || !form.hasAttribute || !form.hasAttribute("data-busy")) {
    return;
  }
  var status = form.querySelector("[data-busy-status]");
  if (status) {
    status.textContent = form.getAttribute("data-busy");
  }
  // After the browser has collected the form's values.
  window.setTimeout(function () {
    form.querySelectorAll("button[type='submit']").forEach(function (button) {
      button.disabled = true;
    });
  }, 0);
});

function updateCounter(field) {
  var hint = document.getElementById(field.id + "-hint");
  var text = hint && hint.querySelector("[data-counter-text]");
  if (!text) {
    return;
  }
  var max = field.getAttribute("maxlength");
  text.textContent = field.value.length.toLocaleString() + " of " +
    Number(max).toLocaleString() + " characters used.";
}

document.addEventListener("input", function (event) {
  if (event.target && event.target.hasAttribute && event.target.hasAttribute("data-counter")) {
    updateCounter(event.target);
  }
});

document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("textarea[data-counter]").forEach(updateCounter);
});
