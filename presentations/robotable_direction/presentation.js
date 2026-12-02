const slides = Array.from(document.querySelectorAll('.slide'));
const select = document.getElementById('slideSelect');
const counter = document.getElementById('counter');
const prev = document.getElementById('prev');
const next = document.getElementById('next');
const notes = document.getElementById('speakerNotes');
let index = 0;
let notesOpen = false;
const samplingVideo = document.getElementById('samplingVideo');
const samplingPercent = document.getElementById('samplingPercent');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let percentAnimation;

function updateSamplingMedia() {
  document.querySelectorAll('.slide video').forEach(video => {
    if (!video.closest('.slide').hidden && !document.hidden && !reducedMotion.matches) {
      video.play().catch(() => {});
    } else {
      video.pause();
    }
  });
}

function animateSamplingPercent() {
  cancelAnimationFrame(percentAnimation);
  samplingPercent.textContent = '75';
  if (index !== 2 || reducedMotion.matches) return;
  samplingPercent.textContent = '0';
  const start = performance.now();
  function tick(now) {
    const progress = Math.min(1, (now - start) / 1400);
    samplingPercent.textContent = String(Math.round(75 * (1 - (1 - progress) ** 3)));
    if (progress < 1) percentAnimation = requestAnimationFrame(tick);
  }
  percentAnimation = requestAnimationFrame(tick);
}
const sceneTrack = document.getElementById('sceneTrack');
const missedVideo = document.getElementById('missedVideo');
missedVideo.addEventListener('timeupdate', () => {
  const clipTime = 20 + missedVideo.currentTime;
  document.getElementById('missedClock').textContent = `청경채 볶음 영상 · ${clipTime.toFixed(1)}초`;
  document.getElementById('missedPlayhead').style.left = `${missedVideo.currentTime / 10 * 100}%`;
  missedVideo.closest('.missed-example').classList.toggle('during-addition', clipTime >= 22 && clipTime <= 24);
});
const repeatedScenes = document.getElementById('sceneGroup').cloneNode(true);
const signal = window.presentationSignal;
const signalMax = 0.16;
window.presentationPriority.candidates.forEach(candidate => {
  const bar = document.createElement('div');
  const isAddition = candidate.time_s >= 22 && candidate.time_s <= 24;
  bar.className = 'rank-bar' + (candidate.selected ? ' is-selected' : '') + (isAddition ? ' is-addition' : '');
  bar.style.setProperty('--height', `${candidate.score * 100}%`);
  bar.dataset.rank = String(candidate.rank);
  bar.dataset.time = String(candidate.time_s);
  bar.title = `${candidate.rank}위 · 청경채 볶음 영상 ${candidate.time_s}초 · 점수 ${candidate.score.toFixed(3)}${candidate.selected ? ' · 관측 후보 선택' : ''}${isAddition ? ' · 투입 구간' : ''}`;
  document.getElementById('priorityAll').append(bar);
  if (isAddition) {
    const marker = document.createElement('div');
    marker.className = 'rank-marker';
    marker.style.left = `${(candidate.rank - 0.5) / window.presentationPriority.candidates.length * 100}%`;
    const label = document.createElement('span');
    label.textContent = `${candidate.time_s.toFixed(2)}초 · ${candidate.rank}위`;
    label.style.top = candidate.rank === 259 ? '30px' : '0';
    marker.append(label);
    document.getElementById('priorityMarkers').append(marker);
  }
});
signal.samples.forEach(([time, value]) => {
  const bar = document.createElement('div');
  bar.className = 'signal-bar' + (signal.candidates.includes(time) ? ' is-selected' : '');
  bar.style.setProperty('--height', `${value / signalMax * 100}%`);
  bar.title = `${time.toFixed(2)}초 · 평균 차분 ${value.toFixed(4)}`;
  bar.dataset.time = String(time);
  bar.dataset.value = String(value);
  document.getElementById('signalBars').append(bar);
});
signal.candidates.forEach(time => {
  const marker = document.createElement('div');
  marker.className = 'signal-marker';
  marker.style.left = `${time / 60 * 100}%`;
  const label = document.createElement('span');
  label.textContent = `${time.toFixed(2)}초 후보`;
  marker.append(label);
  document.getElementById('signalMarkers').append(marker);
});
repeatedScenes.removeAttribute('id');
repeatedScenes.setAttribute('aria-hidden', 'true');
repeatedScenes.inert = true;
sceneTrack.append(repeatedScenes);

