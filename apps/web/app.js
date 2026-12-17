// OpenNodeShift — web chat UI (AGPL-3.0-or-later)
// Minimal EN/AR chat screen. Talks to the OpenAI-compatible gateway.
(function () {
  "use strict";

  var STRINGS = {
    en: {
      settings: "Settings",
      apiKey: "API key",
      model: "Model",
      save: "Save",
      send: "Send",
      placeholder: "Write a message...",
      hint: "Personal data is masked before any model sees it. The real values are restored in the reply.",
      langButton: "العربية",
      needKey: "Add your API key in Settings first.",
      loading: "Thinking...",
      networkError: "Could not reach the gateway.",
    },
    ar: {
      settings: "الإعدادات",
      apiKey: "مفتاح API",
      model: "النموذج",
      save: "حفظ",
      send: "إرسال",
      placeholder: "اكتب رسالة...",
      hint: "تُخفى البيانات الشخصية قبل أن يراها أي نموذج. وتُستعاد القيم الحقيقية في الرد.",
      langButton: "English",
      needKey: "أضف مفتاح API في الإعدادات أولاً.",
      loading: "جارٍ التفكير...",
      networkError: "تعذّر الوصول إلى البوابة.",
    },
  };

  var state = {
    lang: localStorage.getItem("onds_lang") || "en",
    apiKey: localStorage.getItem("onds_api_key") || "",
    model: localStorage.getItem("onds_model") || "auto",
    conversationId: "web-" + Math.random().toString(36).slice(2, 12),
    messages: [],
    busy: false,
  };

  var els = {
    chat: document.getElementById("chat"),
    form: document.getElementById("form"),
    input: document.getElementById("input"),
    send: document.getElementById("send"),
    settings: document.getElementById("settings"),
    settingsBtn: document.getElementById("settings-btn"),
    langBtn: document.getElementById("lang-btn"),
    apiKey: document.getElementById("api-key"),
    model: document.getElementById("model"),
    saveBtn: document.getElementById("save-btn"),
    settingsError: document.getElementById("settings-error"),
  };

  function t(key) {
    return STRINGS[state.lang][key] || key;
  }

  function applyLanguage() {
    document.documentElement.lang = state.lang;
    document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
    els.langBtn.textContent = t("langButton");
    els.settingsBtn.textContent = t("settings");
    els.input.placeholder = t("placeholder");
    els.saveBtn.textContent = t("save");
    els.send.textContent = t("send");
    document.querySelectorAll("[data-i18n]").forEach(function (node) {
      node.textContent = t(node.getAttribute("data-i18n"));
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (node) {
      node.placeholder = t(node.getAttribute("data-i18n-placeholder"));
    });
  }

  function addMessage(role, text) {
    var div = document.createElement("div");
    div.className = "msg " + role;
    div.textContent = text;
    els.chat.appendChild(div);
    els.chat.scrollTop = els.chat.scrollHeight;
    return div;
  }

  function showSettingsError(text) {
    if (!text) {
      els.settingsError.classList.add("hidden");
      return;
    }
    els.settingsError.textContent = text;
    els.settingsError.classList.remove("hidden");
  }

  function loadModels() {
    if (!state.apiKey) {
      els.model.innerHTML = '<option value="auto">auto</option>';
      return;
    }
    fetch("/v1/models", {
      headers: { Authorization: "Bearer " + state.apiKey },
    })
      .then(function (res) {
        if (!res.ok) throw new Error("models");
        return res.json();
      })
      .then(function (data) {
        var ids = (data.data || []).map(function (m) { return m.id; });
        if (ids.length === 0) ids = ["auto"];
        els.model.innerHTML = "";
        ids.forEach(function (id) {
          var opt = document.createElement("option");
          opt.value = id;
          opt.textContent = id;
          els.model.appendChild(opt);
        });
        if (ids.indexOf(state.model) === -1) state.model = ids[0];
        els.model.value = state.model;
        showSettingsError("");
      })
      .catch(function () {
        els.model.innerHTML = '<option value="auto">auto</option>';
        els.model.value = "auto";
        showSettingsError(t("networkError"));
      });
  }

  function sendMessage(text) {
    if (state.busy) return;
    if (!state.apiKey) {
      addMessage("error", t("needKey"));
      els.settings.classList.remove("hidden");
      return;
    }
    state.busy = true;
    els.send.disabled = true;
    addMessage("user", text);
    state.messages.push({ role: "user", content: text });
    var pending = addMessage("assistant", t("loading"));

    fetch("/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + state.apiKey,
        "X-ONDS-Conversation-Id": state.conversationId,
      },
      body: JSON.stringify({
        model: state.model,
        messages: state.messages,
      }),
    })
      .then(function (res) {
        return res.json().then(function (body) {
          return { ok: res.ok, status: res.status, body: body };
        });
      })
      .then(function (result) {
        if (!result.ok) {
          pending.remove();
          state.messages.pop();
          var msg = (result.body && result.body.error && result.body.error.message) || ("Error " + result.status);
          addMessage("error", msg);
          return;
        }
        var content = result.body.choices[0].message.content || "";
        pending.textContent = content;
        state.messages.push({ role: "assistant", content: content });
        els.chat.scrollTop = els.chat.scrollHeight;
      })
      .catch(function () {
        pending.remove();
        state.messages.pop();
        addMessage("error", t("networkError"));
      })
      .finally(function () {
        state.busy = false;
        els.send.disabled = false;
        els.input.focus();
      });
  }

  els.form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var text = els.input.value.trim();
    if (!text) return;
    els.input.value = "";
    sendMessage(text);
  });

  els.input.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && !ev.shiftKey) {
      ev.preventDefault();
      els.form.requestSubmit();
    }
  });

  els.settingsBtn.addEventListener("click", function () {
    els.settings.classList.toggle("hidden");
  });

  els.langBtn.addEventListener("click", function () {
    state.lang = state.lang === "en" ? "ar" : "en";
    localStorage.setItem("onds_lang", state.lang);
    applyLanguage();
  });

  els.saveBtn.addEventListener("click", function () {
    state.apiKey = els.apiKey.value.trim();
    state.model = els.model.value || "auto";
    localStorage.setItem("onds_api_key", state.apiKey);
    localStorage.setItem("onds_model", state.model);
    showSettingsError("");
    loadModels();
    els.settings.classList.add("hidden");
  });

  applyLanguage();
  els.apiKey.value = state.apiKey;
  loadModels();
})();
