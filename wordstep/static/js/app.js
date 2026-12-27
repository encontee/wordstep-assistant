/* =========================================
   词阶 · Wordstep
   我的智能小助手 · 前端逻辑
   数据与测验状态都保存在服务端，浏览器只负责交互。
   ========================================= */

(function () {
  "use strict";

  var STATUS = {
    new: { label: "新词", cls: "is-new" },
    learning: { label: "复习中", cls: "is-learning" },
    mastered: { label: "已掌握", cls: "is-mastered" }
  };

  var PAGE_SIZE = 50;
  var PREVIEW_LIMIT = 200;
  var MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
  var MAX_AI_BATCHES = 30;

  /* ---------- 基础工具 ---------- */

  function $(id) {
    return document.getElementById(id);
  }

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function formatClock(seconds) {
    var s = Math.max(0, Math.floor(seconds || 0));
    return Math.floor(s / 60) + ":" + pad2(s % 60);
  }

  function formatDate(ts) {
    var d = new Date(ts);
    return d.getFullYear() + "/" + pad2(d.getMonth() + 1) + "/" + pad2(d.getDate());
  }

  function statusOf(word) {
    return STATUS[word && word.status] ? word.status : "new";
  }

  function validWordInput(word) {
    var text = String(word || "").trim();
    if (!text || text.length > 80) return false;
    if (!/[A-Za-z]/.test(text)) return false;
    return /^[A-Za-z][A-Za-z'’.\- ]*$/.test(text);
  }

  function percentText(accuracy) {
    if (!accuracy || accuracy.percent == null) return "—";
    return accuracy.percent + "%";
  }

  function accuracyFromStats(stats) {
    if (!stats || !stats.accuracy) return "—";
    if (stats.accuracy.total === 0) return "—";
    return stats.accuracy.percent + "%";
  }

  function cloneEntry(entry) {
    return {
      word: String(entry.word || ""),
      phonetic: String(entry.phonetic || ""),
      pos: String(entry.pos || ""),
      meaning: String(entry.meaning || "")
    };
  }

  function aiSummary(ai, multiline) {
    if (!ai || !ai.configured) {
      return "尚未配置 AI（在服务端 .env 中设置 AI_API_KEY、AI_MODEL、AI_BASE_URL 后重启服务）";
    }
    var parts = [ai.provider || "OpenAI 兼容", ai.model || "", ai.base_host || ""].filter(Boolean);
    if (multiline) {
      return parts.join(" · ") + "\n密钥只保存在服务端环境变量中，页面和备份都看不到它。";
    }
    return parts.join(" · ");
  }

  /* ---------- DOM ---------- */

  var E = {
    tabs: Array.prototype.slice.call(document.querySelectorAll(".tab")),
    views: {
      today: $("view-today"),
      library: $("view-library"),
      records: $("view-records")
    },
    topbar: document.querySelector(".topbar"),

    themeToggle: $("themeToggle"),
    settingsBtn: $("settingsBtn"),
    importBtn: $("importBtn"),

    todayContent: $("todayContent"),
    todayEmpty: $("todayEmpty"),
    emptyEyebrow: document.querySelector("#todayEmpty .eyebrow"),
    emptyTitle: document.querySelector("#todayEmpty h1"),
    emptySub: document.querySelector("#todayEmpty .empty-sub"),
    emptySteps: document.querySelector("#todayEmpty .empty-steps"),
    emptyImportBtn: $("emptyImportBtn"),
    sampleBtn: $("sampleBtn"),
    emptyRecordsBtn: $("emptyRecordsBtn"),

    todayEyebrow: $("todayEyebrow"),
    todayCount: $("todayCount"),
    masteryRing: $("masteryRing"),
    masteryPercent: $("masteryPercent"),
    masteredLabel: $("masteredLabel"),
    totalWordLabel: $("totalWordLabel"),
    statTotal: $("statTotal"),
    statMastered: $("statMastered"),
    statAccuracy: $("statAccuracy"),
    statUnassigned: $("statUnassigned"),

    wordPanel: $("wordPanel"),
    todayWords: $("todayWords"),
    toggleMeaningBtn: $("toggleMeaningBtn"),
    aiFillBtn: $("aiFillBtn"),
    missingBanner: $("missingBanner"),
    missingText: $("missingText"),
    missingFixBtn: $("missingFixBtn"),
    todayFootNote: $("todayFootNote"),
    editTodayBtn: $("editTodayBtn"),
    startQuizBtn: $("startQuizBtn"),

    dayNumber: $("dayNumber"),
    dayBadge: $("dayBadge"),
    dayProgressText: $("dayProgressText"),
    dayBarWrap: $("dayBarWrap"),
    dayBar: $("dayBar"),
    goalDisplay: $("goalDisplay"),
    remainingWords: $("remainingWords"),
    estimateDays: $("estimateDays"),
    adjustGoalBtn: $("adjustGoalBtn"),
    planStartBtn: $("planStartBtn"),

    aiDot: $("aiDot"),
    aiStatus: $("aiStatus"),
    aiConfigBtn: $("aiConfigBtn"),

    libraryCount: $("libraryCount"),
    libraryMissing: $("libraryMissing"),
    addWordBtn: $("addWordBtn"),
    libraryAiBtn: $("libraryAiBtn"),
    libraryImportBtn: $("libraryImportBtn"),
    searchInput: $("searchInput"),
    filterButtons: Array.prototype.slice.call(document.querySelectorAll(".filter")),
    libraryBody: $("libraryBody"),
    libraryEmpty: $("libraryEmpty"),
    libraryEmptyTitle: $("libraryEmptyTitle"),
    libraryEmptyHint: document.querySelector("#libraryEmpty span"),
    libraryPager: $("libraryPager"),
    pagerInfo: $("pagerInfo"),
    prevPageBtn: $("prevPageBtn"),
    nextPageBtn: $("nextPageBtn"),

    recordsReviewBtn: $("recordsReviewBtn"),
    recordMastered: $("recordMastered"),
    recordLearning: $("recordLearning"),
    recordAccuracy: $("recordAccuracy"),
    recordDays: $("recordDays"),
    masteryBar: $("masteryBar"),
    legendMastered: $("legendMastered"),
    legendLearning: $("legendLearning"),
    legendNew: $("legendNew"),
    historyList: $("historyList"),
    historyEmpty: $("historyEmpty"),

    footerExportBtn: $("footerExportBtn"),
    footerImportBtn: $("footerImportBtn"),
    footerResetBtn: $("footerResetBtn"),
    backupFileInput: $("backupFileInput"),

    quizOverlay: $("quizOverlay"),
    closeQuizBtn: $("closeQuizBtn"),
    quizBar: $("quizBar"),
    quizCounter: $("quizCounter"),
    quizScore: $("quizScore"),
    reviewCard: $("reviewCard"),
    reviewKicker: $("reviewKicker"),
    reviewTitle: $("reviewTitle"),
    reviewSub: $("reviewSub"),
    reviewCount: $("reviewCount"),
    reviewList: $("reviewList"),
    beginQuizBtn: $("beginQuizBtn"),
    quizCard: $("quizCard"),
    quizRound: $("quizRound"),
    quizDirection: $("quizDirection"),
    quizPrompt: $("quizPrompt"),
    quizPromptSub: $("quizPromptSub"),
    quizOptions: $("quizOptions"),
    quizFeedback: $("quizFeedback"),
    feedbackTitle: $("feedbackTitle"),
    feedbackText: $("feedbackText"),
    quizHint: $("quizHint"),
    nextBtn: $("nextBtn"),
    resultCard: $("resultCard"),
    resultPercent: $("resultPercent"),
    resultKicker: $("resultKicker"),
    resultTitle: $("resultTitle"),
    resultSub: $("resultSub"),
    resultCorrect: $("resultCorrect"),
    resultWrong: $("resultWrong"),
    resultTotal: $("resultTotal"),
    resultTime: $("resultTime"),
    resultWrongBlock: $("resultWrongBlock"),
    resultWrongChips: $("resultWrongChips"),
    retryWrongBtn: $("retryWrongBtn"),
    finishResultBtn: $("finishResultBtn"),

    importDialog: $("importDialog"),
    importStepSource: $("importStepSource"),
    importStepPreview: $("importStepPreview"),
    dropzone: $("dropzone"),
    fileInput: $("fileInput"),
    pasteInput: $("pasteInput"),
    parsePasteBtn: $("parsePasteBtn"),
    previewCount: $("previewCount"),
    previewSource: $("previewSource"),
    previewWarnings: $("previewWarnings"),
    previewBody: $("previewBody"),
    reparseBtn: $("reparseBtn"),
    replaceWarning: $("replaceWarning"),
    importFootNote: $("importFootNote"),
    confirmImportBtn: $("confirmImportBtn"),
    importModes: Array.prototype.slice.call(document.querySelectorAll("input[name='importMode']")),

    wordDialog: $("wordDialog"),
    wordDialogTitle: $("wordDialogTitle"),
    wordForm: $("wordForm"),
    editWordId: $("editWordId"),
    wordInput: $("wordInput"),
    phoneticInput: $("phoneticInput"),
    posInput: $("posInput"),
    meaningInput: $("meaningInput"),
    wordFormError: $("wordFormError"),
    deleteWordBtn: $("deleteWordBtn"),

    settingsDialog: $("settingsDialog"),
    settingsForm: $("settingsForm"),
    dailyGoalInput: $("dailyGoalInput"),
    aiServerSummary: $("aiServerSummary"),
    testApiBtn: $("testApiBtn"),
    apiTestStatus: $("apiTestStatus"),
    exportBtn: $("exportBtn"),
    importBackupBtn: $("importBackupBtn"),
    resetAllBtn: $("resetAllBtn"),
    settingsBackupInput: $("settingsBackupInput"),

    aiDialog: $("aiDialog"),
    aiCloseBtn: $("aiCloseBtn"),
    aiIntro: $("aiIntro"),
    aiConfigSummary: $("aiConfigSummary"),
    aiProgress: $("aiProgress"),
    aiBar: $("aiBar"),
    aiProgressText: $("aiProgressText"),
    aiLog: $("aiLog"),
    aiError: $("aiError"),
    aiSettingsBtn: $("aiSettingsBtn"),
    startAiBtn: $("startAiBtn"),

    confirmDialog: $("confirmDialog"),
    confirmForm: $("confirmForm"),
    confirmTitle: $("confirmTitle"),
    confirmMessage: $("confirmMessage"),
    confirmOk: $("confirmOk"),

    toast: $("toast")
  };

  /* ---------- 界面状态 ---------- */

  var ui = {
    view: "today",
    filter: "all",
    search: "",
    page: 1,
    meaningsHidden: false,
    today: null,
    library: null,
    records: null,
    settings: null,
    loadToken: 0,
    searchTimer: null,
    confirmAction: null,
    aiRunning: false,
    aiAbort: null,
    toastTimer: null,
    quiz: null,
    result: null,
    startingQuiz: false,
    working: false
  };

  /* ---------- Toast / 对话框 ---------- */

  function toast(message, type) {
    if (!E.toast) return;
    E.toast.textContent = message;
    E.toast.className = "toast is-visible" + (type === "error" ? " is-error" : "");
    clearTimeout(ui.toastTimer);
    ui.toastTimer = setTimeout(function () {
      E.toast.className = "toast";
    }, 3000);
  }

  function askConfirm(title, message, okText, action) {
    E.confirmTitle.textContent = title;
    E.confirmMessage.textContent = message;
    E.confirmOk.textContent = okText || "确认";
    ui.confirmAction = action;
    if (!E.confirmDialog.open) E.confirmDialog.showModal();
  }

  E.confirmForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var action = ui.confirmAction;
    ui.confirmAction = null;
    E.confirmDialog.close();
    if (typeof action === "function") {
      Promise.resolve()
        .then(action)
        .catch(function (error) {
          toast((error && error.message) || "操作失败", "error");
        });
    }
  });

  E.confirmDialog.addEventListener("close", function () {
    ui.confirmAction = null;
  });

  /* ---------- API ---------- */

  function apiRequest(path, options) {
    options = options || {};
    var method = (options.method || "GET").toUpperCase();
    var headers = {};
    var body;
    if (method !== "GET" && method !== "HEAD") {
      headers["X-Requested-With"] = "Wordstep";
    }
    if (options.formData instanceof FormData) {
      body = options.formData;
    } else if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
    return fetch(path, {
      method: method,
      headers: headers,
      body: body,
      credentials: "same-origin",
      signal: options.signal
    })
      .then(function (response) {
        return response.text().then(function (text) {
          var data = null;
          try {
            data = text ? JSON.parse(text) : null;
          } catch (error) {
            data = null;
          }
          if (!response.ok) {
            var message =
              data && data.error && data.error.message
                ? data.error.message
                : "请求失败（" + response.status + "）";
            var apiError = new Error(message);
            apiError.status = response.status;
            apiError.code = data && data.error ? data.error.code : "";
            throw apiError;
          }
          return data;
        });
      })
      .catch(function (error) {
        if (error && error.name === "AbortError") throw error;
        if (error instanceof TypeError) {
          var networkError = new Error("网络连接失败，请确认本地服务仍在运行");
          networkError.cause = error;
          throw networkError;
        }
        throw error;
      });
  }

  /* ---------- 主题 ---------- */

  function applyTheme(theme) {
    var next = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", next);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", next === "dark" ? "#101416" : "#f4f0e6");
    if (E.themeToggle) {
      E.themeToggle.setAttribute("aria-pressed", next === "dark" ? "true" : "false");
      E.themeToggle.setAttribute("aria-label", next === "dark" ? "切换到浅色主题" : "切换到深色主题");
    }
  }

  E.themeToggle.addEventListener("click", function () {
    var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem("wordstep:theme", next);
    } catch (error) {}
  });

  /* ---------- 顶栏滚动 ---------- */

  var scrollTicking = false;
  function updateScrolled() {
    if (E.topbar) E.topbar.classList.toggle("is-scrolled", (window.scrollY || 0) > 8);
  }
  window.addEventListener(
    "scroll",
    function () {
      if (scrollTicking) return;
      scrollTicking = true;
      requestAnimationFrame(function () {
        updateScrolled();
        scrollTicking = false;
      });
    },
    { passive: true }
  );

  /* ---------- 数据加载 ---------- */

  function refreshToday() {
    return apiRequest("/api/today")
      .then(function (data) {
        ui.today = data;
        if (!ui.settings) {
          ui.settings = {
            daily_goal: data.settings.daily_goal,
            ai: data.ai
          };
        }
        renderToday();
      })
      .catch(function (error) {
        toast(error.message || "加载失败", "error");
      });
  }

  function refreshLibrary() {
    var token = ++ui.loadToken;
    var params = new URLSearchParams({
      search: ui.search,
      filter: ui.filter,
      page: String(ui.page)
    });
    return apiRequest("/api/library?" + params.toString())
      .then(function (data) {
        if (token !== ui.loadToken) return;
        ui.library = data;
        ui.page = data.page;
        renderLibrary();
      })
      .catch(function (error) {
        if (token !== ui.loadToken) return;
        toast(error.message || "加载词库失败", "error");
      });
  }

  function refreshRecords() {
    return apiRequest("/api/records")
      .then(function (data) {
        ui.records = data;
        renderRecords();
      })
      .catch(function (error) {
        toast(error.message || "加载记录失败", "error");
      });
  }

  function refreshAll() {
    return refreshToday().then(function () {
      if (ui.view === "library") return refreshLibrary();
      if (ui.view === "records") return refreshRecords();
      return undefined;
    });
  }

  /* ---------- 今日 ---------- */

  function updateAiStatus(ai) {
    var configured = !!(ai && ai.configured);
    E.aiStatus.textContent = configured
      ? "已配置 · " + (ai.provider || "AI") + " / " + (ai.model || "")
      : "尚未配置 AI（核心功能照常工作）";
    E.aiDot.classList.toggle("is-ready", configured);
    if (configured && ai.base_host) {
      E.aiStatus.title = "接口主机：" + ai.base_host + "；密钥只保存在服务端环境变量中";
    } else {
      E.aiStatus.title = "AI 是可选增强功能，不影响导入、计划、测验和记录";
    }
  }

  function renderToday() {
    var data = ui.today;
    if (!data) return;
    updateAiStatus(data.ai);

    if (!data.has_words) {
      showTodayEmpty(false);
      return;
    }
    if (data.all_done) {
      showTodayEmpty(true);
      return;
    }
    if (!data.day) {
      showTodayEmpty(false);
      return;
    }

    E.todayContent.hidden = false;
    E.todayEmpty.hidden = true;

    var stats = data.stats;
    var words = data.words || [];
    var missing = words.filter(function (word) {
      return !word.pos || !word.meaning;
    });
    var noMeaning = words.filter(function (word) {
      return !word.meaning;
    });
    var pct = stats.total ? Math.round((stats.mastered / stats.total) * 100) : 0;

    E.todayEyebrow.textContent = "DAY " + data.day.number + " · " + words.length + " WORDS";
    E.todayCount.textContent = String(words.length);
    E.masteryRing.style.setProperty("--pct", String(pct));
    E.masteryPercent.textContent = pct + "%";
    E.masteredLabel.textContent = String(stats.mastered);
    E.totalWordLabel.textContent = String(stats.total);
    E.statTotal.textContent = String(stats.total);
    E.statMastered.textContent = String(stats.mastered);
    E.statAccuracy.textContent = accuracyFromStats(stats);
    E.statUnassigned.textContent = String(stats.unassigned);

    E.dayNumber.textContent = String(data.day.number);
    E.dayBadge.textContent = words.every(function (word) {
      return word.status === "new";
    })
      ? "待开始"
      : "进行中";
    E.dayProgressText.textContent = "已掌握 " + stats.mastered + " / " + stats.total + " 个词";
    E.dayBar.style.width = pct + "%";
    E.dayBarWrap.setAttribute("aria-valuenow", String(pct));
    E.goalDisplay.textContent = String(data.plan.daily_goal);
    E.remainingWords.textContent = String(data.plan.unassigned);
    E.estimateDays.textContent = String(data.plan.estimate_days);

    E.toggleMeaningBtn.textContent = ui.meaningsHidden ? "显示释义" : "隐藏释义";
    E.toggleMeaningBtn.setAttribute("aria-pressed", ui.meaningsHidden ? "true" : "false");

    if (missing.length) {
      E.missingBanner.hidden = false;
      E.missingText.textContent =
        "有 " + missing.length + " 个单词缺少词性或释义" +
        (noMeaning.length ? "，其中 " + noMeaning.length + " 个缺少释义" : "") +
        "。补全后测验会更完整。";
    } else {
      E.missingBanner.hidden = true;
    }

    var blocked = noMeaning.length > 0;
    var startLabel = blocked
      ? "补全释义后可测验"
      : "先看单词，再测验 · " + words.length * 2 + " 题";
    [E.startQuizBtn, E.planStartBtn].forEach(function (button) {
      if (!button) return;
      button.disabled = blocked;
      button.textContent = startLabel;
      button.title = blocked ? "还有单词缺少中文释义，无法生成完整题目" : "";
    });
    E.todayFootNote.textContent = blocked
      ? "还有 " + noMeaning.length + " 个词缺少释义。可以先手动编辑，或让 AI 补全。"
      : "开始后会先进入单词预览，看完再作答；共 " + words.length * 2 + " 题。";

    renderTodayWords(words);
  }

  function renderTodayWords(words) {
    var fragment = document.createDocumentFragment();
    var head = make("div", "word-head");
    head.setAttribute("role", "presentation");
    ["", "单词", "词性", "释义", "状态"].forEach(function (label) {
      head.appendChild(make("span", "", label));
    });
    fragment.appendChild(head);

    words.forEach(function (word, index) {
      var row = make("div", "word-row");
      row.setAttribute("role", "listitem");
      row.dataset.id = String(word.id);

      row.appendChild(make("span", "word-index", pad2(index + 1)));

      var main = make("div", "word-main");
      main.appendChild(make("div", "word-en", word.word));
      if (word.phonetic) {
        main.appendChild(make("div", "word-phonetic", word.phonetic));
      }
      var lacks = [];
      if (!word.pos) lacks.push("缺词性");
      if (!word.meaning) lacks.push("缺释义");
      if (lacks.length) main.appendChild(make("span", "missing-tag", lacks.join(" · ")));
      row.appendChild(main);

      var posCell = make("div", "word-pos");
      posCell.appendChild(
        make("span", "pos-tag" + (word.pos ? "" : " is-empty"), word.pos || "缺词性")
      );
      row.appendChild(posCell);

      var meaning = make(
        "div",
        "word-meaning" + (word.meaning ? "" : " is-empty"),
        word.meaning || "缺少释义"
      );
      if (word.meaning && ui.meaningsHidden) {
        meaning.classList.add("is-hidden");
        meaning.setAttribute("title", "点击显示释义");
        meaning.addEventListener("click", function () {
          row.classList.add("is-revealed");
        });
      }
      row.appendChild(meaning);

      var statusCell = make("div", "word-status");
      var info = STATUS[statusOf(word)];
      statusCell.appendChild(make("span", "status-pill " + info.cls, info.label));
      row.appendChild(statusCell);

      fragment.appendChild(row);
    });

    E.todayWords.replaceChildren(fragment);
  }

  function showTodayEmpty(allDone) {
    E.todayContent.hidden = true;
    E.todayEmpty.hidden = false;

    if (allDone) {
      var finished = (ui.today && ui.today.stats && ui.today.stats.completed_days) || 0;
      E.emptyEyebrow.textContent = "ALL DONE";
      E.emptyTitle.innerHTML = "词库里的词，<br>已经全部排进计划了。";
      E.emptySub.textContent =
        "你完成了 " + finished + " 天的学习。可以导入新的词表，或者回到词库复习之前的内容。";
      E.emptyImportBtn.textContent = "导入更多词表";
      E.sampleBtn.hidden = true;
      E.emptyRecordsBtn.hidden = false;
      E.emptySteps.hidden = true;
    } else {
      E.emptyEyebrow.textContent = "GET STARTED";
      E.emptyTitle.innerHTML = "把一份词表，<br>变成每天能完成的小任务。";
      E.emptySub.textContent =
        "支持 Word、TXT、CSV、JSON。导入后按每天的数量自动分组，学完一组再进入下一组。";
      E.emptyImportBtn.textContent = "导入第一份词表";
      E.sampleBtn.hidden = false;
      E.emptyRecordsBtn.hidden = true;
      E.emptySteps.hidden = false;
    }
  }

  /* ---------- 词库 ---------- */

  function renderLibrary() {
    var data = ui.library;
    if (!data) return;

    E.libraryCount.textContent = String(data.total_words);
    E.libraryMissing.textContent = String(data.missing_words);
    E.filterButtons.forEach(function (button) {
      var active = button.dataset.filter === ui.filter;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (E.searchInput.value !== ui.search) {
      E.searchInput.value = ui.search;
    }

    var fragment = document.createDocumentFragment();
    data.items.forEach(function (word) {
      var tr = document.createElement("tr");

      var wordTd = make("td", "word-cell");
      wordTd.appendChild(make("strong", "", word.word));
      if (word.phonetic) wordTd.appendChild(make("small", "", word.phonetic));
      tr.appendChild(wordTd);

      var posTd = make("td");
      posTd.appendChild(
        make("span", "pos-tag" + (word.pos ? "" : " is-empty"), word.pos || "缺词性")
      );
      tr.appendChild(posTd);

      var meaningTd = make(
        "td",
        "meaning-cell" + (word.meaning ? "" : " is-empty"),
        word.meaning || "缺少释义"
      );
      tr.appendChild(meaningTd);

      var statusTd = make("td");
      var info = STATUS[statusOf(word)];
      statusTd.appendChild(make("span", "status-dot " + info.cls, info.label));
      tr.appendChild(statusTd);

      var actionTd = make("td", "td-actions");
      var actions = make("div", "row-actions");
      var edit = make("button", "row-action", "编辑");
      edit.type = "button";
      edit.addEventListener("click", function () {
        openWordDialog(word);
      });
      var del = make("button", "row-action is-danger", "删除");
      del.type = "button";
      del.addEventListener("click", function () {
        confirmDeleteWord(word);
      });
      actions.appendChild(edit);
      actions.appendChild(del);
      actionTd.appendChild(actions);
      tr.appendChild(actionTd);

      fragment.appendChild(tr);
    });
    E.libraryBody.replaceChildren(fragment);

    var isEmpty = data.items.length === 0;
    E.libraryEmpty.hidden = !isEmpty;
    if (isEmpty) {
      if (data.total_words === 0) {
        E.libraryEmptyTitle.textContent = "词库还是空的";
        E.libraryEmptyHint.textContent = "导入一份 Word 或 TXT 词表，开始建立你的学习计划。";
      } else {
        E.libraryEmptyTitle.textContent = "没有符合条件的单词";
        E.libraryEmptyHint.textContent = "换个关键词或筛选条件试试。";
      }
    }

    E.libraryPager.hidden = isEmpty || data.pages <= 1;
    E.pagerInfo.textContent =
      "第 " + data.page + " / " + data.pages + " 页 · " + data.filtered_total + " 个词";
    E.prevPageBtn.disabled = data.page <= 1;
    E.nextPageBtn.disabled = data.page >= data.pages;
  }

  /* ---------- 记录 ---------- */

  function renderRecords() {
    var data = ui.records;
    if (!data) return;
    var stats = data.stats;

    E.recordMastered.textContent = String(stats.mastered);
    E.recordLearning.textContent = String(stats.learning);
    E.recordAccuracy.textContent = accuracyFromStats(stats);
    E.recordDays.textContent = String(stats.completed_days);
    E.legendMastered.textContent = String(stats.mastered);
    E.legendLearning.textContent = String(stats.learning);
    E.legendNew.textContent = String(stats.new);
    var pct = stats.total ? Math.round((stats.mastered / stats.total) * 100) : 0;
    E.masteryBar.style.width = pct + "%";

    var fragment = document.createDocumentFragment();
    data.history.forEach(function (day) {
      var total = day.total || day.word_count * 2;
      var pct = total ? Math.round((day.correct / total) * 100) : null;

      var item = make("li", "history-item");
      item.appendChild(make("span", "history-day", String(day.number)));

      var main = make("div", "history-main");
      main.appendChild(make("strong", "", "第 " + day.number + " 天 · " + day.word_count + " 个词"));
      main.appendChild(
        make(
          "span",
          "",
          formatDate(day.completed_at) +
            " · 答对 " +
            day.correct +
            " / " +
            total +
            (day.wrong_count ? " · 错词 " + day.wrong_count + " 个" : "")
        )
      );
      item.appendChild(main);

      var score = make("div", "history-score", pct == null ? "—" : String(pct));
      if (pct != null) score.appendChild(make("small", "", "%"));
      item.appendChild(score);
      fragment.appendChild(item);
    });
    E.historyList.replaceChildren(fragment);
    E.historyEmpty.hidden = data.history.length > 0;
  }

  /* ---------- 视图切换 ---------- */

  function switchView(view) {
    if (!E.views[view]) return;
    ui.view = view;
    Object.keys(E.views).forEach(function (key) {
      E.views[key].hidden = key !== view;
    });
    E.tabs.forEach(function (tab) {
      var active = tab.dataset.view === view;
      tab.classList.toggle("is-active", active);
      if (active) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    });
    window.scrollTo({ top: 0, behavior: "auto" });

    if (view === "today") {
      if (ui.today) renderToday();
      refreshToday();
    } else if (view === "library") {
      if (ui.library) renderLibrary();
      refreshLibrary();
    } else if (view === "records") {
      if (ui.records) renderRecords();
      refreshRecords();
    }
  }

  /* ---------- 设置 ---------- */

  function fillSettings(data) {
    ui.settings = data;
    E.dailyGoalInput.value = String(data.daily_goal);
    E.aiServerSummary.textContent = aiSummary(data.ai, false);
    E.apiTestStatus.textContent = "";
    E.apiTestStatus.className = "api-test-status";
    E.testApiBtn.disabled = !(data.ai && data.ai.configured);
  }

  function openSettings() {
    return apiRequest("/api/settings")
      .then(function (data) {
        fillSettings(data);
        if (!E.settingsDialog.open) E.settingsDialog.showModal();
      })
      .catch(function (error) {
        toast(error.message || "加载设置失败", "error");
      });
  }

  E.settingsBtn.addEventListener("click", function () {
    openSettings();
  });

  E.adjustGoalBtn.addEventListener("click", function () {
    openSettings().then(function () {
      setTimeout(function () {
        E.dailyGoalInput.focus();
        E.dailyGoalInput.select();
      }, 60);
    });
  });

  E.settingsForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var raw = E.dailyGoalInput.value.trim();
    var goal = Number(raw);
    if (!isFinite(goal) || Math.round(goal) !== goal || goal < 1 || goal > 100) {
      toast("每日数量必须是 1–100 的整数", "error");
      E.dailyGoalInput.focus();
      return;
    }
    var oldGoal = ui.settings ? ui.settings.daily_goal : null;
    apiRequest("/api/settings", { method: "POST", body: { daily_goal: goal } })
      .then(function (data) {
        E.settingsDialog.close();
        return refreshAll().then(function () {
          toast(
            oldGoal !== null && oldGoal !== data.daily_goal
              ? "设置已保存 · 每日 " + data.daily_goal + " 个词，今天的任务已重新划分"
              : "设置已保存"
          );
        });
      })
      .catch(function (error) {
        toast(error.message || "保存设置失败", "error");
      });
  });

  E.testApiBtn.addEventListener("click", function () {
    if (E.testApiBtn.disabled) return;
    E.testApiBtn.disabled = true;
    E.testApiBtn.textContent = "测试中…";
    E.apiTestStatus.textContent = "正在连接…";
    E.apiTestStatus.className = "api-test-status";
    apiRequest("/api/ai/test", { method: "POST" })
      .then(function () {
        E.apiTestStatus.textContent = "连接成功，AI 可以使用";
        E.apiTestStatus.className = "api-test-status is-ok";
      })
      .catch(function (error) {
        E.apiTestStatus.textContent = error.message || "连接失败";
        E.apiTestStatus.className = "api-test-status is-error";
      })
      .then(function () {
        E.testApiBtn.disabled = false;
        E.testApiBtn.textContent = "测试连接";
      });
  });

  /* ---------- AI 补全 ---------- */

  function openAiDialog() {
    return apiRequest("/api/ai/status")
      .then(function (status) {
        ui.aiStatus = status;
        var missing = status.missing || { total: 0, missing_pos: 0, missing_meaning: 0 };
        if (!missing.total) {
          toast("词库里的单词信息都很完整");
          return;
        }
        E.aiIntro.textContent =
          "共有 " + missing.total + " 个单词需要补全：缺少词性 " + missing.missing_pos +
          " 个，缺少释义 " + missing.missing_meaning + " 个。AI 只会补全空着的字段，不会覆盖已有内容。";
        E.aiConfigSummary.textContent = aiSummary(status, true);
        E.aiProgress.hidden = true;
        E.aiBar.style.width = "0%";
        E.aiLog.textContent = "";
        E.aiError.hidden = true;
        E.startAiBtn.disabled = false;
        E.startAiBtn.textContent = "开始补全";
        ui.aiRunning = false;
        if (!E.aiDialog.open) E.aiDialog.showModal();
      })
      .catch(function (error) {
        toast(error.message || "读取 AI 状态失败", "error");
      });
  }

  E.aiFillBtn.addEventListener("click", openAiDialog);
  E.libraryAiBtn.addEventListener("click", openAiDialog);
  E.missingFixBtn.addEventListener("click", openAiDialog);

  E.aiConfigBtn.addEventListener("click", function () {
    openSettings();
  });
  E.aiSettingsBtn.addEventListener("click", function () {
    if (E.aiDialog.open) E.aiDialog.close();
    openSettings();
  });

  E.aiDialog.addEventListener("close", function () {
    if (ui.aiAbort) {
      ui.aiAbort.abort();
      ui.aiAbort = null;
    }
    ui.aiRunning = false;
  });

  E.startAiBtn.addEventListener("click", function () {
    if (ui.aiRunning) return;
    apiRequest("/api/ai/status")
      .then(function (status) {
        ui.aiStatus = status;
        if (!status.missing || !status.missing.total) {
          toast("已经不需要补全了");
          if (E.aiDialog.open) E.aiDialog.close();
          refreshAll();
          return;
        }
        if (!status.configured) {
          if (E.aiDialog.open) E.aiDialog.close();
          openSettings();
          toast("请先在服务端环境变量中配置 AI", "error");
          return;
        }
        startAiFill();
      })
      .catch(function (error) {
        toast(error.message || "读取 AI 状态失败", "error");
      });
  });

  function startAiFill() {
    ui.aiRunning = true;
    ui.aiAbort = new AbortController();
    var controller = ui.aiAbort;
    var totalMissing = (ui.aiStatus && ui.aiStatus.missing && ui.aiStatus.missing.total) || 0;
    var remaining = totalMissing;
    var filled = 0;
    var batch = 0;

    E.startAiBtn.disabled = true;
    E.startAiBtn.textContent = "补全中…";
    E.aiProgress.hidden = false;
    E.aiError.hidden = true;
    E.aiLog.textContent = "";
    E.aiBar.style.width = "0%";

    function log(line) {
      E.aiLog.textContent += line + "\n";
    }

    function finish(message, success) {
      if (success) {
        E.aiProgressText.textContent = message;
        E.startAiBtn.textContent = remaining > 0 ? "再次尝试" : "已完成";
        E.startAiBtn.disabled = remaining === 0;
        toast(message);
      } else {
        E.aiProgressText.textContent = "补全中断";
        E.startAiBtn.textContent = "重试";
        E.startAiBtn.disabled = false;
      }
      ui.aiRunning = false;
      ui.aiAbort = null;
      return refreshAll();
    }

    function step() {
      if (controller.signal.aborted) return Promise.resolve();
      if (remaining <= 0) {
        return finish("完成。补全了 " + filled + " 项，所有缺失信息都已补全。", true);
      }
      if (batch >= MAX_AI_BATCHES) {
        return finish(
          "已处理 " + batch + " 批，还有 " + remaining + " 个单词未补齐，可以再次点击开始补全。",
          remaining === 0
        );
      }
      batch += 1;
      E.aiProgressText.textContent =
        "正在处理第 " + batch + " 批（本轮已完成 " + filled + " 项补全，剩余 " + remaining + " 个单词）…";
      log("第 " + batch + " 批：请求中…");
      return apiRequest("/api/ai/fill", {
        method: "POST",
        body: {},
        signal: controller.signal
      })
        .then(function (result) {
          filled += result.updated_fields || 0;
          remaining = result.remaining || 0;
          E.aiLog.textContent = E.aiLog.textContent.replace(
            /请求中…\n$/,
            "补全 " + result.updated_fields + " 项，剩余 " + remaining + " 个\n"
          );
          E.aiBar.style.width = totalMissing
            ? Math.min(100, Math.round(((totalMissing - remaining) / totalMissing) * 100)) + "%"
            : "100%";
          if (result.updated_fields === 0 && remaining > 0) {
            throw new Error("AI 没有返回可写入的有效字段，请检查模型配置或稍后重试");
          }
          return step();
        })
        .catch(function (error) {
          if (error && error.name === "AbortError") {
            ui.aiRunning = false;
            ui.aiAbort = null;
            return undefined;
          }
          E.aiError.hidden = false;
          E.aiError.textContent = error.message || "补全失败";
          log("错误：" + (error.message || "未知错误"));
          return finish("补全中断，已保留成功的部分", false);
        });
    }

    step().catch(function (error) {
      E.aiError.hidden = false;
      E.aiError.textContent = error.message || "补全失败";
      ui.aiRunning = false;
      ui.aiAbort = null;
    });
  }

  /* ---------- 测验 ---------- */

  function startQuizMode(mode, sourceQuizId) {
    if (ui.startingQuiz) return Promise.resolve();
    ui.startingQuiz = true;
    var body = { mode: mode };
    if (sourceQuizId) body.source_quiz_id = sourceQuizId;
    return apiRequest("/api/quiz/start", { method: "POST", body: body })
      .then(function (data) {
        openQuiz(data);
      })
      .catch(function (error) {
        toast(error.message || "无法开始测验", "error");
      })
      .then(function () {
        ui.startingQuiz = false;
      });
  }

  function startTodayQuiz() {
    if (!ui.today || !ui.today.day) {
      toast("今天没有新的学习任务");
      return;
    }
    startQuizMode("main");
  }

  function openQuiz(data) {
    ui.quiz = {
      quiz_id: data.quiz_id,
      mode: data.mode,
      day_id: data.day_id,
      day_number: data.day_number,
      review_words: data.review_words || [],
      questions: data.questions || [],
      total_questions: data.total_questions,
      total_words: data.total_words,
      index: 0,
      started: false,
      answeredCount: 0,
      correctCount: 0,
      currentAnswered: false,
      busy: false
    };
    ui.result = null;

    E.quizOverlay.hidden = false;
    document.body.classList.add("is-quizzing");
    E.quizCard.hidden = true;
    E.resultCard.hidden = true;
    E.reviewCard.hidden = false;
    E.quizOverlay.scrollTop = 0;
    renderReview();
  }

  function renderReview() {
    var quiz = ui.quiz;
    if (!quiz) return;
    var isRetry = quiz.mode === "retry";

    E.reviewKicker.textContent = isRetry ? "RETRY PREVIEW" : "BEFORE THE QUIZ";
    E.reviewTitle.textContent = isRetry ? "先看一遍这些错词" : "先看一遍今天的词";
    E.reviewSub.textContent = isRetry
      ? "先复习一下这些答错的词，重练同样会打乱顺序。"
      : "测试会打乱单词顺序，英译汉、汉译英各一轮。看完再开始作答。";
    E.reviewCount.textContent = quiz.total_words + " 个词 · " + quiz.total_questions + " 题";
    E.beginQuizBtn.disabled = false;
    E.beginQuizBtn.textContent = (isRetry ? "开始重练" : "开始测验") + " · " + quiz.total_questions + " 题";

    var fragment = document.createDocumentFragment();
    quiz.review_words.forEach(function (word) {
      var item = make("div", "review-item");
      var line = make("div", "review-word-line");
      line.appendChild(make("strong", "review-word", word.word));
      if (word.phonetic) line.appendChild(make("span", "review-phonetic", word.phonetic));
      if (word.pos) line.appendChild(make("span", "pos-tag", word.pos));
      item.appendChild(line);
      item.appendChild(make("p", "review-meaning", word.meaning || "缺少释义"));
      fragment.appendChild(item);
    });
    E.reviewList.replaceChildren(fragment);
    E.quizCounter.textContent = quiz.total_words + " 个词";
    E.quizScore.textContent = isRetry ? "错词重练" : "先看一遍";
    E.quizBar.style.width = "0%";
  }

  function beginQuiz() {
    var quiz = ui.quiz;
    if (!quiz || quiz.started || quiz.busy) return;
    quiz.busy = true;
    E.beginQuizBtn.disabled = true;
    apiRequest("/api/quiz/" + quiz.quiz_id + "/begin", { method: "POST" })
      .then(function () {
        quiz.busy = false;
        quiz.started = true;
        E.reviewCard.hidden = true;
        E.quizCard.hidden = false;
        E.resultCard.hidden = true;
        E.quizOverlay.scrollTop = 0;
        renderQuestion();
      })
      .catch(function (error) {
        quiz.busy = false;
        E.beginQuizBtn.disabled = false;
        toast(error.message || "无法开始测验", "error");
      });
  }

  function renderQuestion() {
    var quiz = ui.quiz;
    if (!quiz) return;
    var question = quiz.questions[quiz.index];
    if (!question) {
      finishQuiz();
      return;
    }

    quiz.currentAnswered = false;
    var total = quiz.questions.length;
    E.quizCounter.textContent = quiz.index + 1 + " / " + total;
    E.quizBar.style.width = Math.round(((quiz.index + 1) / total) * 100) + "%";
    E.quizScore.textContent = quiz.correctCount + " 正确";

    var roundLabel = question.round === 1 ? "英译汉" : "汉译英";
    E.quizRound.textContent =
      (quiz.mode === "retry" ? "错词重练 · " : question.round === 1 ? "第一轮 · " : "第二轮 · ") +
      roundLabel;
    E.quizDirection.textContent = question.direction === "en-zh" ? "EN → 中文" : "中文 → EN";
    E.quizPrompt.textContent = question.prompt;
    E.quizPrompt.className = question.direction === "zh-en" ? "is-chinese" : "";
    E.quizPromptSub.textContent = question.sub || "";

    E.quizOptions.replaceChildren();
    question.options.forEach(function (optionText, index) {
      var button = make("button", "option");
      button.type = "button";
      button.dataset.index = String(index);
      button.appendChild(make("span", "option-key", String(index + 1)));
      button.appendChild(make("span", "option-text", optionText));
      button.addEventListener("click", function () {
        answerOption(index);
      });
      E.quizOptions.appendChild(button);
    });

    E.quizFeedback.hidden = true;
    E.quizFeedback.className = "quiz-feedback";
    E.nextBtn.hidden = true;
    E.quizHint.textContent = "点击选项，或按 1–4 作答";
  }

  function answerOption(index) {
    var quiz = ui.quiz;
    if (!quiz || quiz.busy || quiz.currentAnswered) return;
    var question = quiz.questions[quiz.index];
    if (!question) return;
    var selected = question.options[index];
    if (selected == null) return;

    quiz.busy = true;
    E.quizOptions.querySelectorAll(".option").forEach(function (button) {
      button.disabled = true;
    });

    apiRequest("/api/quiz/" + quiz.quiz_id + "/answer", {
      method: "POST",
      body: { index: quiz.index, option_index: index }
    })
      .then(function (response) {
        quiz.busy = false;
        quiz.currentAnswered = true;
        quiz.answeredCount = response.answered_count;
        quiz.correctCount = response.correct_count;

        E.quizOptions.querySelectorAll(".option").forEach(function (button, btnIndex) {
          button.classList.remove("is-correct", "is-wrong", "is-muted");
          if (btnIndex === response.correct_index) button.classList.add("is-correct");
          else if (btnIndex === index) button.classList.add("is-wrong");
          else button.classList.add("is-muted");
        });

        E.quizScore.textContent = quiz.correctCount + " 正确";
        E.quizFeedback.hidden = false;
        if (response.correct) {
          E.quizFeedback.className = "quiz-feedback is-correct";
          E.feedbackTitle.textContent = "答对了";
        } else {
          E.quizFeedback.className = "quiz-feedback is-wrong";
          E.feedbackTitle.textContent = "答错了，正确答案是「" + response.answer + "」";
        }
        E.feedbackText.textContent = response.explain || "";

        var isLast = quiz.index === quiz.questions.length - 1;
        E.nextBtn.hidden = false;
        E.nextBtn.disabled = false;
        E.nextBtn.textContent = isLast ? "查看结果" : "下一题";
        E.quizHint.textContent = "按 Enter 继续";
        E.nextBtn.focus();
      })
      .catch(function (error) {
        quiz.busy = false;
        E.quizOptions.querySelectorAll(".option").forEach(function (button) {
          button.disabled = false;
        });
        toast(error.message || "提交答案失败", "error");
      });
  }

  function nextQuestion() {
    var quiz = ui.quiz;
    if (!quiz || quiz.busy || !quiz.currentAnswered) return;
    if (quiz.index >= quiz.questions.length - 1) {
      finishQuiz();
      return;
    }
    quiz.index += 1;
    renderQuestion();
    E.quizOverlay.scrollTop = 0;
  }

  function finishQuiz() {
    var quiz = ui.quiz;
    if (!quiz || quiz.busy) return;
    quiz.busy = true;
    E.nextBtn.disabled = true;
    apiRequest("/api/quiz/" + quiz.quiz_id + "/finish", { method: "POST" })
      .then(function (result) {
        quiz.busy = false;
        ui.result = result;
        renderResult(result);
        return refreshAll();
      })
      .catch(function (error) {
        quiz.busy = false;
        E.nextBtn.disabled = false;
        toast(error.message || "交卷失败", "error");
      });
  }

  function renderResult(result) {
    E.quizCard.hidden = true;
    E.resultCard.hidden = false;
    E.reviewCard.hidden = true;
    E.quizBar.style.width = "100%";
    E.quizCounter.textContent = result.total + " / " + result.total;
    E.quizScore.textContent = result.correct + " 正确";

    E.resultPercent.textContent = String(result.percent);
    E.resultCorrect.textContent = String(result.correct);
    E.resultWrong.textContent = String(result.wrong_count);
    E.resultTotal.textContent = String(result.total);
    E.resultTime.textContent = formatClock(result.elapsed);

    if (result.mode === "retry") {
      E.resultKicker.textContent = "RETRY COMPLETE";
    } else {
      E.resultKicker.textContent = "DAY " + result.day_number + " COMPLETE";
    }

    if (result.percent >= 90) E.resultTitle.textContent = "这一轮很稳。";
    else if (result.percent >= 70) E.resultTitle.textContent = "不错，还差一点点。";
    else if (result.percent >= 50) E.resultTitle.textContent = "记住了一半，再巩固一下。";
    else E.resultTitle.textContent = "第一次见，慢一点也没关系。";

    E.resultSub.textContent =
      result.mode === "retry"
        ? "错词重练完成。答错的词会继续留在“复习中”，下次再遇到时可以再练一遍。"
        : "第 " + result.day_number + " 天的双向测验已经记录。答错的词已标记为“复习中”。";

    E.resultWrongChips.replaceChildren();
    if (result.wrong_words && result.wrong_words.length) {
      E.resultWrongBlock.hidden = false;
      result.wrong_words.forEach(function (word) {
        var chip = make("span", "wrong-chip", word.word);
        chip.appendChild(make("small", "", word.meaning || "缺释义"));
        E.resultWrongChips.appendChild(chip);
      });
    } else {
      E.resultWrongBlock.hidden = true;
    }

    E.retryWrongBtn.hidden = !(result.wrong_words && result.wrong_words.length);
    E.retryWrongBtn.disabled = false;
    E.retryWrongBtn.textContent = result.mode === "retry" ? "再练一次" : "重练错词";
    E.finishResultBtn.textContent = result.mode === "main" ? "继续下一天" : "返回今日任务";
    E.resultCard.scrollIntoView({ block: "start", behavior: "auto" });
  }

  function hideQuizOverlay() {
    E.quizOverlay.hidden = true;
    E.reviewCard.hidden = true;
    E.quizCard.hidden = true;
    E.resultCard.hidden = true;
    document.body.classList.remove("is-quizzing");
    ui.quiz = null;
    ui.result = null;
    refreshAll();
  }

  function closeQuiz(force) {
    if (!ui.quiz) {
      hideQuizOverlay();
      return;
    }
    if (!force && !ui.result && ui.quiz.answeredCount > 0) {
      askConfirm(
        "退出这次测验？",
        "当前已经作答的进度不会保留，也不会记录成绩。",
        "退出测验",
        function () {
          hideQuizOverlay();
        }
      );
      return;
    }
    hideQuizOverlay();
  }

  E.closeQuizBtn.addEventListener("click", function () {
    closeQuiz(false);
  });
  E.beginQuizBtn.addEventListener("click", beginQuiz);
  E.nextBtn.addEventListener("click", nextQuestion);
  E.finishResultBtn.addEventListener("click", function () {
    hideQuizOverlay();
    window.scrollTo({ top: 0, behavior: "auto" });
  });
  E.retryWrongBtn.addEventListener("click", function () {
    if (!ui.result || !ui.result.wrong_ids || !ui.result.wrong_ids.length) return;
    E.retryWrongBtn.disabled = true;
    startQuizMode("retry", ui.result.quiz_id).then(function () {
      E.retryWrongBtn.disabled = false;
    });
  });

  document.addEventListener("keydown", function (event) {
    if (document.querySelector("dialog[open]")) return;
    if (E.quizOverlay.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeQuiz(false);
      return;
    }
    if (!E.reviewCard.hidden) return;
    if (!E.resultCard.hidden) return;
    var quiz = ui.quiz;
    if (!quiz) return;
    var question = quiz.questions[quiz.index];
    if (!question) return;

    if (!quiz.currentAnswered && /^[1-4]$/.test(event.key)) {
      var optionIndex = Number(event.key) - 1;
      if (optionIndex < question.options.length) {
        event.preventDefault();
        answerOption(optionIndex);
      }
      return;
    }
    if (quiz.currentAnswered && (event.key === "Enter" || event.code === "Space")) {
      event.preventDefault();
      nextQuestion();
    }
  });

  /* ---------- 导入 ---------- */

  function resetImportDialog() {
    ui.previewEntries = null;
    ui.previewSource = "";
    ui.previewWarnings = [];
    E.importStepSource.hidden = false;
    E.importStepPreview.hidden = true;
    E.confirmImportBtn.hidden = true;
    E.importFootNote.textContent = "";
    E.previewBody.replaceChildren();
    E.previewWarnings.hidden = true;
    E.fileInput.value = "";
    E.pasteInput.value = "";
    E.replaceWarning.hidden = true;
    E.importModes.forEach(function (radio) {
      radio.checked = radio.value === "append";
    });
  }

  function openImportDialog() {
    resetImportDialog();
    if (!E.importDialog.open) E.importDialog.showModal();
  }

  function openFilePicker() {
    E.fileInput.click();
  }

  function showImportPreview(result) {
    ui.previewEntries = (result.entries || []).map(cloneEntry);
    ui.previewSource = result.source || "";
    ui.previewWarnings = (result.warnings || []).slice();
    E.importStepSource.hidden = true;
    E.importStepPreview.hidden = false;
    E.confirmImportBtn.hidden = false;
    E.previewSource.textContent = ui.previewSource ? "· " + ui.previewSource : "";
    E.previewWarnings.hidden = !ui.previewWarnings.length;
    E.previewWarnings.textContent = ui.previewWarnings.join("；");
    renderPreviewRows();
    var body = E.importDialog.querySelector(".dialog-body");
    if (body) body.scrollTop = 0;
  }

  function updatePreviewMeta() {
    var entries = ui.previewEntries || [];
    E.previewCount.textContent = String(entries.length);
    E.confirmImportBtn.textContent = "导入 " + entries.length + " 个单词";
    E.confirmImportBtn.disabled = entries.length === 0;
    E.importFootNote.textContent = entries.length
      ? "将导入 " + entries.length + " 个单词"
      : "没有可导入的词条";
  }

  function renderPreviewRows() {
    var entries = ui.previewEntries || [];
    var fragment = document.createDocumentFragment();

    entries.slice(0, PREVIEW_LIMIT).forEach(function (entry, index) {
      var tr = document.createElement("tr");
      tr.dataset.index = String(index);
      tr.appendChild(make("td", "", pad2(index + 1)));

      ["word", "phonetic", "pos", "meaning"].forEach(function (field) {
        var td = make("td", "col-" + field);
        var input = document.createElement("input");
        input.type = "text";
        input.value = entry[field] || "";
        input.maxLength = field === "word" ? 80 : field === "phonetic" ? 60 : field === "pos" ? 24 : 500;
        input.dataset.field = field;
        input.setAttribute("aria-label", field === "word" ? "第 " + (index + 1) + " 个单词" : field);
        input.addEventListener("input", function () {
          entry[field] = input.value;
        });
        td.appendChild(input);
        tr.appendChild(td);
      });

      var removeTd = document.createElement("td");
      var remove = make("button", "remove-row");
      remove.type = "button";
      remove.setAttribute("aria-label", "移除这一行");
      remove.innerHTML =
        '<svg viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3.5 3.5l9 9M12.5 3.5l-9 9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';
      remove.addEventListener("click", function () {
        ui.previewEntries.splice(index, 1);
        renderPreviewRows();
        updatePreviewMeta();
      });
      removeTd.appendChild(remove);
      tr.appendChild(removeTd);
      fragment.appendChild(tr);
    });

    E.previewBody.replaceChildren(fragment);
    updatePreviewMeta();
  }

  function handleFile(file) {
    if (!file) return;
    if (file.size > MAX_UPLOAD_BYTES) {
      toast("文件太大，请控制在 5 MB 以内", "error");
      return;
    }
    var formData = new FormData();
    formData.append("file", file);
    toast("正在解析文件…");
    apiRequest("/api/import/preview", { method: "POST", formData: formData })
      .then(function (result) {
        if (!result || !result.entries || !result.entries.length) {
          toast("没有识别出单词，请检查文件格式，或改用粘贴导入", "error");
          return;
        }
        showImportPreview(result);
      })
      .catch(function (error) {
        toast(error.message || "文件解析失败", "error");
      })
      .then(function () {
        E.fileInput.value = "";
      });
  }

  function parsePaste() {
    var text = E.pasteInput.value.trim();
    if (!text) {
      toast("先粘贴一些单词内容");
      E.pasteInput.focus();
      return;
    }
    apiRequest("/api/import/preview", { method: "POST", body: { text: text } })
      .then(function (result) {
        if (!result || !result.entries || !result.entries.length) {
          toast("没有识别出单词，请检查每行是否为“单词 + 释义”的格式", "error");
          return;
        }
        showImportPreview(result);
      })
      .catch(function (error) {
        toast(error.message || "解析失败", "error");
      });
  }

  function applyImport(mode) {
    var entries = (ui.previewEntries || []).map(cloneEntry);
    apiRequest("/api/import", { method: "POST", body: { entries: entries, mode: mode } })
      .then(function (result) {
        E.importDialog.close();
        ui.search = "";
        ui.filter = "all";
        ui.page = 1;
        switchView("today");
        var parts = ["已导入 " + result.added + " 个单词"];
        if (result.merged) parts.push("合并 " + result.merged + " 个重复词");
        if (result.invalid || result.skipped) parts.push("跳过 " + (result.invalid + result.skipped) + " 个词条");
        if (result.truncated) parts.push("已达词库上限");
        toast(parts.join("，"));
      })
      .catch(function (error) {
        toast(error.message || "导入失败", "error");
      });
  }

  function confirmImport() {
    var entries = ui.previewEntries || [];
    if (!entries.length) {
      toast("没有有效的单词可以导入", "error");
      return;
    }
    var replace = E.importModes.some(function (radio) {
      return radio.checked && radio.value === "replace";
    });
    if (replace) {
      askConfirm(
        "替换整个词库？",
        "现有的单词、学习计划和测验记录都会被清空，然后导入这 " + entries.length + " 个单词。",
        "替换并导入",
        function () {
          applyImport("replace");
        }
      );
    } else {
      applyImport("append");
    }
  }

  function importSample() {
    function run() {
      apiRequest("/api/import/sample", { method: "POST", body: { mode: "append" } })
        .then(function (result) {
          refreshAll();
          toast("已载入示例词表：新增 " + result.added + " 个单词" +
            (result.merged ? "，合并 " + result.merged + " 个" : ""));
        })
        .catch(function (error) {
          toast(error.message || "载入示例词表失败", "error");
        });
    }
    var hasWords = ui.today && ui.today.stats && ui.today.stats.total > 0;
    if (hasWords) {
      askConfirm(
        "载入示例词表？",
        "示例词表会追加到现有词库中，已经存在的单词会被跳过。",
        "载入示例",
        run
      );
    } else {
      run();
    }
  }

  E.importBtn.addEventListener("click", openImportDialog);
  E.emptyImportBtn.addEventListener("click", openImportDialog);
  E.libraryImportBtn.addEventListener("click", openImportDialog);
  E.sampleBtn.addEventListener("click", importSample);
  E.dropzone.addEventListener("click", openFilePicker);
  E.dropzone.addEventListener("keydown", function (event) {
    if (event.key === "Enter" || event.code === "Space") {
      event.preventDefault();
      openFilePicker();
    }
  });
  E.fileInput.addEventListener("change", function () {
    if (E.fileInput.files && E.fileInput.files[0]) handleFile(E.fileInput.files[0]);
  });
  E.parsePasteBtn.addEventListener("click", parsePaste);
  E.confirmImportBtn.addEventListener("click", confirmImport);
  E.pasteInput.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
      event.preventDefault();
      parsePaste();
    }
  });
  E.reparseBtn.addEventListener("click", function () {
    E.importStepSource.hidden = false;
    E.importStepPreview.hidden = true;
    E.confirmImportBtn.hidden = true;
    E.importFootNote.textContent = "";
    ui.previewEntries = null;
  });
  E.importModes.forEach(function (radio) {
    radio.addEventListener("change", function () {
      var selected = E.importModes.filter(function (item) {
        return item.checked;
      })[0];
      E.replaceWarning.hidden = !selected || selected.value !== "replace";
    });
  });
  ["dragenter", "dragover"].forEach(function (name) {
    E.dropzone.addEventListener(name, function (event) {
      event.preventDefault();
      E.dropzone.classList.add("is-drag");
    });
  });
  ["dragleave", "drop"].forEach(function (name) {
    E.dropzone.addEventListener(name, function (event) {
      event.preventDefault();
      E.dropzone.classList.remove("is-drag");
    });
  });
  E.dropzone.addEventListener("drop", function (event) {
    event.preventDefault();
    var file = event.dataTransfer && event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  /* ---------- 单词编辑 ---------- */

  function findCachedWord(wordId) {
    var id = String(wordId);
    var collections = [];
    if (ui.today && ui.today.words) collections.push(ui.today.words);
    if (ui.library && ui.library.items) collections.push(ui.library.items);
    for (var i = 0; i < collections.length; i++) {
      for (var j = 0; j < collections[i].length; j++) {
        if (String(collections[i][j].id) === id) return collections[i][j];
      }
    }
    return null;
  }

  function openWordDialog(word) {
    E.wordFormError.hidden = true;
    if (word) {
      E.wordDialogTitle.textContent = "编辑单词";
      E.editWordId.value = String(word.id);
      E.wordInput.value = word.word;
      E.phoneticInput.value = word.phonetic || "";
      E.posInput.value = word.pos || "";
      E.meaningInput.value = word.meaning || "";
      E.deleteWordBtn.hidden = false;
    } else {
      E.wordDialogTitle.textContent = "添加单词";
      E.editWordId.value = "";
      E.wordInput.value = "";
      E.phoneticInput.value = "";
      E.posInput.value = "";
      E.meaningInput.value = "";
      E.deleteWordBtn.hidden = true;
    }
    if (!E.wordDialog.open) E.wordDialog.showModal();
    setTimeout(function () {
      E.wordInput.focus();
      E.wordInput.select();
    }, 30);
  }

  function showWordFormError(message) {
    E.wordFormError.textContent = message;
    E.wordFormError.hidden = false;
  }

  E.wordForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var wordText = E.wordInput.value.trim();
    if (!validWordInput(wordText)) {
      showWordFormError("请输入有效的英文单词或短语（最多 80 个字符）");
      E.wordInput.focus();
      return;
    }
    var payload = {
      word: wordText,
      phonetic: E.phoneticInput.value.trim(),
      pos: E.posInput.value.trim(),
      meaning: E.meaningInput.value.trim()
    };
    var editingId = E.editWordId.value;
    var request = editingId
      ? apiRequest("/api/words/" + editingId, { method: "PUT", body: payload })
      : apiRequest("/api/words", { method: "POST", body: payload });
    request
      .then(function () {
        E.wordDialog.close();
        return refreshAll().then(function () {
          toast(editingId ? "单词已更新" : "单词已添加");
        });
      })
      .catch(function (error) {
        showWordFormError(error.message || "保存失败");
      });
  });

  function confirmDeleteWord(word) {
    if (!word) return;
    askConfirm(
      "删除这个单词？",
      "“" + word.word + "”会从词库和所有学习计划中移除，这个操作无法撤销。",
      "删除",
      function () {
        apiRequest("/api/words/" + word.id, { method: "DELETE" })
          .then(function () {
            if (E.wordDialog.open) E.wordDialog.close();
            return refreshAll().then(function () {
              toast("单词已删除");
            });
          })
          .catch(function (error) {
            toast(error.message || "删除失败", "error");
          });
      }
    );
  }

  E.deleteWordBtn.addEventListener("click", function () {
    var id = E.editWordId.value;
    if (!id) return;
    var word = findCachedWord(id);
    if (word) {
      confirmDeleteWord(word);
    } else {
      askConfirm("删除这个单词？", "这个操作无法撤销。", "删除", function () {
        apiRequest("/api/words/" + id, { method: "DELETE" })
          .then(function () {
            E.wordDialog.close();
            return refreshAll();
          })
          .catch(function (error) {
            toast(error.message || "删除失败", "error");
          });
      });
    }
  });

  /* ---------- 备份与恢复 ---------- */

  function downloadBackup() {
    apiRequest("/api/backup")
      .then(function (payload) {
        var blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
        var url = URL.createObjectURL(blob);
        var anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "wordstep-backup-" + formatDate(Date.now()).replace(/\//g, "") + ".json";
        document.body.appendChild(anchor);
        anchor.click();
        document.body.removeChild(anchor);
        setTimeout(function () {
          URL.revokeObjectURL(url);
        }, 1000);
        toast("备份已导出（不包含 API Key）");
      })
      .catch(function (error) {
        toast(error.message || "导出失败", "error");
      });
  }

  function handleBackupFile(file) {
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) {
      toast("备份文件太大", "error");
      cleanupBackupInputs();
      return;
    }
    file.text()
      .then(function (text) {
        var raw;
        try {
          raw = JSON.parse(text);
        } catch (error) {
          throw new Error("这不是有效的 JSON 备份文件");
        }
        if (!raw || typeof raw !== "object" || !Array.isArray(raw.words)) {
          throw new Error("这不是词阶的备份文件");
        }
        askConfirm(
          "导入这个备份？",
          "当前词库和学习记录会被覆盖，备份中有 " + raw.words.length + " 个单词。",
          "导入备份",
          function () {
            apiRequest("/api/backup/import", { method: "POST", body: { backup: raw } })
              .then(function () {
                if (E.settingsDialog.open) E.settingsDialog.close();
                ui.search = "";
                ui.filter = "all";
                ui.page = 1;
                switchView("today");
                toast("备份已导入");
              })
              .catch(function (error) {
                toast(error.message || "备份导入失败", "error");
              });
          }
        );
      })
      .catch(function (error) {
        toast(error.message || "备份文件无法读取", "error");
      })
      .then(cleanupBackupInputs);
  }

  function cleanupBackupInputs() {
    E.backupFileInput.value = "";
    E.settingsBackupInput.value = "";
  }

  E.exportBtn.addEventListener("click", downloadBackup);
  E.footerExportBtn.addEventListener("click", downloadBackup);
  E.importBackupBtn.addEventListener("click", function () {
    E.settingsBackupInput.value = "";
    E.settingsBackupInput.click();
  });
  E.footerImportBtn.addEventListener("click", function () {
    E.backupFileInput.value = "";
    E.backupFileInput.click();
  });
  E.backupFileInput.addEventListener("change", function () {
    if (E.backupFileInput.files && E.backupFileInput.files[0]) {
      handleBackupFile(E.backupFileInput.files[0]);
    }
  });
  E.settingsBackupInput.addEventListener("change", function () {
    if (E.settingsBackupInput.files && E.settingsBackupInput.files[0]) {
      handleBackupFile(E.settingsBackupInput.files[0]);
    }
  });

  function resetAllData() {
    askConfirm(
      "清空全部数据？",
      "词库、学习计划和测验记录都会被删除，且无法恢复。建议先导出备份。AI 密钥保存在服务端环境变量中，不受影响。",
      "全部清空",
      function () {
        apiRequest("/api/reset", { method: "POST" })
          .then(function () {
            if (E.settingsDialog.open) E.settingsDialog.close();
            ui.today = null;
            ui.library = null;
            ui.records = null;
            ui.settings = null;
            switchView("today");
            toast("所有学习数据已清空");
          })
          .catch(function (error) {
            toast(error.message || "清空失败", "error");
          });
      }
    );
  }

  E.resetAllBtn.addEventListener("click", resetAllData);
  E.footerResetBtn.addEventListener("click", resetAllData);

  /* ---------- 其他事件 ---------- */

  E.tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      switchView(tab.dataset.view);
    });
  });

  E.toggleMeaningBtn.addEventListener("click", function () {
    ui.meaningsHidden = !ui.meaningsHidden;
    renderToday();
  });

  E.editTodayBtn.addEventListener("click", function () {
    ui.search = "";
    ui.filter = "all";
    ui.page = 1;
    switchView("library");
  });

  E.startQuizBtn.addEventListener("click", startTodayQuiz);
  if (E.planStartBtn) E.planStartBtn.addEventListener("click", startTodayQuiz);
  E.recordsReviewBtn.addEventListener("click", function () {
    switchView("today");
  });
  E.emptyRecordsBtn.addEventListener("click", function () {
    switchView("records");
  });

  E.addWordBtn.addEventListener("click", function () {
    openWordDialog(null);
  });
  E.searchInput.addEventListener("input", function () {
    ui.search = E.searchInput.value;
    ui.page = 1;
    clearTimeout(ui.searchTimer);
    ui.searchTimer = setTimeout(refreshLibrary, 180);
  });
  E.filterButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      ui.filter = button.dataset.filter;
      ui.page = 1;
      E.filterButtons.forEach(function (item) {
        var active = item.dataset.filter === ui.filter;
        item.classList.toggle("is-active", active);
        item.setAttribute("aria-pressed", active ? "true" : "false");
      });
      refreshLibrary();
    });
  });
  E.prevPageBtn.addEventListener("click", function () {
    ui.page = Math.max(1, ui.page - 1);
    refreshLibrary();
  });
  E.nextPageBtn.addEventListener("click", function () {
    ui.page += 1;
    refreshLibrary();
  });

  document.querySelectorAll("[data-close]").forEach(function (button) {
    button.addEventListener("click", function () {
      var dialog = button.closest("dialog");
      if (dialog) dialog.close();
    });
  });
  document.querySelectorAll("dialog").forEach(function (dialog) {
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });
  });

  /* ---------- 启动 ---------- */

  function init() {
    applyTheme(document.documentElement.getAttribute("data-theme") || "light");
    updateScrolled();
    switchView("today");
  }

  init();
})();
