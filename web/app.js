/* 单词小情书 · 前端逻辑（无框架，原生 JS） */
(() => {
  const $ = (id) => document.getElementById(id);
  const LS_KEY = "wordlove_identity_v1";

  let identity = loadIdentity();
  let state = null;
  let serverOffset = 0;
  let wordsByExam = { cet4: [], cet6: [] };
  let wordMap = { cet4: {}, cet6: {} };
  let entryMode = "create";
  let entryExam = "cet4";
  let goalDraft = 20;

  let queue = [];
  let queueIndex = 0;
  let currentWord = null;
  let revealed = false;
  let noteSent = false;

  let rewardQueue = [];
  let es = null;
  let lastCheerTs = 0;
  let focusPreset = 25;
  let customMinutes = 30;
  let autoFinishKeys = new Set();

  let reviewWords = [];
  let reviewIndex = 0;
  let quizSession = null;
  let noteModalWord = null;

  function loadIdentity() {
    try { return JSON.parse(localStorage.getItem(LS_KEY) || "null"); }
    catch { return null; }
  }
  function saveIdentity(obj) {
    identity = obj;
    if (obj) localStorage.setItem(LS_KEY, JSON.stringify(obj));
    else localStorage.removeItem(LS_KEY);
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
  }
  function toast(msg) {
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = msg;
    $("toast-layer").appendChild(el);
    setTimeout(() => el.remove(), 3800);
  }
  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (identity) {
      headers["X-Member-Id"] = identity.memberId;
      headers["X-Token"] = identity.token;
    }
    let res;
    try {
      res = await fetch(path, { ...options, headers });
    } catch {
      throw new Error("当前离线，界面可浏览；联网后即可同步单词和进度 💗");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "网络开小差啦，请稍后再试");
    return data;
  }
  function fmtTime(sec) {
    sec = Math.max(0, Math.floor(sec));
    const m = Math.floor(sec / 60), s = sec % 60;
    return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0");
  }
  function serverNow() {
    return Date.now() / 1000 + serverOffset;
  }
  function speak(text, lang) {
    if (!text || !("speechSynthesis" in window)) { toast("当前浏览器暂不支持朗读哦"); return; }
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang || "en-US";
      u.rate = 0.88;
      speechSynthesis.speak(u);
    } catch { toast("朗读失败，换个浏览器试试～"); }
  }
  function switchTab(name) {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  }

  // ============ 入口 ============
  function bindEntry() {
    $("entry-mode").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg");
      if (!btn) return;
      entryMode = btn.dataset.mode;
      document.querySelectorAll(".seg").forEach((b) => b.classList.toggle("active", b === btn));
      $("join-code-row").classList.toggle("hidden", entryMode !== "join");
      $("btn-entry-submit").textContent = entryMode === "create"
        ? "开启我们的单词小屋 💗" : "进入 TA 的小屋 💗";
      $("entry-error").textContent = "";
    });
    $("exam-choice").addEventListener("click", (e) => {
      const btn = e.target.closest(".choice");
      if (!btn) return;
      entryExam = btn.dataset.exam;
      document.querySelectorAll(".choice").forEach((b) => b.classList.toggle("active", b === btn));
    });
    $("input-goal").addEventListener("input", (e) => { $("goal-value").textContent = e.target.value; });
    $("input-code").addEventListener("input", (e) => {
      e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
    });
    $("btn-entry-submit").addEventListener("click", submitEntry);
  }

  async function submitEntry() {
    const btn = $("btn-entry-submit");
    const err = $("entry-error");
    err.textContent = "";
    const nickname = $("input-nickname").value.trim() || (entryExam === "cet4" ? "小熊" : "小兔");
    const dailyGoal = Number($("input-goal").value);
    btn.disabled = true;
    try {
      let data;
      if (entryMode === "create") {
        data = await api("/api/rooms", {
          method: "POST",
          body: JSON.stringify({ nickname, exam: entryExam, dailyGoal }),
        });
      } else {
        const code = $("input-code").value.trim().toUpperCase();
        if (code.length !== 6) throw new Error("请输入 6 位房间码哦");
        const exist = await api(`/api/rooms?code=${encodeURIComponent(code)}`);
        if (!exist.exists) throw new Error("没有找到这个房间，请再确认一下房间码");
        data = await api("/api/rooms/join", {
          method: "POST",
          body: JSON.stringify({ code, nickname, exam: entryExam, dailyGoal }),
        });
      }
      saveIdentity({ code: data.code, memberId: data.memberId, token: data.token });
      state = data.state;
      showMain();
      connectSSE();
      toast(entryMode === "create"
        ? `小屋建好啦！房间码 ${data.code}，快发给 TA 吧 💌`
        : "成功进入 TA 的小屋啦 💗");
    } catch (e) {
      err.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  }

  function showMain() {
    $("view-entry").classList.remove("active");
    $("view-main").classList.add("active");
    $("room-code").textContent = identity.code;
    $("room-code-big").textContent = identity.code;
    goalDraft = state.members[state.me].dailyGoal;
    queue = [];
    queueIndex = 0;
    currentWord = null;
    revealed = false;
    renderAll();
  }

  // ============ 词库与当前词 ============
  async function loadWords() {
    const [r4, r6] = await Promise.all([
      api("/api/words?exam=cet4"),
      api("/api/words?exam=cet6"),
    ]);
    wordsByExam.cet4 = r4.words;
    wordsByExam.cet6 = r6.words;
    for (const exam of ["cet4", "cet6"]) {
      wordMap[exam] = Object.fromEntries(wordsByExam[exam].map((w) => [w.id, w]));
    }
  }

  function buildQueue() {
    const me = state.members[state.me];
    const all = wordsByExam[me.exam] || [];
    const studied = new Set(me.studiedIds);
    const unknown = new Set(me.unknownIds);
    const unseen = all.filter((w) => !studied.has(w.id));
    const review = all.filter((w) => unknown.has(w.id));
    const rest = all.filter((w) => studied.has(w.id) && !unknown.has(w.id));
    queue = [...unseen, ...review, ...rest];
    if (!queue.length) queue = all.slice();
    queueIndex = 0;
  }
  function currentExam() {
    return state ? state.members[state.me].exam : "cet4";
  }
  function showCurrentWord() {
    if (!queue.length || queueIndex >= queue.length) buildQueue();
    currentWord = queue[queueIndex];
    revealed = false;
    noteSent = false;
    $("word-text").textContent = currentWord.id;
    $("word-phonetic").textContent = currentWord.phonetic;
    $("word-pos").textContent = currentWord.pos;
    $("word-meaning").textContent = currentWord.meaning;
    $("word-example").textContent = currentWord.example;
    $("word-example-cn").textContent = currentWord.exampleCn;
    $("word-love-example").textContent = currentWord.loveExample;
    $("word-love-cn").textContent = currentWord.loveCn;
    $("word-mnemonic").textContent = "💡 " + currentWord.mnemonic;
    $("answer-buttons").classList.remove("hidden");
    $("reveal-panel").classList.add("hidden");
    const btn = $("btn-send-note");
    btn.textContent = "💌 发给 TA";
    btn.classList.remove("sent-flag");
    btn.disabled = false;
    const exam = currentExam();
    $("study-exam").textContent = exam === "cet4" ? "四级" : "六级";
    const total = wordsByExam[exam].length;
    $("study-index").textContent = `第 ${(queueIndex % total) + 1} / ${total} 词`;
  }

  // ============ 渲染 ============
  function renderAll() {
    if (!state || !state.me) return;
    if (state.serverTs) serverOffset = state.serverTs - Date.now() / 1000;
    const me = state.members[state.me];
    const partnerId = state.partnerId;
    const partner = partnerId ? state.members[partnerId] : null;
    const online = state.online || [];

    // 背词页
    $("today-count").textContent = me.todayCount;
    $("today-goal").textContent = me.dailyGoal;
    const pct = Math.min(100, Math.round(me.todayCount * 100 / me.dailyGoal));
    $("today-bar").style.width = pct + "%";
    $("today-badge").textContent = me.todayGoalReached ? "今日已达标 ✨" : "加油中";
    $("today-badge").classList.toggle("done", me.todayGoalReached);
    $("today-hint").textContent = me.todayGoalReached
      ? `太棒啦！已连续打卡 ${me.streak} 天，去「复习」页做 5 道选择题吧 📝`
      : `还差 ${Math.max(0, me.dailyGoal - me.todayCount)} 个词，完成即可拆开今天的情话奖励 💌`;
    $("cheer-count-mini").textContent = `已送出 ${me.cheersSent} 次打气`;
    $("partner-strip").innerHTML = partner
      ? `<span class="dot ${online.includes(partnerId) ? "online" : ""}"></span>
         <span><b>${esc(partner.nickname)}</b>（${esc(partner.examLabel)}）今天 ${partner.todayCount}/${partner.dailyGoal} 词
         · 连续 ${partner.streak} 天 🔥 ${online.includes(partnerId) ? "· 在线" : "· 暂未在线"}</span>`
      : `<span class="dot"></span><span>房间码 <b>${esc(identity.code)}</b> 发给 TA，就能一起背单词啦 💌</span>`;

    const mini = $("study-focus-mini");
    if (me.focus.active) {
      const af = me.focus.active;
      mini.classList.remove("hidden");
      mini.innerHTML = `<span>${af.type === "together" ? "👥 一起专注中" : "⏱ 专注中"} · 剩余 <b id="mini-clock">${fmtTime(af.duration * 60 - af.elapsedSec)}</b></span>
        <span>本阶段已背 <b>${af.wordsStudied}</b> 词</span>`;
    } else mini.classList.add("hidden");

    if (!currentWord) showCurrentWord();
    const recent = (state.cheerLog || []).slice(-2).reverse();
    $("recent-cheers").innerHTML = recent.map((c) =>
      `<div class="cheer-bubble"><b>${esc(c.fromName)}</b>：${esc(c.message)}</div>`
    ).join("");

    renderFocus(me, partner);
    renderReview(me);
    renderUs(me, partner, online);
    renderLetters(me);
    tickTimers();
  }

  function renderFocus(me, partner) {
    $("couple-focus-min").textContent = state.coupleFocusMinutes || 0;
    $("couple-today-focus").textContent = state.coupleTodayFocusMinutes || 0;
    $("together-focus-min").textContent = state.togetherFocusMinutes || 0;

    const rows = [];
    [me, partner].forEach((m, i) => {
      if (!m) return;
      const f = m.focus;
      const label = i === 0 ? "我" : esc(m.nickname);
      const wPct = Math.min(100, Math.round(f.todayMinutes * 100 / 60));
      rows.push(`<div class="focus-bar-row">
        <div class="stat-label"><span>${label} · 今日 ${f.todayMinutes} 分 / 本周 ${f.weekMinutes} 分</span><span>累计 ${f.totalMinutes} 分</span></div>
        <div class="progress"><div class="progress-fill" style="width:${wPct}%"></div></div>
      </div>`);
    });
    $("focus-bars").innerHTML = rows.join("");

    // 计时器按钮状态
    const af = me.focus.active;
    const solo = af && af.type === "solo";
    $("btn-focus-start").classList.toggle("hidden", !!af);
    $("btn-focus-finish").classList.toggle("hidden", !solo);
    $("btn-focus-cancel").classList.toggle("hidden", !solo);
    $("timer-words").textContent = af
      ? `本阶段已背 ${af.wordsStudied} 个单词 · ${af.type === "together" ? "一起专注中" : "专注中"}`
      : "选择时长，开启一段安静的陪伴";

    // 自定义输入
    document.querySelectorAll(".preset").forEach((b) => b.classList.toggle("active",
      focusPreset === (b.dataset.min === "custom" ? "custom" : Number(b.dataset.min))));
    $("custom-min-row").classList.toggle("hidden", focusPreset !== "custom");
    $("input-custom-min").value = customMinutes;

    // 一起专注区域
    const ft = state.focusTogether;
    let html = "";
    if (!ft) {
      html = `<button class="btn-cheer" id="btn-together-start">👥 发起一起专注（${getDuration()} 分钟）</button>`;
    } else if (ft.status === "waiting") {
      if (ft.initiatorId === state.me) {
        html = `<div class="together-state">已邀请 <b>${esc(partner ? partner.nickname : "TA")}</b>，等待 TA 加入…<br>
          <button class="btn-ghost js-together-cancel" style="margin-top:8px">取消邀请</button></div>`;
      } else {
        html = `<div class="together-state"><b>${esc(ft.initiatorName)}</b> 邀请你一起专注 ${ft.duration} 分钟 💗<br>
          <button class="btn-primary js-together-join">加入一起专注</button></div>`;
      }
    } else {
      html = `<div class="together-state">👥 正在和 <b>${esc(partner ? partner.nickname : "TA")}</b> 一起专注
        <div class="together-clock" id="together-clock">${fmtTime(ft.duration * 60 - ft.elapsedSec)}</div>
        <div>本阶段已背 <b>${af ? af.wordsStudied : 0}</b> 个单词</div>
        <button class="btn-primary js-together-finish" style="margin-top:10px">结束并共同记录</button>
        <button class="btn-ghost js-together-cancel" style="margin-top:6px">放弃本次</button>
      </div>`;
    }
    $("together-area").innerHTML = html;

    // 成就
    const got = state.focusAchievements || [];
    const ach = [
      [10, "⏱", "10 分钟"], [30, "☕", "30 分钟"], [60, "🌙", "1 小时"], [600, "💎", "累计 10 小时"]
    ];
    $("focus-achievements").innerHTML = ach.map(([m, icon, label]) => {
      const unlocked = got.includes("focus:" + m);
      return `<div class="milestone ${unlocked ? "unlocked" : ""}">
        <div class="m-icon">${unlocked ? icon : "🔒"}</div>
        <div class="m-day">${label}</div>
        <div class="m-name">${unlocked ? "已解锁" : "待解锁"}</div>
      </div>`;
    }).join("");

    // 专注记录（双方）
    const recs = [];
    [me, partner].forEach((m) => {
      if (!m) return;
      (m.focus.sessions || []).slice(-6).forEach((s) => recs.push({ ...s, name: m.nickname }));
    });
    recs.sort((a, b) => b.ts - a.ts);
    $("focus-records").innerHTML = recs.length
      ? recs.slice(0, 8).map((s) => `<div class="focus-record">
          <div class="fr-icon">${s.type === "together" ? "👥" : "⏱"}</div>
          <div class="fr-main"><b>${s.minutes} 分钟</b><span class="mini-tag ${s.type === "together" ? "" : "solo"}">${s.type === "together" ? "一起专注" : "单人专注"}</span>
            <div class="fr-sub">${esc(s.name)} · 本阶段背了 ${s.words || 0} 个词</div></div>
          <div class="fr-date">${esc(s.date)}</div>
        </div>`).join("")
      : `<div class="empty-box"><span class="big">⏱</span>还没有专注记录，开始第一段安静的陪伴吧</div>`;
  }

  function renderReview(me) {
    const book = me.wordBook || [];
    $("wordbook-total").textContent = book.length;
    $("wordbook-due").textContent = me.dueWordBookCount || 0;
    $("wordbook-badge").textContent = me.dueWordBookCount ? `${me.dueWordBookCount} 词待复习` : "间隔复习";

    const done = me.dailyQuizDone;
    $("daily-quiz-status").textContent = done != null
      ? `今日已完成，得分 ${done} / 5 ✨ 明天又有新题哦`
      : (me.todayGoalReached ? "今天的新词目标已完成，来做 5 道选择题巩固一下吧 ✨" : "完成今天的新词目标后解锁");
    $("btn-daily-quiz").textContent = done != null ? "查看今日成绩" : "开始 5 道选择题";
    $("btn-daily-quiz").disabled = done == null && !me.todayGoalReached;

    const pendingChallenge = (me.pendingQuizzes || []).find((q) => q.kind === "challenge");
    const box = $("pending-challenge");
    if (pendingChallenge) {
      box.classList.remove("hidden");
      box.innerHTML = `<b>${esc(pendingChallenge.fromName)}</b> 给你出了 ${pendingChallenge.count} 道抽查题 💗
        <button class="btn-primary js-start-challenge" data-quiz="${esc(pendingChallenge.id)}">开始抽查</button>`;
    } else box.classList.add("hidden");

    const log = state.quizLog || [];
    $("quiz-log").innerHTML = log.length
      ? log.slice(-8).reverse().map((q) => `<div class="cheer-bubble">
          <b>${esc(q.kind === "challenge" ? `${q.fromName} → ${q.toName}` : "每日复习")}</b>：${q.score}/${q.total} 分 · ${esc(q.date)}</div>`).join("")
      : `<div class="empty-box"><span class="big">📝</span>还没有选择题记录，互相出道题考考 TA 吧</div>`;
  }

  function memberCardHTML(m, isMe, isOnline) {
    const label = isMe ? "我" : "TA";
    const icon = isMe ? "🐻" : "🐰";
    const todayPct = Math.min(100, Math.round(m.todayCount * 100 / m.dailyGoal));
    return `
      <div class="member-card ${isMe ? "me" : "partner"}">
        <div class="member-head">
          <div class="avatar">${icon}</div>
          <div>
            <div class="member-name">${esc(m.nickname)} <span class="exam-tag">${esc(m.examLabel)}</span></div>
            <div class="member-sub">${label} · ${isOnline ? "🟢 在线一起背" : "⚪ 暂时离开"}</div>
          </div>
        </div>
        <div class="stat-row">
          <div class="stat-box"><b>${m.todayCount}/${m.dailyGoal}</b><small>今日单词</small></div>
          <div class="stat-box"><b>${m.totalMastered}/${m.totalWords}</b><small>总掌握词数</small></div>
          <div class="stat-box"><b>${m.streak} 天 🔥</b><small>连续打卡</small></div>
        </div>
        <div class="stat-row">
          <div class="stat-box"><b>${m.focus.todayMinutes} 分</b><small>今日专注</small></div>
          <div class="stat-box"><b>${m.focus.totalMinutes} 分</b><small>累计专注</small></div>
          <div class="stat-box"><b>${m.focus.weekMinutes} 分</b><small>本周专注</small></div>
        </div>
        <div class="stat-label"><span>今日单词目标</span><span>${todayPct}%</span></div>
        <div class="progress"><div class="progress-fill" style="width:${todayPct}%"></div></div>
        <div class="stat-label"><span>总进度（已学 ${m.totalStudied} 词）</span><span>${m.totalPercent}%</span></div>
        <div class="progress"><div class="progress-fill" style="width:${m.totalPercent}%"></div></div>
        <div class="tiny-hint">收到 ${m.cheersReceived} 次打气 · 生词本 ${(m.wordBook || []).length} 词</div>
        ${isMe ? "" : `<button class="btn-soft js-cheer">💗 给 TA 打气</button>`}
      </div>`;
  }

  function renderUs(me, partner, online) {
    $("member-cards").innerHTML = memberCardHTML(me, true, online.includes(state.me))
      + (partner ? memberCardHTML(partner, false, online.includes(state.partnerId)) : "");
    $("setting-goal").textContent = goalDraft;
    const log = (state.cheerLog || []).slice(-8).reverse();
    $("cheer-log").innerHTML = log.length
      ? log.map((c) => `<div class="cheer-bubble"><b>${esc(c.fromName)}</b> → ${esc(c.message)}</div>`).join("")
      : `<div class="empty-box"><span class="big">💗</span>还没有打气记录，点一下「给 TA 打气」吧</div>`;
  }

  function renderLetters(me) {
    const rewards = me.rewards || [];
    const milestones = [[3, "🌙", "三日月之约"], [7, "✨", "七日星愿"], [30, "💌", "三十天纪念信"]];
    $("milestones").innerHTML = milestones.map(([days, icon, name]) => {
      const got = me.streak >= days || rewards.some((r) => r.type === "milestone" && r.days === days);
      return `<div class="milestone ${got ? "unlocked" : ""}">
        <div class="m-icon">${got ? icon : "🔒"}</div>
        <div class="m-day">连续 ${days} 天</div>
        <div class="m-name">${got ? name : "待解锁"}</div>
      </div>`;
    }).join("");

    const notes = (state.notes || []).filter((n) => n.to === state.me).slice(-12).reverse();
    $("received-notes").innerHTML = notes.length
      ? notes.map((n) => `<div class="note-card">
          <div class="nc-head">💌 来自 <b>${esc(n.fromName)}</b> · ${esc(n.date)}</div>
          <div><span class="nc-word">${esc(n.word)}</span><span class="nc-meaning">${esc(n.pos)} ${esc(n.meaning)}</span></div>
          <div class="nc-en">${esc(n.loveExample)}</div>
          <div class="nc-cn">${esc(n.loveCn)}</div>
        </div>`).join("")
      : `<div class="empty-box"><span class="big">💌</span>背词时点「发给 TA」，把情话例句寄给 TA 吧</div>`;

    $("reward-list").innerHTML = rewards.length
      ? rewards.slice().reverse().map((r) => `
        <div class="letter-card ${r.type === "milestone" || r.type === "focus" ? "milestone" : ""}">
          <div class="l-head">
            <span class="l-icon">${esc(r.icon || "💌")}</span>
            <span class="l-title">${esc(r.title)}</span>
            <span class="l-date">${esc(r.date)}</span>
          </div>
          <p>${esc(r.body)}</p>
        </div>`).join("")
      : `<div class="empty-box"><span class="big">💌</span>完成今天的单词目标或专注挑战，就能拆开第一封情书啦</div>`;
  }

  // ============ 计时刷新 ============
  function getDuration() {
    return focusPreset === "custom" ? Math.max(1, Math.min(180, Number(customMinutes) || 30)) : focusPreset;
  }
  function tickTimers() {
    if (!state || !state.me) return;
    const me = state.members[state.me];
    const af = me.focus.active;
    if (af) {
      const remain = af.duration * 60 - (serverNow() - af.startedTs);
      const clock = $("timer-clock");
      if (clock) clock.textContent = fmtTime(remain);
      const mini = $("mini-clock");
      if (mini) mini.textContent = fmtTime(remain);
      if (remain <= 0) {
        const key = (af.type === "together" ? "t:" : "s:") + af.id;
        if (!autoFinishKeys.has(key)) {
          autoFinishKeys.add(key);
          if (af.type === "solo") finishFocus();
          else finishTogether();
        }
      }
    } else {
      const clock = $("timer-clock");
      if (clock) clock.textContent = fmtTime(getDuration() * 60);
    }
    const ft = state.focusTogether;
    if (ft && ft.status === "running") {
      const el = $("together-clock");
      if (el) el.textContent = fmtTime(ft.duration * 60 - (serverNow() - ft.startedTs));
    }
  }
  setInterval(tickTimers, 1000);

  // ============ 交互绑定 ============
  function bindMain() {
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
    });

    $("btn-speak").addEventListener("click", () => speak(currentWord && currentWord.id));
    $("btn-speak-love").addEventListener("click", () => speak(currentWord && currentWord.loveExample));
    $("btn-speak-note").addEventListener("click", () => speak(noteModalWord && noteModalWord.loveExample));
    $("btn-known").addEventListener("click", () => submitAnswer(true));
    $("btn-unknown").addEventListener("click", () => submitAnswer(false));
    $("btn-next").addEventListener("click", () => { queueIndex += 1; showCurrentWord(); });
    $("btn-send-note").addEventListener("click", sendNote);

    $("btn-cheer-main").addEventListener("click", sendCheer);
    $("member-cards").addEventListener("click", (e) => {
      if (e.target.closest(".js-cheer")) sendCheer();
    });

    // 专注
    $("focus-presets").addEventListener("click", (e) => {
      const btn = e.target.closest(".preset");
      if (!btn) return;
      focusPreset = btn.dataset.min === "custom" ? "custom" : Number(btn.dataset.min);
      renderFocus(state.members[state.me], state.partnerId ? state.members[state.partnerId] : null);
    });
    $("input-custom-min").addEventListener("input", (e) => { customMinutes = e.target.value; });
    $("btn-focus-start").addEventListener("click", startFocus);
    $("btn-focus-finish").addEventListener("click", finishFocus);
    $("btn-focus-cancel").addEventListener("click", cancelFocus);
    $("together-area").addEventListener("click", (e) => {
      if (e.target.id === "btn-together-start") startTogether();
      else if (e.target.closest(".js-together-join")) joinTogether();
      else if (e.target.closest(".js-together-finish")) finishTogether();
      else if (e.target.closest(".js-together-cancel")) cancelTogether();
    });

    // 复习
    $("btn-review-start").addEventListener("click", startReview);
    $("review-card").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-remembered]");
      if (!btn) return;
      reviewAnswer(btn.dataset.remembered === "1");
    });
    $("btn-daily-quiz").addEventListener("click", async () => {
      try {
        const r = await api(`/api/rooms/${identity.code}/quiz?kind=daily`);
        if (r.alreadyDone) { toast(`今日选择题已完成，得分 ${r.score}/5 ✨`); return; }
        openQuiz(r, "📝 每日 5 题复习");
      } catch (e) { toast(e.message); }
    });
    $("btn-challenge").addEventListener("click", async () => {
      try {
        const r = await api(`/api/rooms/${identity.code}/quiz/challenge`, { method: "POST", body: JSON.stringify({}) });
        toast(`已给 ${r.toName} 出好 ${r.count} 道抽查题 💌`);
      } catch (e) { toast(e.message); }
    });
    $("pending-challenge").addEventListener("click", async (e) => {
      const btn = e.target.closest(".js-start-challenge");
      if (!btn) return;
      try {
        const r = await api(`/api/rooms/${identity.code}/quiz?quizId=${encodeURIComponent(btn.dataset.quiz)}`);
        openQuiz(r, `💗 ${r.fromName} 给你出的抽查题`);
      } catch (err) { toast(err.message); }
    });

    // 目标 / 房间
    $("btn-goal-minus").addEventListener("click", () => { goalDraft = Math.max(5, goalDraft - 5); $("setting-goal").textContent = goalDraft; });
    $("btn-goal-plus").addEventListener("click", () => { goalDraft = Math.min(40, goalDraft + 5); $("setting-goal").textContent = goalDraft; });
    $("btn-save-goal").addEventListener("click", async () => {
      try {
        await api(`/api/rooms/${identity.code}/goal`, { method: "POST", body: JSON.stringify({ dailyGoal: goalDraft }) });
        toast(`每日目标已设为 ${goalDraft} 个词 ✨`);
      } catch (e) { toast(e.message); }
    });
    $("btn-room-code").addEventListener("click", copyCode);
    $("btn-copy-big").addEventListener("click", copyCode);
    $("btn-leave").addEventListener("click", () => {
      if (!confirm("确定要退出这个单词小屋吗？本机记录会清除，但房间数据仍在。")) return;
      if (es) es.close();
      saveIdentity(null);
      state = null;
      currentWord = null;
      $("view-main").classList.remove("active");
      $("view-entry").classList.add("active");
    });

    $("btn-modal-close").addEventListener("click", showNextReward);
    $("btn-note-close").addEventListener("click", () => $("note-modal-layer").classList.add("hidden"));
    $("btn-quiz-close").addEventListener("click", () => $("quiz-modal-layer").classList.add("hidden"));
  }

  // ============ 背词 ============
  async function submitAnswer(known) {
    if (!currentWord || revealed) return;
    try {
      const data = await api(`/api/rooms/${identity.code}/answer`, {
        method: "POST",
        body: JSON.stringify({ wordId: currentWord.id, known }),
      });
      revealed = true;
      $("answer-buttons").classList.add("hidden");
      $("reveal-panel").classList.remove("hidden");
      if (data.newRewards && data.newRewards.length) enqueueRewards(data.newRewards);
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function sendNote() {
    if (!currentWord || noteSent) return;
    try {
      await api(`/api/rooms/${identity.code}/note`, {
        method: "POST", body: JSON.stringify({ wordId: currentWord.id }),
      });
      noteSent = true;
      const btn = $("btn-send-note");
      btn.textContent = "已寄给 TA ✓";
      btn.classList.add("sent-flag");
      btn.disabled = true;
      toast("情话例句已发给 TA 💌");
    } catch (e) { toast(e.message); }
  }
  async function refreshState() {
    try {
      const data = await api(`/api/rooms/${identity.code}`);
      state = data.state;
      renderAll();
    } catch (e) { toast(e.message); }
  }
  async function sendCheer() {
    const now = Date.now();
    if (now - lastCheerTs < 1000) return;
    lastCheerTs = now;
    try {
      await api(`/api/rooms/${identity.code}/cheer`, { method: "POST", body: JSON.stringify({}) });
      toast("打气已送到 TA 身边 💗");
    } catch (e) { toast(e.message); }
  }
  async function copyCode() {
    const code = identity.code;
    try {
      if (navigator.clipboard && window.isSecureContext) await navigator.clipboard.writeText(code);
      else {
        const ta = document.createElement("textarea");
        ta.value = code; ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove();
      }
      toast(`房间码 ${code} 已复制，发给 TA 吧 💌`);
    } catch { toast(`房间码是 ${code}，手动复制发给 TA 哦`); }
  }

  // ============ 专注 ============
  async function startFocus() {
    try {
      await api(`/api/rooms/${identity.code}/focus/start`, {
        method: "POST", body: JSON.stringify({ duration: getDuration() }),
      });
      toast(`开始了 ${getDuration()} 分钟专注，安静陪你 💗`);
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function finishFocus() {
    try {
      const r = await api(`/api/rooms/${identity.code}/focus/finish`, { method: "POST", body: JSON.stringify({}) });
      if (r.newAchievements && r.newAchievements.length) enqueueRewards(r.newAchievements);
      toast(`本次专注 ${r.session.minutes} 分钟，背了 ${r.session.words} 个词 ✨`);
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function cancelFocus() {
    try {
      await api(`/api/rooms/${identity.code}/focus/cancel`, { method: "POST", body: JSON.stringify({}) });
      toast("已取消本次专注");
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function startTogether() {
    try {
      await api(`/api/rooms/${identity.code}/focus/together-start`, {
        method: "POST", body: JSON.stringify({ duration: getDuration() }),
      });
      toast("已邀请 TA 一起专注，等 TA 加入 💗");
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function joinTogether() {
    try {
      await api(`/api/rooms/${identity.code}/focus/together-join`, { method: "POST", body: JSON.stringify({}) });
      toast("TA 已加入，一起专注开始啦 ⏱");
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function finishTogether() {
    try {
      const r = await api(`/api/rooms/${identity.code}/focus/together-finish`, { method: "POST", body: JSON.stringify({}) });
      if (r.newAchievements && r.newAchievements.length) enqueueRewards(r.newAchievements);
      toast(`一起专注 ${r.minutes} 分钟，已共同记录 💗`);
      refreshState();
    } catch (e) { toast(e.message); }
  }
  async function cancelTogether() {
    try {
      await api(`/api/rooms/${identity.code}/focus/together-cancel`, { method: "POST", body: JSON.stringify({}) });
      toast("已取消一起专注");
      refreshState();
    } catch (e) { toast(e.message); }
  }

  // ============ 生词本间隔复习 ============
  function startReview() {
    const me = state.members[state.me];
    reviewWords = (me.wordBook || []).filter((b) => b.dueNow).map((b) => b.id);
    reviewIndex = 0;
    if (!reviewWords.length) { toast("暂时没有到期的生词，先去背新词吧 📖"); return; }
    renderReviewCard();
  }
  function renderReviewCard() {
    const box = $("review-card");
    if (reviewIndex >= reviewWords.length) {
      box.classList.add("hidden");
      toast("本轮到期生词复习完成啦 ✨");
      refreshState();
      return;
    }
    const wid = reviewWords[reviewIndex];
    const w = wordMap[currentExam()][wid];
    box.classList.remove("hidden");
    box.innerHTML = `
      <div class="tiny-hint" style="margin:0 0 8px">第 ${reviewIndex + 1} / ${reviewWords.length} 个到期词</div>
      <div class="rw-word">${esc(w.id)}</div>
      <div class="rw-phonetic">${esc(w.phonetic)}</div>
      <div class="rw-meaning">${esc(w.pos)} ${esc(w.meaning)}</div>
      <div class="love-box">
        <div class="love-box-head"><span>💌</span> 情话例句</div>
        <div class="love-en">${esc(w.loveExample)}</div>
        <div class="love-cn">${esc(w.loveCn)}</div>
      </div>
      <div class="answer-buttons">
        <button class="btn-known" data-remembered="1">😊 记住了</button>
        <button class="btn-unknown" data-remembered="0">🤔 还不熟</button>
      </div>
      <div class="review-next">记住了会按 1 天 / 3 天 / 7 天延长间隔，不熟则 10 分钟后再见</div>`;
  }
  async function reviewAnswer(remembered) {
    const wid = reviewWords[reviewIndex];
    try {
      const r = await api(`/api/rooms/${identity.code}/review`, {
        method: "POST", body: JSON.stringify({ wordId: wid, remembered }),
      });
      toast(r.graduated ? "这个词已经彻底掌握啦 🎉" : `下次复习：${r.nextLabel}`);
      reviewIndex += 1;
      renderReviewCard();
      refreshState();
    } catch (e) { toast(e.message); }
  }

  // ============ 选择题弹窗 ============
  function openQuiz(data, kicker) {
    quizSession = {
      quizId: data.quizId,
      questions: data.questions,
      index: 0,
      answers: [],
    };
    $("quiz-modal-kicker").textContent = kicker;
    renderQuizQuestion();
    $("quiz-modal-layer").classList.remove("hidden");
  }
  function renderQuizQuestion() {
    const q = quizSession;
    const cur = q.questions[q.index];
    $("quiz-modal-content").innerHTML = `
      <div class="quiz-progress">第 ${q.index + 1} / ${q.questions.length} 题 · 选出正确的中文释义</div>
      <div class="quiz-question">${esc(cur.word)}</div>
      <div class="quiz-phonetic">${esc(cur.phonetic)}</div>
      <div class="quiz-options">
        ${cur.options.map((opt, i) => `<button class="quiz-opt" data-opt="${i}">${String.fromCharCode(65 + i)}. ${esc(opt)}</button>`).join("")}
      </div>`;
    $("quiz-modal-content").querySelectorAll(".quiz-opt").forEach((btn) => {
      btn.addEventListener("click", () => chooseQuizOption(Number(btn.dataset.opt)));
    });
  }
  async function chooseQuizOption(idx) {
    const q = quizSession;
    if (!q) return;
    q.answers[q.index] = idx;
    const cur = q.questions[q.index];
    $("quiz-modal-content").querySelectorAll(".quiz-opt").forEach((btn) => {
      const i = Number(btn.dataset.opt);
      btn.disabled = true;
      if (i === cur.answerIndex) btn.classList.add("right");
      else if (i === idx) btn.classList.add("wrong");
    });
    await new Promise((r) => setTimeout(r, 450));
    if (q.index + 1 < q.questions.length) {
      q.index += 1;
      renderQuizQuestion();
    } else {
      try {
        const res = await api(`/api/rooms/${identity.code}/quiz/submit`, {
          method: "POST", body: JSON.stringify({ quizId: q.quizId, answers: q.answers }),
        });
        renderQuizResult(res);
        refreshState();
      } catch (e) { toast(e.message); }
    }
  }
  function renderQuizResult(res) {
    $("quiz-modal-content").innerHTML = `
      <div class="quiz-progress">答题完成</div>
      <div class="quiz-result-score">${res.score} / ${res.total} 分 💗</div>
      ${res.details.map((d) => `<div class="quiz-review-item">
        <b>${esc(d.word)}</b> ${esc(d.meaning)} <span class="${d.correct ? "ok" : "no"}">${d.correct ? "✓ 答对" : "✗ 答错"}</span>
        <div style="margin-top:3px">💌 ${esc(d.loveExample)}</div>
        <div>${esc(d.loveCn)}</div>
      </div>`).join("")}`;
  }

  // ============ 弹窗队列 ============
  function enqueueRewards(list) {
    rewardQueue.push(...list);
    if ($("modal-layer").classList.contains("hidden")) showNextReward();
  }
  function showNextReward() {
    if (!rewardQueue.length) { $("modal-layer").classList.add("hidden"); return; }
    const r = rewardQueue.shift();
    $("modal-icon").textContent = r.icon || "💌";
    $("modal-kicker").textContent = r.type === "focus"
      ? `专注成就 · ${r.minutes} 分钟`
      : (r.type === "milestone" ? `连续打卡 ${r.days} 天 · 特别奖励` : `今日目标达成 · 连续 ${r.streak} 天`);
    $("modal-title").textContent = r.title;
    $("modal-body").textContent = r.body;
    $("btn-modal-close").textContent = rewardQueue.length ? "下一份心意 →" : "收下这份心意 💗";
    $("modal-layer").classList.remove("hidden");
  }
  function showNoteModal(note) {
    noteModalWord = note;
    $("note-modal-from").textContent = `💌 ${note.fromName} 发来一句情话例句`;
    $("note-modal-word").textContent = note.word + " " + note.phonetic;
    $("note-modal-meaning").textContent = note.pos + " " + note.meaning;
    $("note-modal-en").textContent = note.loveExample;
    $("note-modal-cn").textContent = note.loveCn;
    $("note-modal-mnemonic").textContent = "💡 " + note.mnemonic;
    $("note-modal-layer").classList.remove("hidden");
  }

  // ============ 实时同步 ============
  function connectSSE() {
    if (es) es.close();
    const params = new URLSearchParams({ memberId: identity.memberId, token: identity.token });
    es = new EventSource(`/api/rooms/${identity.code}/events?${params}`);
    const handle = (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.state) state = data.state;
        renderAll();
        handleEvent(data.event);
      } catch { /* ignore malformed */ }
    };
    es.addEventListener("hello", handle);
    es.addEventListener("state", handle);
    es.onerror = () => {
      if (!navigator.onLine) toast("当前离线，界面可浏览；联网后会自动重连 💗");
    };
  }

  function handleEvent(ev) {
    if (!ev || !state) return;
    const p = state.partnerId ? state.members[state.partnerId] : null;
    const pName = p ? p.nickname : "TA";
    switch (ev.type) {
      case "cheer":
        if (ev.event.to === state.me && ev.event.from !== state.me)
          toast(`💗 ${ev.event.fromName} 给你打气：${ev.event.message}`);
        break;
      case "checkin":
        if (ev.memberId !== state.me)
          toast(`🎉 ${pName} 今天达标啦！连续打卡 ${ev.streak} 天`);
        break;
      case "goal_changed":
        if (ev.memberId !== state.me)
          toast(`${pName} 把每日目标改成了 ${p ? p.dailyGoal : ""} 个词`);
        break;
      case "note": {
        const n = ev.event;
        if (n.to === state.me && n.from !== state.me) {
          toast(`💌 ${n.fromName} 发来一句情话例句：${n.word}`);
          showNoteModal(n);
        }
        break;
      }
      case "focus_finished":
        if (ev.memberId !== state.me) toast(`⏱ ${pName} 完成了 ${ev.minutes} 分钟专注，背了 ${ev.words} 个词`);
        break;
      case "focus_achievement":
        if (ev.rewards && ev.rewards.length) enqueueRewards(ev.rewards);
        break;
      case "together_started":
        if (ev.initiatorId !== state.me) toast(`👥 ${ev.initiatorName} 邀请你一起专注 ${ev.duration} 分钟，去「专注」页加入吧`);
        break;
      case "together_joined":
        if (state.focusTogether && state.focusTogether.status === "running") toast("👥 双方就位，一起专注开始啦 💗");
        break;
      case "together_finished":
        toast(`👥 一起专注 ${ev.minutes} 分钟，已共同记录 💗`);
        break;
      case "quiz_challenge":
        if (ev.to === state.me) toast(`📝 ${ev.fromName} 给你出了 ${ev.count} 道抽查题，去「复习」页挑战吧`);
        break;
      case "quiz_result":
        if (ev.from === state.me) toast(`📝 ${ev.toName} 答完了你出的题，得分 ${ev.score}/${ev.total}`);
        else if (ev.to === state.me) toast(`📝 抽查完成，得分 ${ev.score}/${ev.total}`);
        break;
    }
  }

  // ============ 启动 ============
  function registerSW() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => { /* 非 https/本地环境不影响使用 */ });
    }
  }
  async function init() {
    bindEntry();
    bindMain();
    registerSW();
    try { await loadWords(); }
    catch (e) { toast(e.message || "词库加载失败，请联网后刷新重试"); return; }
    if (identity) {
      try {
        const data = await api(`/api/rooms/${identity.code}`);
        state = data.state;
        showMain();
        connectSSE();
      } catch (e) {
        // 断网时保留本机身份，恢复联网后仍可继续；仅身份失效才清除
        if (!/离线|网络开小差/.test(e.message)) saveIdentity(null);
        else toast(e.message);
      }
    }
  }
  init();
})();
