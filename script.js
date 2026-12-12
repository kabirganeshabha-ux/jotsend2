(function () {
  "use strict";

  var form = document.getElementById("polish-form");
  var notes = document.getElementById("notes");
  var charCount = document.getElementById("char-count");
  var polishBtn = document.getElementById("polish-btn");
  var exampleBtn = document.getElementById("example-btn");
  var errorBox = document.getElementById("error");
  var output = document.getElementById("output");
  var copyBtn = document.getElementById("copy-btn");
  var toneBadge = document.getElementById("tone-badge");

  var EMPTY_TEXT = "Your ready-to-send message will appear here.";
  var TONE_LABELS = {
    casual: "Casual (WhatsApp)",
    polite: "Polite (Email)",
    direct: "Short & Direct"
  };
  var EXAMPLE = [
    "- running late tmrw, will reach by 10am",
    "- pls send the sales report b4 the friday mtg",
    "- cant join the client call",
    "- lmk if u need anything from me"
  ].join("\n");

  var message = "";
  var copyTimer = null;

  function updateCount() {
    charCount.textContent = notes.value.length + " / " + notes.maxLength;
  }

  function showError(text) {
    errorBox.textContent = text;
    errorBox.hidden = false;
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.hidden = true;
  }

  function selectedTone() {
    var checked = form.querySelector('input[name="tone"]:checked');
    return checked ? checked.value : "casual";
  }

  function resetCopyButton() {
    clearTimeout(copyTimer);
    copyBtn.textContent = "Copy Text";
    copyBtn.classList.remove("is-copied");
  }

  function showMessage(text, tone) {
    message = text;
    output.textContent = text;
    output.classList.remove("is-empty", "is-fresh");
    void output.offsetWidth; // restart the animation
    output.classList.add("is-fresh");
    toneBadge.textContent = TONE_LABELS[tone] || tone;
    toneBadge.hidden = false;
    copyBtn.disabled = false;
    resetCopyButton();
  }

  function polish() {
    clearError();
    if (!notes.value.trim()) {
      showError("Please jot down a few notes first.");
      notes.focus();
      return;
    }

    polishBtn.disabled = true;
    polishBtn.textContent = "Polishing…";

    fetch("/api/polish", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ notes: notes.value, tone: selectedTone() })
    })
      .then(function (res) {
        return res.json().then(function (data) {
          if (!res.ok) { throw new Error(data.error || "Something went wrong."); }
          return data;
        });
      })
      .then(function (data) { showMessage(data.message, data.tone); })
      .catch(function (err) {
        var offline = err instanceof TypeError;
        showError(offline ? "Can't reach the app. Is `python app.py` still running?" : err.message);
      })
      .then(function () {
        polishBtn.disabled = false;
        polishBtn.textContent = "Polish My Note";
      });
  }

  function fallbackCopy(text) {
    var helper = document.createElement("textarea");
    helper.value = text;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.opacity = "0";
    document.body.appendChild(helper);
    helper.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    document.body.removeChild(helper);
    return ok;
  }

  function markCopied() {
    copyBtn.textContent = "Copied!";
    copyBtn.classList.add("is-copied");
    clearTimeout(copyTimer);
    copyTimer = setTimeout(resetCopyButton, 2000);
  }

  function copyMessage() {
    if (!message) { return; }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(message).then(markCopied, function () {
        if (fallbackCopy(message)) { markCopied(); }
        else { showError("Couldn't copy automatically. Select the text and copy it manually."); }
      });
    } else if (fallbackCopy(message)) {
      markCopied();
    } else {
      showError("Couldn't copy automatically. Select the text and copy it manually.");
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    polish();
  });

  notes.addEventListener("input", function () {
    updateCount();
    clearError();
  });

  notes.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      polish();
    }
  });

  // Re-polish straight away when the tone changes and there is already a result.
  form.querySelectorAll('input[name="tone"]').forEach(function (radio) {
    radio.addEventListener("change", function () {
      if (message && notes.value.trim()) { polish(); }
    });
  });

  exampleBtn.addEventListener("click", function () {
    notes.value = EXAMPLE;
    updateCount();
    clearError();
    notes.focus();
  });

  copyBtn.addEventListener("click", copyMessage);

  output.textContent = EMPTY_TEXT;
  updateCount();
})();