function updateReel() {
  sceneTrack.classList.toggle('is-suspended', document.hidden || index !== 0);
}

document.addEventListener('visibilitychange', updateReel);
document.addEventListener('visibilitychange', updateSamplingMedia);
reducedMotion.addEventListener('change', () => {
  animateSamplingPercent();
  updateSamplingMedia();
});

slides.forEach((slide, i) => {
  const option = document.createElement('option');
  option.value = String(i);
  option.textContent = `${String(i + 1).padStart(2, '0')} ${slide.dataset.title}`;
  select.append(option);
});

function fitCanvas() {
  // Preview the same 1600 x 900 composition everywhere without reflowing slides.
  const headerHeight = document.querySelector('.toolbar').getBoundingClientRect().height;
  const availableHeight = Math.max(1, window.innerHeight - headerHeight);
  const scale = Math.min(window.innerWidth / 1600, availableHeight / 900);
  document.documentElement.style.setProperty('--header', `${headerHeight}px`);
  document.documentElement.style.setProperty('--canvas-scale', String(scale));
  const viewport = document.querySelector('.canvas-viewport');
  viewport.style.width = `${1600 * scale}px`;
  viewport.style.height = `${900 * scale}px`;
}

function show(i, animate = true) {
  index = Math.max(0, Math.min(slides.length - 1, i));
  slides.forEach((slide, j) => {
    slide.hidden = j !== index;
    slide.classList.remove('is-entering');
  });
  if (animate) {
    void slides[index].offsetWidth;
    slides[index].classList.add('is-entering');
  }
  select.value = String(index);
  counter.textContent = `${index + 1} / ${slides.length}`;
  prev.disabled = index === 0;
  next.disabled = index === slides.length - 1;
  document.getElementById('progress').style.width = `${100 * (index + 1) / slides.length}%`;
  document.getElementById('speakerNotesText').textContent = slides[index].querySelector('.notes').textContent;
  document.title = `${index + 1}. ${slides[index].dataset.title} · 로보터블 기업연계`;
  updateReel();
  slides[index].querySelectorAll('video').forEach(video => { video.currentTime = 0; });
  animateSamplingPercent();
  updateSamplingMedia();
}

function navigate(i) {
  const target = slides[Math.max(0, Math.min(slides.length - 1, i))];
  if (location.hash !== `#${target.id}`) location.hash = target.id;
  else show(i);
}

function fromHash() {
  const target = slides.findIndex(slide => `#${slide.id}` === location.hash);
  show(target < 0 ? 0 : target);
}

prev.addEventListener('click', () => navigate(index - 1));
next.addEventListener('click', () => navigate(index + 1));
select.addEventListener('change', () => navigate(Number(select.value)));
window.addEventListener('hashchange', fromHash);
window.addEventListener('resize', fitCanvas);
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.target.closest('input,select,textarea,button,a')) return;
  if (['ArrowRight', 'PageDown', ' '].includes(event.key)) {
    event.preventDefault(); navigate(index + 1);
  } else if (['ArrowLeft', 'PageUp'].includes(event.key)) {
    event.preventDefault(); navigate(index - 1);
  } else if (event.key === 'Home') {
    event.preventDefault(); navigate(0);
  } else if (event.key === 'End') {
    event.preventDefault(); navigate(slides.length - 1);
  }
});
document.getElementById('notesToggle').addEventListener('click', () => {
  notesOpen = !notesOpen;
  notes.hidden = !notesOpen;
  document.getElementById('notesToggle').setAttribute('aria-pressed', String(notesOpen));
});
document.getElementById('fullscreen').addEventListener('click', async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    document.getElementById('fullscreen').title = '이 환경에서는 전체 화면을 사용할 수 없습니다';
  }
});
document.addEventListener('fullscreenchange', fitCanvas);
document.getElementById('print').addEventListener('click', () => window.print());
if (window.lucide) window.lucide.createIcons();
fitCanvas();
fromHash();
