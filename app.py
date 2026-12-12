"""JotSend - turn messy notes into polished, ready-to-send messages.

Run:   python app.py
Open:  http://127.0.0.1:5000

Uses only Flask and the Python standard library. No AI APIs, no keys.
"""
import re

from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

MAX_CHARS = 5000
TONES = ("casual", "polite", "direct")

# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------

# Leading list markers: "-", "*", "•", "1.", "2)", "a)", "[ ]", "[x]" ...
BULLET_RE = re.compile(
    r"^\s*(?:[-*•·▪◦‣–—>~]+\s*|\+\s+|\(?\d{1,3}[.)]\s+|\(?[A-Za-z]\)\s+|\[[ xX]?\]\s*)"
)

# Shorthand that is expanded for every tone.
SHORTHAND = {
    "pls": "please", "plz": "please", "thx": "thanks", "tnx": "thanks",
    "thnks": "thanks", "ty": "thank you", "u": "you", "ur": "your",
    "r": "are", "tmrw": "tomorrow", "tmr": "tomorrow", "tmw": "tomorrow",
    "2moro": "tomorrow", "2day": "today", "tdy": "today", "yday": "yesterday",
    "b4": "before", "bc": "because", "cuz": "because", "coz": "because",
    "abt": "about", "msg": "message", "msgs": "messages", "mtg": "meeting",
    "appt": "appointment", "asap": "ASAP", "fyi": "FYI", "eta": "ETA",
    "eod": "end of day", "eow": "end of week", "btw": "by the way",
    "idk": "I don't know", "imo": "in my opinion", "lmk": "let me know",
    "omw": "on my way", "nvm": "never mind", "ppl": "people",
    "dept": "department", "rn": "right now", "thru": "through",
    "tho": "though", "gr8": "great", "wk": "week", "wks": "weeks",
    "hr": "hour", "hrs": "hours", "yr": "year", "yrs": "years",
    "acct": "account", "amt": "amount", "qty": "quantity",
    "approx": "approximately", "mgr": "manager", "mgmt": "management",
    "pkg": "package", "addr": "address", "sry": "sorry",
    # missing apostrophes
    "dont": "don't", "doesnt": "doesn't", "didnt": "didn't", "cant": "can't",
    "wont": "won't", "isnt": "isn't", "arent": "aren't", "wasnt": "wasn't",
    "werent": "weren't", "shouldnt": "shouldn't", "couldnt": "couldn't",
    "wouldnt": "wouldn't", "havent": "haven't", "hasnt": "hasn't",
    "im": "I'm", "ive": "I've", "thats": "that's", "whats": "what's",
    "theres": "there's", "heres": "here's", "youre": "you're",
    "theyre": "they're", "weve": "we've", "youve": "you've",
}

# Slang that is fine on WhatsApp but expanded for the other tones.
INFORMAL = {
    "gonna": "going to", "wanna": "want to", "gotta": "have to",
    "kinda": "kind of", "ya": "you", "yeah": "yes", "yep": "yes",
    "nope": "no",
}

PROPER_NOUNS = [
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday", "january", "february", "april", "june", "july", "august",
    "september", "october", "november", "december",
]

# Used by the casual tone to sound relaxed.
CONTRACTIONS = [
    (r"\bI am\b", "I'm"), (r"\bI will\b", "I'll"), (r"\bI have\b(?! to)", "I've"),
    (r"\bdo not\b", "don't"), (r"\bdoes not\b", "doesn't"),
    (r"\bdid not\b", "didn't"), (r"\bcan ?not\b", "can't"),
    (r"\bwill not\b", "won't"), (r"\bis not\b", "isn't"),
    (r"\bare not\b", "aren't"), (r"\bit is\b", "it's"),
    (r"\bthat is\b", "that's"), (r"\bwe are\b", "we're"),
    (r"\bwe will\b", "we'll"), (r"\byou are\b", "you're"),
    (r"\blet us\b", "let's"),
]

