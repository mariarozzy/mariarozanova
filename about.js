// About page: the greeting types itself out, then paragraphs fade up one after another as they scroll into view.
// Skipped entirely for visitors who prefer reduced motion, or if the browser
// can't do it — the text is simply there from the start.
(function () {
  var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (calm) return;

  // Typewriter greeting: one letter at a time with a blinking cursor.
  var greet = document.querySelector('.intro-greeting');
  if (greet) {
    var text = greet.textContent.trim();
    greet.innerHTML = '<span class="sr-only"></span><span aria-hidden="true"></span>';
    greet.firstChild.textContent = text;
    var box = greet.lastChild;
    var chars = text.split('').map(function (c) {
      var s = document.createElement('span');
      s.className = 'ch';
      s.textContent = c;
      box.appendChild(s);
      return s;
    });
    var caret = document.createElement('span');
    caret.className = 'caret';
    box.insertBefore(caret, chars[0]);
    var i = 0;
    setTimeout(function type() {
      if (i < chars.length) {
        chars[i].classList.add('on');
        chars[i].after(caret);
        i++;
        setTimeout(type, 110 + Math.random() * 70);
      } else {
        setTimeout(function () { caret.remove(); }, 1600);
      }
    }, 500);
  }

  if (!('IntersectionObserver' in window)) return;

  var items = document.querySelectorAll('.about-text > p:not(.intro-greeting), .about-text > .label');
  if (!items.length) return;
  document.documentElement.classList.add('js');

  var delay = 0;
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      var el = entry.target;
      el.style.transitionDelay = delay + 'ms';
      delay += 140;
      setTimeout(function () { delay = Math.max(0, delay - 140); }, 900);
      el.classList.add('in');
      io.unobserve(el);
    });
  }, { threshold: 0.12 });

  items.forEach(function (el) { el.classList.add('rv'); io.observe(el); });
})();
