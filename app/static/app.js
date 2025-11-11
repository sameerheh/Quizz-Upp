const API = '';
let token = null;
let currentQ = null;
let qStart = 0;

// Game flow
let profile = { name: 'Player', gender: 'other' };
let totalAsked = 0;
let correctCount = 0;
let funCountdown = randBetween(2,3);
let diffCountdown = randBetween(5,6);

// Timer
let timerId = null;
const PER_Q_SECONDS = 15;

// DOM
const $ = (id) => document.getElementById(id);
const screenWelcome = $('screen-welcome');
const screenProfile = $('screen-profile');
const screenConfig = $('screen-config');
const screenQuiz = $('screen-quiz');
const screenSummary = $('screen-summary');

const enterBtn = $('enterBtn');
const profileNext = $('profileNext');
const inputName = $('inputName');
const inputGender = $('inputGender');

const categorySelect = $('categorySelect');
const onboardingInput = $('onboardingInput');
const greetLine = $('greetLine');

const labelName = $('labelName');
const labelDiff = $('labelDiff');
const questionText = $('questionText');
const choicesDiv = $('choices');
const nextBtn = $('nextBtn');
const feedback = $('feedback');
const skillScore = $('skillScore');
const timeLabel = $('timeLabel');
const timerArc = $('timerArc');

const resetBtn = $('resetBtn');
const restartBtn = $('restartBtn');
const homeBtn = $('homeBtn');

const leaderBtn = $('leaderBtn');
const toggleBubuBtn = $('toggleBubuBtn');

// Sidebar labels
const sbName = $('sbName');
const sbScore = $('sbScore');
const sbCorrect = $('sbCorrect');
const sbTotal = $('sbTotal');
const sbAccuracy = $('sbAccuracy');
const sbSkill = $('sbSkill');

// Audio (start after first click)
const bgMusic = document.getElementById('bgMusic');
const muteBtn = document.getElementById('muteBtn');
let audioStarted = false;
document.addEventListener('click', () => {
  if (!audioStarted && bgMusic) {
    const playPromise = bgMusic.play();
    if (playPromise !== undefined) {
      playPromise.then(() => {
        bgMusic.volume = 0.2;
        bgMusic.muted = false;
      }).catch(err => console.log('Audio play blocked:', err));
    }
    audioStarted = true;
  }
});
if (bgMusic) bgMusic.volume = 0.2;
if (muteBtn) {
  muteBtn.onclick = () => {
    bgMusic.muted = !bgMusic.muted;
    muteBtn.textContent = bgMusic.muted ? '🔊 Unmute' : '🔇 Mute';
  };
}

function show(el){ el && el.classList.remove('hidden'); }
function hide(el){ el && el.classList.add('hidden'); }
function randBetween(a,b){ return Math.floor(Math.random()*(b-a+1))+a; }

// Greetings by gender
const greetFemale = [
  (n)=>`Welcome aboard, queen ${n} 👑!`,
  (n)=>`Rockstar ${n}, let's light this up!`,
  (n)=>`Boss lady ${n}, quiz mode ON!`
];
const greetMale = [
  (n)=>`Ready to roll, champ ${n} 💪!`,
  (n)=>`Hey buddy ${n}, flex those brain cells!`,
  (n)=>`Hero ${n}, show me your moves!`
];
const greetOther = [
  (n)=>`Hey ${n}, superstar mode ON ⚡!`,
  (n)=>`Welcome legend ${n} 🚀!`,
  (n)=>`Let's get quizzin', ${n}!`
];

$('themeBtn') && ($('themeBtn').onclick = () => {
  const html = document.documentElement;
  if (html.classList.contains('dark')) html.classList.remove('dark');
  else html.classList.add('dark');
});

async function loadCategories(){
  try{
    const res = await fetch('/api/categories');
    const data = await res.json();
    if (data.categories) {
      categorySelect.innerHTML = data.categories.map(c=>`<option>${c}</option>`).join('');
    } else {
      categorySelect.innerHTML = `<option value="">(Add dataset first)</option>`;
    }
  }catch(e){
    categorySelect.innerHTML = `<option value="">(Server not ready)</option>`;
  }
}

function setArc(pct){
  const v = Math.max(0, Math.min(100, pct));
  if (timerArc) timerArc.setAttribute('stroke-dasharray', `${v},100`);
}

function startCountdown(){
  clearInterval(timerId);
  let remaining = PER_Q_SECONDS;
  if (timeLabel) timeLabel.textContent = `${remaining}s`;
  setArc(100);
  const started = performance.now();
  timerId = setInterval(()=>{
    const elapsed = Math.floor((performance.now()-started)/1000);
    remaining = Math.max(0, PER_Q_SECONDS - elapsed);
    if (timeLabel) timeLabel.textContent = `${remaining}s`;
    setArc((remaining/PER_Q_SECONDS)*100);
    if (remaining<=0){
      clearInterval(timerId); timerId=null;
      endGame('timeout');
    }
  }, 250);
}