# Filler removed by the Short & Direct tone (longest phrases first).
FILLER_RE = re.compile(
    r"\b(?:i just wanted to say that|i just wanted to|i wanted to say that|"
    r"i feel like|i think that|i think|i guess|kind of|sort of|a little bit|"
    r"a bit|basically|actually|literally|honestly|really|very|just|please|"
    r"kindly)\b[ ,]*",
    re.IGNORECASE,
)

# Commands the Polite tone turns into "Could you please ...?"
IMPERATIVES = {
    "send", "share", "call", "review", "check", "confirm", "update",
    "schedule", "bring", "forward", "remind", "let", "tell", "ask", "fix",
    "finish", "complete", "submit", "prepare", "reply", "respond", "give",
    "add", "remove", "join", "approve", "arrange", "provide", "attach",
    "get", "make", "take", "pick", "buy", "order", "print", "upload",
    "download", "cancel", "reschedule", "move", "resend", "verify",
}

WH_WORDS = {"who", "what", "where", "why", "how", "which", "whose"}
AUX_WORDS = {
    "can", "could", "would", "should", "will", "shall", "is", "are", "am",
    "do", "does", "did", "was", "were", "may", "might",
}
SUBJECTS = {
    "you", "we", "i", "they", "he", "she", "it", "someone", "anyone",
    "everyone", "there",
}


def _word_map_regex(mapping):
    keys = sorted(mapping, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(map(re.escape, keys)) + r")\b", re.IGNORECASE)


