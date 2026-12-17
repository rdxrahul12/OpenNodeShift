// OpenNodeShift — web chat UI (AGPL-3.0-or-later)
// Minimal English chat screen. Talks to the OpenAI-compatible gateway.
(function () {
  "use strict";

  var state = {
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
    apiKey: document.getElementById("api-key"),
    model: document.getElementById("model"),
    saveBtn: document.getElementById("save-btn"),
    settingsError: document.getElementById("settings-error"),
  };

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
        showSettingsError("Could not reach the gateway.");
      });
  }

  function sendMessage(text) {
    if (state.busy) return;
    if (!state.apiKey) {
      addMessage("error", "Add your API key in Settings first.");
      els.settings.classList.remove("hidden");
      return;
    }
    state.busy = true;
    els.send.disabled = true;
    addMessage("user", text);
    state.messages.push({ role: "user", content: text });
    var pending = addMessage("assistant", "Thinking...");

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
        addMessage("error", "Could not reach the gateway.");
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

  els.saveBtn.addEventListener("click", function () {
    state.apiKey = els.apiKey.value.trim();
    state.model = els.model.value || "auto";
    localStorage.setItem("onds_api_key", state.apiKey);
    localStorage.setItem("onds_model", state.model);
    showSettingsError("");
    loadModels();
    els.settings.classList.add("hidden");
  });

  els.apiKey.value = state.apiKey;
  loadModels();
})();