function updateScoreboard(){
  sbName.textContent = profile.name;
  sbScore.textContent = correctCount;
  sbCorrect.textContent = correctCount;
  sbTotal.textContent = totalAsked;
  const acc = totalAsked ? (correctCount/totalAsked*100) : 0;
  sbAccuracy.textContent = `${acc.toFixed(0)}%`;
  sbSkill.textContent = (parseFloat(skillScore.textContent)||0).toFixed(2);
}

// ---------- BUBU & DUDU ----------
const bubuWelcome = $('bubuWelcome');
const bubuPlay = $('bubuPlay');
let bubuEnabled = true;

function showWelcomeBubu() {
  if (!bubuEnabled || !bubuWelcome) return;
  bubuWelcome.classList.remove('hidden');
  setTimeout(() => bubuWelcome.classList.add('hidden'), 4000);
}

function showBubuMood(mood) {
  if (!bubuEnabled || !bubuPlay) return;
  const map = {
    happy: '/static/assets/bubu_dudu/bubu_dudu_happy.gif',
    sad: '/static/assets/bubu_dudu/bubu_dudu_sad.gif',
    sleep: '/static/assets/bubu_dudu/bubu_dudu_sleep.gif',
    play: '/static/assets/bubu_dudu/bubu_dudu_play.gif'
  };
  bubuPlay.src = map[mood] || map.play;
  bubuPlay.classList.remove('hidden');
  clearTimeout(bubuPlay.hideTimer);
  bubuPlay.hideTimer = setTimeout(() => bubuPlay.classList.add('hidden'), 3000);
}

if (toggleBubuBtn){
  toggleBubuBtn.onclick = () => {
    bubuEnabled = !bubuEnabled;
    toggleBubuBtn.textContent = bubuEnabled ? '🧸 Toggle Bears' : '🧸 Bears (Off)';
    if (!bubuEnabled){
      bubuWelcome && bubuWelcome.classList.add('hidden');
      bubuPlay && bubuPlay.classList.add('hidden');
    }
  };
}

function nextPrefAndForce(){
  let prefer = null;
  let force_difficulty = null;
  funCountdown -= 1;
  if (funCountdown<=0){
    prefer = 'Fun';
    funCountdown = randBetween(2,3);
  }
  diffCountdown -= 1;
  if (diffCountdown<=0){
    const current = (labelDiff.textContent||'easy').toLowerCase();
    const order = ['easy','medium','hard'];
    const idx = Math.max(0, order.indexOf(current));
    force_difficulty = order[Math.min(order.length-1, idx+1)];
    diffCountdown = randBetween(5,6);
  }
  return {prefer, force_difficulty};
}

function showQuestion(q){
  if (!q){ return endGame('done'); }
  currentQ = q;
  labelName.textContent = profile.name;
  labelDiff.textContent = q.difficulty ?? '';
  questionText.textContent = q.question;
  feedback.innerHTML='';
  nextBtn.disabled = true;
  choicesDiv.innerHTML='';
  q.choices.forEach(choice=>{
    const btn = document.createElement('button');
    btn.className = 'choice w-full text-left p-3 rounded-xl bg-black/30 border border-white/20 hover:bg-black/40 fade-in';
    btn.textContent = choice;
    btn.onclick = ()=> submitAnswer(choice);
    choicesDiv.appendChild(btn);
  });
  totalAsked += 1;
  updateScoreboard();
  qStart = performance.now();
  startCountdown();
  // In showQuestion() function, add:
const remaining = data.questions_remaining || 0;
questionText.innerHTML = `
  <div>${q.question}</div>
  <div class="text-sm text-slate-400 mt-2">
    ${remaining} questions remaining
  </div>
`;
}

async function startQuiz(){
  const category = categorySelect.value;
  const onboarding = Math.max(2, Math.min(5, parseInt(onboardingInput.value||'3',10)));
  const res = await fetch('/api/start', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ category, onboarding, name: profile.name, gender: profile.gender })
  });
  const data = await res.json();
  if (data.error === 'dataset_missing'){
    alert('Dataset missing. Put quiz_questions.csv in app/data/');
    return;
  }
  token = data.token;
  show(screenQuiz); hide(screenConfig); hide(screenSummary); hide(screenWelcome); hide(screenProfile);
  totalAsked = 0; correctCount = 0; funCountdown = randBetween(2,3); diffCountdown = randBetween(5,6);
  showQuestion(data.question);
}

async function submitAnswer(answer){
  const ms = Math.round(performance.now()-qStart);
  clearInterval(timerId); timerId=null;
  const res = await fetch('/api/answer', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({ token, qid: currentQ.id, answer, ms })
  });
  const data = await res.json();
  const { result } = data;
  if (result && typeof result.skill === 'number') {
    skillScore.textContent = result.skill.toFixed(2);
  }
  if (answer===null){
    feedback.innerHTML = `<span class="text-rose-300">Time's up!</span> Correct: <b>${result?.correct_answer ?? ''}</b>.`;
    showBubuMood('sleep');
  } else if (result && result.correct){
    feedback.innerHTML = `<span class="text-green-300">Correct!</span> Next up: <b>${result.next_difficulty}</b>.`;
    correctCount += 1;
    showBubuMood('happy');
  } else {
    feedback.innerHTML = `<span class="text-rose-300">Incorrect.</span> Correct: <b>${result?.correct_answer ?? ''}</b>.`;
    showBubuMood('sad');
  }
  updateScoreboard();
  nextBtn.disabled = false;
  nextBtn.onclick = async ()=>{
    const prefs = nextPrefAndForce();
    const url = new URL('/api/question', window.location.origin);
    url.searchParams.set('token', token);
    if (prefs.prefer) url.searchParams.set('prefer', prefs.prefer);
    if (prefs.force_difficulty) url.searchParams.set('force_difficulty', prefs.force_difficulty);
    const r = await fetch(url.toString());
    const d = await r.json();
    showQuestion(d.question);
  };
}