SHORTHAND_RE = _word_map_regex(SHORTHAND)
INFORMAL_RE = _word_map_regex(INFORMAL)
PROPER_RE = re.compile(r"\b(" + "|".join(PROPER_NOUNS) + r")\b", re.IGNORECASE)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def split_points(text):
    """Break the raw note into separate points, one per bullet or line."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\s+[•▪◦‣]\s+", "\n", text)   # bullets typed on one line
    text = re.sub(r"\s*;\s*", "\n", text)          # "a; b; c"
    points = []
    for line in text.split("\n"):
        previous = None
        while previous != line:                    # e.g. "- [ ] 1. task"
            previous = line
            line = BULLET_RE.sub("", line, count=1)
        line = line.strip()
        if line:
            points.append(line)
    return points


def is_question(point):
    if point.endswith("?"):
        return True
    words = re.findall(r"[A-Za-z']+", point.lower())
    if not words:
        return False
    first = words[0]
    second = words[1] if len(words) > 1 else ""
    if first in WH_WORDS and second not in ("to", "a", "an"):
        return True
    if first == "when" and second in AUX_WORDS:
        return True
    return first in AUX_WORDS and second in SUBJECTS


def clean_point(point, tone):
    """Tidy one point: spacing, shorthand, apostrophes, names, times."""
    p = re.sub(r"\s+", " ", point).strip()
    p = re.sub(r"\bw/o\b", "without", p, flags=re.IGNORECASE)
    p = re.sub(r"\bw/\s*", "with ", p, flags=re.IGNORECASE)
    p = re.sub(r"\bb/c\b", "because", p, flags=re.IGNORECASE)
    p = re.sub(r"\s*&\s*", " and ", p)
    p = SHORTHAND_RE.sub(lambda m: SHORTHAND[m.group(1).lower()], p)
    if tone != "casual":
        p = INFORMAL_RE.sub(lambda m: INFORMAL[m.group(1).lower()], p)
    p = re.sub(r"\bi\b(?!\.e)", "I", p)                       # i -> I
    p = PROPER_RE.sub(lambda m: m.group(1).capitalize(), p)   # friday -> Friday
    p = re.sub(                                               # 3pm -> 3 PM
        r"\b(\d{1,2}(?::\d{2})?)\s*([ap])\.?m\b\.?",
        lambda m: m.group(1) + " " + m.group(2).upper() + "M",
        p, flags=re.IGNORECASE,
    )
    p = re.sub(r"\s+([,.!?;:])", r"\1", p)                    # "word ," -> "word,"
    p = re.sub(r",(?=[^\s\d])", ", ", p)                      # "a,b" -> "a, b"
    p = re.sub(r"([!?.,])\1+", r"\1", p)                      # "!!!" -> "!"
    keep_question = p.rstrip(" .,;:!").endswith("?") or p.endswith("?")
    p = p.rstrip(" .,;:!?")
    if keep_question and p:
        p += "?"
    return p.strip()


def add_missing_subject(p):
    """'need the file' -> 'I need the file'."""
    if is_question(p):
        return p
    if re.match(r"^(need|want|wanted|will|won't|can't|cannot|have to|had to)\b", p, re.IGNORECASE):
        return "I " + p[0].lower() + p[1:]
    if re.match(r"^(am|going to|running late|on my way)\b", p, re.IGNORECASE):
        if p.lower().startswith("am "):
            return "I " + p[0].lower() + p[1:]
        return "I am " + p[0].lower() + p[1:]
    return p


def make_polite(p):
    """'send the report' -> 'Could you please send the report?'."""
    if is_question(p):
        return p
    m = re.match(r"^(?:please\s+|kindly\s+)?([A-Za-z]+)\b(.*)$", p, re.IGNORECASE | re.DOTALL)
    if m and m.group(1).lower() in IMPERATIVES:
        rest = re.sub(r",?\s*\bplease\b", "", m.group(2), flags=re.IGNORECASE).rstrip()
        return "Could you please " + m.group(1).lower() + rest + "?"
    return p


def make_direct(p):
    trimmed = FILLER_RE.sub("", p)
    trimmed = re.sub(r"\s+", " ", trimmed)
    trimmed = re.sub(r"\s+([,.!?])", r"\1", trimmed).strip(" ,")
    return trimmed or p


def make_casual(p):
    for pattern, replacement in CONTRACTIONS:
        p = re.sub(pattern, replacement, p, flags=re.IGNORECASE)
    return p


def finish_sentence(p):
    """Capital first letter and the right closing punctuation."""
    if p and p[0].isalpha():
        p = p[0].upper() + p[1:]
    if p.endswith("?"):
        return p
    if is_question(p):
        return p + "?"
    if p and (p[-1].isalnum() or p[-1] in ")\"'%]"):
        return p + "."
    return p


# --------------------------------------------------------------------------
# The formatter
# --------------------------------------------------------------------------

def polish(text, tone):
    sentences = []
    for raw in split_points(text):
        p = clean_point(raw, tone)
        if not p:
            continue
        p = add_missing_subject(p)
        if tone == "polite":
            p = make_polite(p)
        elif tone == "direct":
            p = make_direct(p)
        else:
            p = make_casual(p)
        p = finish_sentence(p)
        if p:
            sentences.append(p)

    if not sentences:
        return ""

    if tone == "casual":
        body = " ".join(sentences) if len(sentences) <= 3 else "\n".join(sentences)
        return "Hey! 👋\n\n" + body + "\n\nThanks! 🙌"

    if tone == "polite":
        if len(sentences) <= 3:
            body = " ".join(sentences)
        else:
            body = "I wanted to share a few points:\n\n" + "\n".join("• " + s for s in sentences)
        return (
            "Hi,\n\nI hope you're doing well.\n\n" + body +
            "\n\nPlease let me know if you have any questions.\n\nThank you!"
        )

    return "\n".join(sentences)   # short & direct: no greeting, no sign-off


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------

PAGE = r'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>JotSend – Messy notes in, polished message out</title>
  <meta name="description" content="Turn rough bullet points into a ready-to-send message in one click.">
  <style>
/* JotSend – yellow & black, high contrast */
:root {
  --yellow: #FFD60A;
  --yellow-soft: #FFF3B0;
  --black: #121215;
  --bg: #F8F9FA;
  --white: #FFFFFF;
  --grey: #55555E;
  --red: #B00020;
  --border: 3px solid var(--black);
  --radius: 24px;
  --shadow: 6px 6px 0 var(--black);
  --font: "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif;
}

*, *::before, *::after { box-sizing: border-box; }

html { font-size: 18px; }

body {
  margin: 0;
  min-height: 100vh;
  font-family: var(--font);
  line-height: 1.55;
  color: var(--black);
  background: var(--bg);
  position: relative;
  overflow-x: hidden;
}

/* Clear keyboard focus everywhere */
:focus-visible {
  outline: 4px solid var(--black);
  outline-offset: 3px;
  box-shadow: 0 0 0 3px var(--yellow);
}

/* ---------- Decorative background shapes ---------- */
.shapes { position: absolute; inset: 0; overflow: hidden; pointer-events: none; z-index: 0; }
.shape { position: absolute; display: block; }
.shape-circle {
  width: 340px; height: 340px; border-radius: 50%;
  background: var(--yellow); top: -130px; right: -90px;
}
.shape-ring {
  width: 180px; height: 180px; border-radius: 50%;
  border: 22px solid var(--black); opacity: .07; bottom: 60px; left: -70px;
}
.shape-dots {
  width: 170px; height: 170px; top: 250px; right: 6%;
  background-image: radial-gradient(var(--black) 2.5px, transparent 3px);
  background-size: 20px 20px; opacity: .16;
}
.shape-bar {
  width: 260px; height: 46px; border-radius: 999px;
  background: var(--yellow); opacity: .55; bottom: 150px; right: -70px;
  transform: rotate(-18deg);
}

/* ---------- Header ---------- */
.site-header, .layout, .site-footer { position: relative; z-index: 1; }

.site-header {
  max-width: 1160px; margin: 0 auto; padding: 44px 24px 12px;
}
.logo {
  display: inline-flex; align-items: center; gap: 10px;
  margin: 0 0 22px; padding: 6px 18px 6px 8px;
  font-size: 1.15rem; font-weight: 800; letter-spacing: -.01em;
  background: var(--white); border: var(--border); border-radius: 999px;
}
.logo-mark {
  display: grid; place-items: center; width: 34px; height: 34px;
  background: var(--yellow); border: 2px solid var(--black); border-radius: 50%;
  font-size: 1.05rem;
}
h1 {
  margin: 0; max-width: 16ch;
  font-size: clamp(2.3rem, 6vw, 4rem); font-weight: 900;
  line-height: 1.2; letter-spacing: -.035em;
}
h1 mark {
  background: var(--yellow); color: var(--black);
  padding: 0 .14em; border-radius: 12px;
  -webkit-box-decoration-break: clone; box-decoration-break: clone;
}
.tagline { margin: 18px 0 0; max-width: 46ch; font-size: 1.2rem; color: var(--grey); }

/* ---------- Layout ---------- */
.layout {
  max-width: 1160px; margin: 0 auto; padding: 32px 24px 24px;
  display: grid; gap: 32px; grid-template-columns: 1fr;
}
@media (min-width: 900px) {
  .layout { grid-template-columns: 1fr 1fr; align-items: start; }
}

.card {
  background: var(--white); border: var(--border);
  border-radius: var(--radius); box-shadow: var(--shadow);
  padding: 28px; min-width: 0;
}
.card-output { display: flex; flex-direction: column; background: var(--yellow); }

.card-head {
  display: flex; align-items: center; justify-content: space-between;
  gap: 12px; flex-wrap: wrap; margin-bottom: 14px;
}
h2 { margin: 0; font-size: 1.45rem; font-weight: 800; letter-spacing: -.02em; }

.link-btn {
  font: inherit; font-size: .9rem; font-weight: 700; color: var(--black);
  background: none; border: 0; padding: 6px 8px; border-radius: 999px;
  text-decoration: underline; text-decoration-thickness: 3px;
  text-decoration-color: var(--yellow); text-underline-offset: 4px; cursor: pointer;
}
.link-btn:hover { background: var(--yellow-soft); }

/* ---------- Textarea ---------- */
textarea {
  display: block; width: 100%; min-height: 230px; resize: vertical;
  font: inherit; font-size: 1.1rem; line-height: 1.6; color: var(--black);
  background: var(--bg); border: var(--border); border-radius: 18px;
  padding: 16px 18px;
}
textarea::placeholder { color: #6B6B75; }
textarea:focus-visible { background: var(--white); }

.field-foot {
  display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap;
  margin-top: 8px; font-size: .85rem; color: var(--grey);
}

/* ---------- Tone pills ---------- */
.tones { border: 0; margin: 22px 0 0; padding: 0; min-width: 0; }
.tones legend { padding: 0; margin-bottom: 10px; font-size: 1rem; font-weight: 800; }
.pill-row { display: flex; flex-wrap: wrap; gap: 10px; }

.pill { position: relative; cursor: pointer; }
.pill input {
  position: absolute; opacity: 0; width: 100%; height: 100%;
  inset: 0; margin: 0; cursor: pointer;
}
.pill span {
  display: inline-block; padding: 10px 20px;
  font-size: 1rem; font-weight: 700; white-space: nowrap;
  background: var(--white); border: var(--border); border-radius: 999px;
  transition: background .15s, transform .15s, box-shadow .15s;
}
.pill:hover span { background: var(--yellow-soft); }
.pill input:checked + span {
  background: var(--yellow); box-shadow: 3px 3px 0 var(--black);
  transform: translate(-1px, -1px);
}
.pill input:focus-visible + span {
  outline: 4px solid var(--black); outline-offset: 3px;
}

/* ---------- Buttons ---------- */
.btn {
  display: inline-flex; align-items: center; justify-content: center;
  width: 100%; margin-top: 24px; padding: 16px 28px;
  font: inherit; font-size: 1.2rem; font-weight: 900; letter-spacing: -.01em;
  border: var(--border); border-radius: 999px; cursor: pointer;
  transition: transform .12s, box-shadow .12s, background .15s;
}
.btn-primary { background: var(--yellow); color: var(--black); box-shadow: 4px 4px 0 var(--black); }
.btn-dark { background: var(--black); color: var(--yellow); box-shadow: 4px 4px 0 rgba(18, 18, 21, .35); }
.btn:hover:not(:disabled) { transform: translate(-2px, -2px); box-shadow: 6px 6px 0 var(--black); }
.btn:active:not(:disabled) { transform: translate(2px, 2px); box-shadow: 1px 1px 0 var(--black); }
.btn:disabled { opacity: .45; cursor: not-allowed; }
.btn-dark.is-copied { background: var(--white); color: var(--black); }
.btn-dark:focus-visible { box-shadow: 0 0 0 3px var(--white); }

/* ---------- Output ---------- */
.output {
  flex: 1; min-height: 300px; padding: 18px 20px;
  font-size: 1.15rem; line-height: 1.65;
  white-space: pre-wrap; overflow-wrap: anywhere;
  background: var(--white); border: var(--border); border-radius: 18px;
  display: block; width: 100%; font-family: inherit; color: inherit; resize: vertical;
}
.output::placeholder { color: var(--grey); font-style: italic; opacity: 1; }
.output:focus-visible { outline: 3px solid var(--black); outline-offset: 3px; }
.edit-hint { margin: 10px 2px 0; font-size: .95rem; font-weight: 600; }
.output.is-fresh { animation: pop .35s ease-out; }
@keyframes pop {
  from { transform: scale(.985); opacity: .4; }
  to { transform: scale(1); opacity: 1; }
}

.badge {
  padding: 4px 14px; font-size: .8rem; font-weight: 800;
  background: var(--black); color: var(--yellow); border-radius: 999px;
}

.error {
  margin: 18px 0 0; padding: 10px 16px; font-weight: 700; color: var(--red);
  background: #FFECEF; border: 2px solid var(--red); border-radius: 14px;
}

.site-footer {
  max-width: 1160px; margin: 0 auto; padding: 16px 24px 48px;
  font-size: .9rem; color: var(--grey);
}

[hidden] { display: none !important; }

@media (max-width: 899px) {
  .shape-dots { display: none; }
  .shape-circle { width: 220px; height: 220px; top: -120px; right: -90px; }
}

@media (max-width: 520px) {
  html { font-size: 17px; }
  .card { padding: 20px; box-shadow: 4px 4px 0 var(--black); }
  .pill span { padding: 9px 16px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
  
.phone-label { display: block; margin: 20px 0 6px; font-weight: 800; }
.phone-input {
  width: 100%; font: inherit; font-size: 1.1rem; padding: 12px 16px;
  background: var(--white); border: var(--border); border-radius: 999px;
}
.btn-wa { background: #25D366; color: var(--black); box-shadow: 4px 4px 0 var(--black); margin-top: 14px; }
  </style>
</head>
<body>
  <div class="shapes" aria-hidden="true">
    <span class="shape shape-circle"></span>
    <span class="shape shape-ring"></span>
    <span class="shape shape-dots"></span>
    <span class="shape shape-bar"></span>
  </div>

  <header class="site-header">
    <p class="logo"><span class="logo-mark" aria-hidden="true">✎</span>JotSend</p>
    <h1>Messy notes in. <mark>Polished message</mark> out.</h1>
    <p class="tagline">Paste your rough bullet points, pick a tone, and send it with confidence.</p>
  </header>

  <main class="layout">
    <section class="card" aria-labelledby="input-title">
      <form id="polish-form" novalidate>
        <div class="card-head">
          <h2 id="input-title"><label for="notes">Jot your messy notes</label></h2>
          <button type="button" class="link-btn" id="example-btn">Try an example</button>
        </div>

        <textarea id="notes" name="notes" rows="9" maxlength="{{ max_chars }}"
          placeholder="- running late tmrw&#10;- pls send the report by 3pm&#10;- cant join the friday mtg"
          aria-describedby="notes-help"></textarea>
        <div class="field-foot">
          <span id="notes-help">One point per line works best. Ctrl + Enter to polish.</span>
          <span id="char-count">0 / {{ max_chars }}</span>
        </div>

        <fieldset class="tones">
          <legend>Choose a tone</legend>
          <div class="pill-row">
            <label class="pill">
              <input type="radio" name="tone" value="casual" checked>
              <span>Casual (WhatsApp)</span>
            </label>
            <label class="pill">
              <input type="radio" name="tone" value="polite">
              <span>Polite (Email)</span>
            </label>
            <label class="pill">
              <input type="radio" name="tone" value="direct">
              <span>Short &amp; Direct</span>
            </label>
          </div>
        </fieldset>

        <p class="error" id="error" role="alert" hidden></p>

        <button type="submit" class="btn btn-primary" id="polish-btn">Polish My Note</button>
      </form>
    </section>

    <section class="card card-output" aria-labelledby="output-title">
      <div class="card-head">
        <h2 id="output-title">Your polished message</h2>
        <span class="badge" id="tone-badge" hidden></span>
      </div>

      <textarea class="output" id="output" aria-labelledby="output-title" aria-describedby="edit-hint" placeholder="Your ready-to-send message will appear here." spellcheck="true" readonly></textarea>
      <p class="edit-hint" id="edit-hint" hidden>✏️ Click the message to edit it before you copy.</p>

      <button type="button" class="btn btn-dark" id="copy-btn" disabled>Copy Text</button>

      <label class="phone-label" for="phone">WhatsApp number</label>
      <input type="tel" id="phone" class="phone-input" inputmode="tel"
             placeholder="e.g. 98765 43210 or +91 98765 43210" autocomplete="tel">
      <button type="button" class="btn btn-wa" id="wa-btn" disabled>Send on WhatsApp</button>
    </section>
  </main>

  <footer class="site-footer">Runs entirely on your computer. No AI keys, nothing leaves this machine.</footer>

  <script>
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
  var phone = document.getElementById("phone");
  var waBtn = document.getElementById("wa-btn");
  var DEFAULT_CC = "91"; // India. Change this for another country.

  var editHint = document.getElementById("edit-hint");
  var TONE_LABELS = {
    casual: "Casual (WhatsApp)",
    polite: "Polite (Email)",
    direct: "Short & Direct"
  };
  var EXAMPLES = [
    "- running late tmrw, will reach by 10am\n- pls send the sales report b4 the friday mtg\n- cant join the client call\n- lmk if u need anything from me",
    "- bday dinner saturday 8pm at my place\n- pls bring ur own drinks\n- lmk by thursday if u r coming",
    "- not feeling well today\n- cant come to office\n- will check emails from home\n- back tmrw hopefully",
    "- thx for the interview yesterday\n- really liked the team\n- pls let me know next steps",
    "- rent will be 2 days late this month\n- salary got delayed\n- will pay by the 7th for sure",
    "- need the project files asap\n- deadline is wednesday\n- pls share the drive link",
    "- cant make it to class tmrw\n- have a doctor appt\n- can u send me the notes",
    "- parcel arrived damaged\n- the box was open\n- i want a refund or replacement\n- my order number is 48213",
    "- mtg moved to 4pm thursday\n- same room\n- pls bring the budget sheet",
    "- flight lands at 6am sunday\n- can u pick me up\n- will msg when i land"
  ];
  var lastExample = -1;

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
    output.value = text;
    output.readOnly = false;
    editHint.hidden = false;
    output.classList.remove("is-fresh");
    void output.offsetWidth; // restart the animation
    output.classList.add("is-fresh");
    toneBadge.textContent = TONE_LABELS[tone] || tone;
    toneBadge.hidden = false;
    copyBtn.disabled = false;
    resetCopyButton();
    updateWa();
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

  function waNumber() {
    var d = phone.value.replace(/\D/g, "").replace(/^0+/, "");
    if (d.length === 10) { d = DEFAULT_CC + d; }
    return d;
  }

  function updateWa() {
    waBtn.disabled = !message.trim();
  }

  function sendWhatsApp() {
    var n = waNumber();
    if (n.length < 11 || n.length > 15) {
      showError("Enter a valid WhatsApp number, with country code if it isn't Indian.");
      phone.focus();
      return;
    }
    clearError();
    window.open("https://wa.me/" + n + "?text=" + encodeURIComponent(message),
                "_blank", "noopener");
  }

  waBtn.addEventListener("click", sendWhatsApp);
  phone.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { e.preventDefault(); sendWhatsApp(); }
  });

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
    var pick;
    do {
      pick = Math.floor(Math.random() * EXAMPLES.length);
    } while (pick === lastExample);
    lastExample = pick;
    notes.value = EXAMPLES[pick];
    updateCount();
    clearError();
    notes.focus();
  });

  copyBtn.addEventListener("click", copyMessage);

  // The polished message is editable: keep Copy Text in sync with what is typed.
  output.addEventListener("input", function () {
    message = output.value;
    copyBtn.disabled = !message.trim();
    resetCopyButton();
    clearError();
    updateWa();
  });

  updateCount();
})();
  </script>
</body>
</html>
'''


@app.route("/")
def index():
    return render_template_string(PAGE, max_chars=MAX_CHARS)


@app.route("/api/polish", methods=["POST"])
def api_polish():
    data = request.get_json(silent=True) or {}
    notes = data.get("notes", "")
    tone = data.get("tone", "casual")

    if not isinstance(notes, str) or not notes.strip():
        return jsonify(error="Please jot down a few notes first."), 400
    if len(notes) > MAX_CHARS:
        return jsonify(error="That note is too long. Keep it under %d characters." % MAX_CHARS), 400
    if tone not in TONES:
        return jsonify(error="Unknown tone."), 400

    message = polish(notes, tone)
    if not message:
        return jsonify(error="I couldn't find any words to polish. Try adding some text."), 400
    return jsonify(message=message, tone=tone)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)


