document.addEventListener('DOMContentLoaded', function () {
  var dataEl = document.getElementById('designData');
  var items = {};
  if (dataEl) {
    try { items = JSON.parse(dataEl.textContent); } catch (e) { items = {}; }
  }

  // Viewer — click a piece to page through its slides, or play a reel.
  var viewer = document.createElement('div');
  viewer.className = 'dviewer';
  viewer.innerHTML =
    '<button class="dviewer-btn dviewer-close" type="button" aria-label="Close">&times;</button>' +
    '<button class="dviewer-btn dviewer-prev" type="button" aria-label="Previous">&#8249;</button>' +
    '<button class="dviewer-btn dviewer-next" type="button" aria-label="Next">&#8250;</button>' +
    '<div class="dviewer-stage"></div>' +
    '<div class="dviewer-cap"><span class="dviewer-title"></span><span class="dviewer-count"></span></div>';
  document.body.appendChild(viewer);

  var stage = viewer.querySelector('.dviewer-stage');
  var titleEl = viewer.querySelector('.dviewer-title');
  var countEl = viewer.querySelector('.dviewer-count');
  var prevBtn = viewer.querySelector('.dviewer-prev');
  var nextBtn = viewer.querySelector('.dviewer-next');
  var current = null;
  var index = 0;

  function show() {
    var item = current;
    stage.innerHTML = '';
    if (item.video) {
      var video = document.createElement('video');
      video.src = item.video;
      if (item.poster) video.poster = item.poster;
      video.controls = true;
      video.playsInline = true;
      video.preload = 'metadata';
      stage.appendChild(video);
      var started = video.play();
      if (started && started.catch) started.catch(function () {});
      prevBtn.style.display = nextBtn.style.display = 'none';
      countEl.textContent = '';
    } else {
      var img = document.createElement('img');
      img.src = item.pages[index];
      img.alt = item.title;
      stage.appendChild(img);
      var multi = item.pages.length > 1;
      prevBtn.style.display = nextBtn.style.display = multi ? '' : 'none';
      countEl.textContent = multi ? (index + 1) + ' / ' + item.pages.length : '';
      // warm the next slide so paging feels instant
      if (multi) new Image().src = item.pages[(index + 1) % item.pages.length];
    }
    titleEl.textContent = item.title;
  }

  function open(id) {
    if (!items[id]) return;
    current = items[id];
    index = 0;
    show();
    viewer.classList.add('open');
    document.body.style.overflow = 'hidden';
  }

  function close() {
    viewer.classList.remove('open');
    stage.innerHTML = '';   // stops any playing video
    document.body.style.overflow = '';
    current = null;
  }

  function step(delta) {
    if (!current || !current.pages.length) return;
    index = (index + delta + current.pages.length) % current.pages.length;
    show();
  }

  document.addEventListener('click', function (e) {
    var trigger = e.target.closest('[data-open]');
    if (trigger) open(trigger.getAttribute('data-open'));
  });
  viewer.querySelector('.dviewer-close').addEventListener('click', close);
  prevBtn.addEventListener('click', function (e) { e.stopPropagation(); step(-1); });
  nextBtn.addEventListener('click', function (e) { e.stopPropagation(); step(1); });
  viewer.addEventListener('click', function (e) {
    if (e.target === viewer || e.target === stage) close();
  });
  document.addEventListener('keydown', function (e) {
    if (!viewer.classList.contains('open')) return;
    if (e.key === 'Escape') close();
    else if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
  });
});