async function endGame(reason){
  clearInterval(timerId); timerId=null;
  const res = await fetch(`/api/summary?token=${encodeURIComponent(token)}`);
  const data = await res.json();
  let title = 'Session complete.';
  if (reason==='timeout') title = '⏰ Time up!';
  const acc = (data.accuracy||0).toFixed(1);
  summaryBox.innerHTML = `
    <div class="text-slate-200/90 mb-2">${title}</div>
    <div class="grid gap-2">
      <div>Player: <b>${data.name}</b></div>
      <div>Total: <b>${data.total}</b></div>
      <div>Correct: <b>${data.correct}</b></div>
      <div>Accuracy: <b>${acc}%</div>
      <div>Skill: <b>${(data.skill||0).toFixed(2)}</b></div>
    </div>`;
  hide(screenQuiz); show(screenSummary);
  burstConfetti();
}

function resetUI(){
  token=null; currentQ=null;
  clearInterval(timerId); timerId=null;
  hide(screenQuiz); hide(screenSummary); show(screenWelcome);
  skillScore.textContent='0.0';
  totalAsked=0; correctCount=0;
  updateScoreboard();
}

// Flow
enterBtn.onclick = ()=>{ showWelcomeBubu(); hide(screenWelcome); show(screenProfile); };
profileNext.onclick = ()=>{
  profile.name = (inputName.value||'Player').trim().slice(0,20) || 'Player';
  profile.gender = inputGender.value || 'other';
  let line='';
  if (profile.gender==='female') line = greetFemale[randBetween(0, greetFemale.length-1)](profile.name);
  else if (profile.gender==='male') line = greetMale[randBetween(0, greetMale.length-1)](profile.name);
  else line = greetOther[randBetween(0, greetOther.length-1)](profile.name);
  greetLine.textContent = line;
  hide(screenProfile); show(screenConfig);
};
$('startBtn').onclick = startQuiz;
resetBtn.onclick = resetUI;
restartBtn.onclick = ()=>{ hide(screenSummary); show(screenConfig); };
homeBtn.onclick = resetUI;

// Particles (subtle)
(function sparkles(){
  const canvas = document.getElementById('sparkles');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  let w, h; const pr = window.devicePixelRatio || 1;
  function resize(){ w=canvas.width=innerWidth*pr; h=canvas.height=innerHeight*pr; ctx.scale(pr,pr); }
  resize(); window.addEventListener('resize', resize);

  const dots = Array.from({length: 50}, ()=> ({
    x: Math.random()*innerWidth, y: Math.random()*innerHeight*0.55,
    r: Math.random()*1.8+0.4, a: Math.random()*Math.PI*2, s: Math.random()*0.6+0.2
  }));
  function tick(){
    ctx.clearRect(0,0,innerWidth,innerHeight);
    dots.forEach(d=>{
      d.a += 0.01*d.s;
      d.x += Math.cos(d.a)*0.2; d.y += Math.sin(d.a)*0.2;
      if (d.x<0) d.x=innerWidth; if (d.x>innerWidth) d.x=0;
      if (d.y<0) d.y=innerHeight*0.7; if (d.y>innerHeight*0.7) d.y=0;
      ctx.beginPath(); ctx.arc(d.x, d.y, d.r, 0, Math.PI*2);
      ctx.fillStyle = 'rgba(255,255,255,0.25)'; ctx.fill();
    });
    requestAnimationFrame(tick);
  }
  tick();
})();

// Confetti burst
function burstConfetti(){
  if (!window.confetti) return;
  const colors = ['#a78bfa','#818cf8','#e0e7ff'];
  const duration = 1800;
  const end = Date.now() + duration;
  (function frame(){
    window.confetti({ particleCount: 3, angle: 60, spread: 55, origin: { x: 0 }, colors });
    window.confetti({ particleCount: 3, angle: 120, spread: 55, origin: { x: 1 }, colors });
    if (Date.now() < end) requestAnimationFrame(frame);
  })();
}

// Init
loadCategories();
function updateScoreboard(){
  sbName.textContent = profile.name;
  sbScore.textContent = correctCount;
  sbCorrect.textContent = correctCount;
  sbTotal.textContent = totalAsked;
  const acc = totalAsked ? (correctCount/totalAsked*100) : 0;
  sbAccuracy.textContent = `${acc.toFixed(0)}%`;
  sbSkill.textContent = (parseFloat(skillScore.textContent)||0).toFixed(2);
}
updateScoreboard();