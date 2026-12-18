// OpenNodeShift — web chat UI (AGPL-3.0-or-later)
// Minimal English chat screen. Talks to the OpenAI-compatible gateway.
// Knowledge base picker, citation chips and a simple approvals panel.
(function () {
  "use strict";

  function readArray(key) {
    try {
      var value = JSON.parse(localStorage.getItem(key) || "[]");
      return Array.isArray(value) ? value.filter(function (v) { return typeof v === "string"; }) : [];
    } catch (err) {
      return [];
    }
  }

  var state = {
    apiKey: localStorage.getItem("onds_api_key") || "",
    model: localStorage.getItem("onds_model") || "auto",
    conversationId: "web-" + Math.random().toString(36).slice(2, 12),
    messages: [],
    busy: false,
    knowledgeBases: [],
    selectedKbIds: readArray("onds_kb_ids"),
    kbLoading: false,
    kbError: "",
    approvals: [],
    approvalsLoaded: false,
    approvalsError: "",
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
    knowledgeBtn: document.getElementById("knowledge-btn"),
    kbCount: document.getElementById("kb-count"),
    kbPanel: document.getElementById("knowledge-panel"),
    kbClose: document.getElementById("kb-close"),
    kbList: document.getElementById("kb-list"),
    selectedKbs: document.getElementById("selected-kbs"),
    approvalsBtn: document.getElementById("approvals-btn"),
    approvalsCount: document.getElementById("approvals-count"),
    approvalsPanel: document.getElementById("approvals-panel"),
    approvalsClose: document.getElementById("approvals-close"),
    approvalsList: document.getElementById("approvals-list"),
    approvalsNeedKey: document.getElementById("approvals-need-key"),
    approvalsStatus: document.getElementById("approvals-status"),
  };

  function scrollChat() {
    els.chat.scrollTop = els.chat.scrollHeight;
  }

  function addMessage(role, text) {
    var div = document.createElement("div");
    div.className = "msg " + role;
    var body = document.createElement("div");
    body.className = "msg-text";
    body.textContent = text;
    div.appendChild(body);
    els.chat.appendChild(div);
    scrollChat();
    return div;
  }

  function setBadge(el, count) {
    el.textContent = String(count);
    el.classList.toggle("is-zero", count === 0);
  }

  // ------------------------------------------------------------ settings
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

  // ---------------------------------------------------------- knowledge
  function kbName(id) {
    for (var i = 0; i < state.knowledgeBases.length; i++) {
      if (state.knowledgeBases[i].id === id) return state.knowledgeBases[i].name;
    }
    return id;
  }

  function persistKbs() {
    localStorage.setItem("onds_kb_ids", JSON.stringify(state.selectedKbIds));
  }

  function renderSelectedKbs() {
    setBadge(els.kbCount, state.selectedKbIds.length);
    els.selectedKbs.innerHTML = "";
    if (state.selectedKbIds.length === 0) {
      els.selectedKbs.classList.add("hidden");
      return;
    }
    els.selectedKbs.classList.remove("hidden");
    var label = document.createElement("span");
    label.className = "kb-bar-label";
    label.textContent = "Sources";
    els.selectedKbs.appendChild(label);
    state.selectedKbIds.forEach(function (id) {
      var chip = document.createElement("span");
      chip.className = "kb-chip";
      var text = document.createElement("span");
      text.className = "kb-chip-text";
      text.textContent = kbName(id);
      text.title = kbName(id);
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "kb-chip-remove";
      remove.setAttribute("aria-label", "Remove " + kbName(id));
      remove.textContent = "×";
      remove.addEventListener("click", function () { toggleKb(id, false); });
      chip.appendChild(text);
      chip.appendChild(remove);
      els.selectedKbs.appendChild(chip);
    });
  }

  function renderKbList() {
    els.kbList.innerHTML = "";
    if (!state.apiKey) {
      var need = document.createElement("p");
      need.className = "empty-note";
      need.textContent = "Add your API key in Settings to choose knowledge bases.";
      els.kbList.appendChild(need);
      return;
    }
    if (state.kbLoading) {
      var loading = document.createElement("p");
      loading.className = "empty-note";
      loading.textContent = "Loading knowledge bases...";
      els.kbList.appendChild(loading);
      return;
    }
    if (state.kbError) {
      var errNote = document.createElement("p");
      errNote.className = "empty-note";
      errNote.textContent = state.kbError;
      els.kbList.appendChild(errNote);
      return;
    }
    if (state.knowledgeBases.length === 0) {
      var empty = document.createElement("p");
      empty.className = "empty-note";
      empty.textContent = "No knowledge bases available yet. Ask an admin to create one.";
      els.kbList.appendChild(empty);
      return;
    }
    state.knowledgeBases.forEach(function (kb) {
      var row = document.createElement("label");
      row.className = "kb-item";
      var box = document.createElement("input");
      box.type = "checkbox";
      box.checked = state.selectedKbIds.indexOf(kb.id) !== -1;
      box.addEventListener("change", function () { toggleKb(kb.id, box.checked); });
      var name = document.createElement("span");
      name.className = "kb-item-name";
      name.textContent = kb.name;
      var idTag = document.createElement("span");
      idTag.className = "kb-item-id";
      idTag.textContent = kb.id;
      row.appendChild(box);
      row.appendChild(name);
      row.appendChild(idTag);
      els.kbList.appendChild(row);
    });
  }

  function loadKnowledgeBases() {
    if (!state.apiKey) {
      state.knowledgeBases = [];
      state.selectedKbIds = [];
      state.kbError = "";
      persistKbs();
      renderSelectedKbs();
      renderKbList();
      return;
    }
    state.kbLoading = true;
    state.kbError = "";
    renderKbList();
    fetch("/api/v1/knowledge-bases/available", {
      headers: { Authorization: "Bearer " + state.apiKey },
    })
      .then(function (res) {
        if (!res.ok) throw new Error("kb");
        return res.json();
      })
      .then(function (data) {
        state.knowledgeBases = data.data || [];
        var ids = state.knowledgeBases.map(function (kb) { return kb.id; });
        state.selectedKbIds = state.selectedKbIds.filter(function (id) { return ids.indexOf(id) !== -1; });
        state.kbLoading = false;
        persistKbs();
        renderSelectedKbs();
        renderKbList();
      })
      .catch(function () {
        state.kbLoading = false;
        state.kbError = "Could not load knowledge bases. Check your API key.";
        renderKbList();
      });
  }

  function toggleKb(id, checked) {
    var pos = state.selectedKbIds.indexOf(id);
    if (checked && pos === -1) state.selectedKbIds.push(id);
    if (!checked && pos !== -1) state.selectedKbIds.splice(pos, 1);
    persistKbs();
    renderSelectedKbs();
    renderKbList();
  }

  function setKbPanel(open) {
    els.kbPanel.classList.toggle("hidden", !open);
    els.knowledgeBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open && state.apiKey) loadKnowledgeBases();
    else renderKbList();
  }

  // ----------------------------------------------------------- citations
  function citationLocation(c) {
    if (c.page != null) return ", p." + c.page;
    if (c.slide != null) return ", slide " + c.slide;
    if (c.sheet != null) return ", sheet " + c.sheet;
    return "";
  }

  function attachCitations(msgEl, citations) {
    if (!citations || citations.length === 0) return;
    var box = document.createElement("div");
    box.className = "citations";
    var label = document.createElement("span");
    label.className = "citations-label";
    label.textContent = "Sources";
    box.appendChild(label);
    citations.forEach(function (c) {
      var chip = document.createElement("span");
      chip.className = "cite-chip";
      var num = document.createElement("span");
      num.className = "cite-n";
      num.textContent = "[" + c.n + "]";
      chip.appendChild(num);
      chip.appendChild(document.createTextNode(" " + c.filename + citationLocation(c)));
      chip.title = "Document " + c.document_id + " · chunk " + c.chunk_id;
      box.appendChild(chip);
    });
    msgEl.appendChild(box);
  }

  // ----------------------------------------------------------- approvals
  function setApprovalsStatus(text, isError) {
    if (!text) {
      els.approvalsStatus.classList.add("hidden");
      return;
    }
    els.approvalsStatus.textContent = text;
    els.approvalsStatus.classList.toggle("is-error", !!isError);
    els.approvalsStatus.classList.remove("hidden");
  }

  function shortTime(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return iso || "";
    var hh = String(d.getHours()).padStart(2, "0");
    var mm = String(d.getMinutes()).padStart(2, "0");
    return hh + ":" + mm;
  }

  function updateApprovalsBadge() {
    setBadge(els.approvalsCount, state.approvals.length);
  }

  function decideApproval(id, decision, card) {
    var buttons = card.querySelectorAll("button");
    buttons.forEach(function (b) { b.disabled = true; });
    setApprovalsStatus("", false);
    fetch("/api/v1/approvals/" + encodeURIComponent(id) + "/decide", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + state.apiKey,
      },
      body: JSON.stringify({ decision: decision }),
    })
      .then(function (res) {
        return res.json().then(function (body) { return { ok: res.ok, status: res.status, body: body }; });
      })
      .then(function (result) {
        if (!result.ok) {
          buttons.forEach(function (b) { b.disabled = false; });
          var msg = (result.body && result.body.error && result.body.error.message) || ("Error " + result.status);
          setApprovalsStatus(msg, true);
          loadApprovals(false);
          return;
        }
        if (decision === "approve" && result.body && result.body.status === "executed") {
          setApprovalsStatus("Approved and run.", false);
        } else if (decision === "approve") {
          setApprovalsStatus("Approved. " + ((result.body && result.body.message) || ""), false);
        } else {
          setApprovalsStatus("Denied. Nothing was sent.", false);
        }
        loadApprovals(false);
      })
      .catch(function () {
        buttons.forEach(function (b) { b.disabled = false; });
        setApprovalsStatus("Could not reach the gateway.", true);
      });
  }

  function approvalCard(ap) {
    var card = document.createElement("div");
    card.className = "approval-card";

    var top = document.createElement("div");
    top.className = "approval-top";
    var tool = document.createElement("span");
    tool.className = "approval-tool";
    tool.textContent = ap.tool_name || ap.action_key || "action";
    var status = document.createElement("span");
    status.className = "approval-status";
    status.textContent = ap.status || "pending";
    top.appendChild(tool);
    top.appendChild(status);
    card.appendChild(top);

    var meta = document.createElement("div");
    meta.className = "approval-meta";
    meta.textContent = "asked " + shortTime(ap.created_at) + " · expires " + shortTime(ap.expires_at);
    card.appendChild(meta);

    var argsBox = document.createElement("div");
    argsBox.className = "approval-args";
    var preview = ap.args_preview || {};
    var keys = Object.keys(preview);
    if (keys.length === 0) {
      var none = document.createElement("div");
      none.className = "approval-arg";
      var noneVal = document.createElement("span");
      noneVal.className = "approval-arg-value";
      noneVal.textContent = "No arguments";
      none.appendChild(noneVal);
      argsBox.appendChild(none);
    } else {
      keys.forEach(function (key) {
        var row = document.createElement("div");
        row.className = "approval-arg";
        var k = document.createElement("span");
        k.className = "approval-arg-key";
        k.textContent = key;
        var v = document.createElement("span");
        v.className = "approval-arg-value";
        var value = preview[key];
        v.textContent = typeof value === "string" ? value : JSON.stringify(value);
        row.appendChild(k);
        row.appendChild(v);
        argsBox.appendChild(row);
      });
    }
    card.appendChild(argsBox);

    var actions = document.createElement("div");
    actions.className = "approval-actions";
    var approve = document.createElement("button");
    approve.type = "button";
    approve.className = "small";
    approve.textContent = "Approve";
    approve.addEventListener("click", function () { decideApproval(ap.id, "approve", card); });
    var deny = document.createElement("button");
    deny.type = "button";
    deny.className = "small ghost danger";
    deny.textContent = "Deny";
    deny.addEventListener("click", function () { decideApproval(ap.id, "deny", card); });
    actions.appendChild(approve);
    actions.appendChild(deny);
    card.appendChild(actions);
    return card;
  }

  function renderApprovals() {
    els.approvalsList.innerHTML = "";
    els.approvalsNeedKey.classList.toggle("hidden", !!state.apiKey);
    if (!state.apiKey) return;
    if (state.approvalsError) {
      var errNote = document.createElement("p");
      errNote.className = "empty-note";
      errNote.textContent = state.approvalsError;
      els.approvalsList.appendChild(errNote);
      return;
    }
    if (!state.approvalsLoaded) {
      var loading = document.createElement("p");
      loading.className = "empty-note";
      loading.textContent = "Loading approvals...";
      els.approvalsList.appendChild(loading);
      return;
    }
    if (state.approvals.length === 0) {
      var empty = document.createElement("p");
      empty.className = "empty-note";
      empty.textContent = "No pending approvals.";
      els.approvalsList.appendChild(empty);
      return;
    }
    state.approvals.forEach(function (ap) {
      els.approvalsList.appendChild(approvalCard(ap));
    });
  }

  function loadApprovals(showErrors) {
    if (!state.apiKey) {
      state.approvals = [];
      state.approvalsLoaded = true;
      state.approvalsError = "";
      updateApprovalsBadge();
      renderApprovals();
      return;
    }
    fetch("/api/v1/approvals?status=pending", {
      headers: { Authorization: "Bearer " + state.apiKey },
    })
      .then(function (res) {
        if (!res.ok) throw new Error("approvals");
        return res.json();
      })
      .then(function (data) {
        state.approvals = data.data || [];
        state.approvalsLoaded = true;
        state.approvalsError = "";
        updateApprovalsBadge();
        renderApprovals();
      })
      .catch(function () {
        state.approvalsError = "Could not load approvals. Check your API key.";
        state.approvalsLoaded = true;
        renderApprovals();
        if (showErrors) setApprovalsStatus("Could not load approvals. Check your API key.", true);
      });
  }

  function setApprovalsPanel(open) {
    els.approvalsPanel.classList.toggle("hidden", !open);
    els.approvalsBtn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      renderApprovals();
      loadApprovals(true);
    } else {
      setApprovalsStatus("", false);
    }
  }

  // --------------------------------------------------------------- chat
  function sendMessage(text) {
    if (state.busy) return;
    if (!state.apiKey) {
      addMessage("error", "Add your API key in Settings first.");
      els.settings.classList.remove("hidden");
      els.settingsBtn.setAttribute("aria-expanded", "true");
      return;
    }
    state.busy = true;
    els.send.disabled = true;
    addMessage("user", text);
    state.messages.push({ role: "user", content: text });
    var pending = addMessage("assistant", "Thinking...");

    var body = {
      model: state.model,
      messages: state.messages,
    };
    if (state.selectedKbIds.length > 0) {
      body.knowledge_base_ids = state.selectedKbIds.slice();
    }

    fetch("/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + state.apiKey,
        "X-ONDS-Conversation-Id": state.conversationId,
      },
      body: JSON.stringify(body),
    })
      .then(function (res) {
        return res.json().then(function (data) {
          return { ok: res.ok, status: res.status, body: data };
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
        var content = (result.body.choices && result.body.choices[0].message.content) || "";
        pending.querySelector(".msg-text").textContent = content;
        attachCitations(pending, result.body.citations || []);
        state.messages.push({ role: "assistant", content: content });
        var toolResults = result.body.tool_results || [];
        var waiting = toolResults.filter(function (item) { return item.status === "pending_approval"; });
        if (waiting.length > 0) {
          var note = document.createElement("div");
          note.className = "msg-note";
          note.textContent = waiting.length === 1
            ? "1 action needs approval. Open Approvals to review it."
            : waiting.length + " actions need approval. Open Approvals to review them.";
          pending.appendChild(note);
          setApprovalsPanel(true);
        }
        scrollChat();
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
    var open = els.settings.classList.toggle("hidden") === false;
    els.settingsBtn.setAttribute("aria-expanded", open ? "true" : "false");
  });

  els.saveBtn.addEventListener("click", function () {
    state.apiKey = els.apiKey.value.trim();
    state.model = els.model.value || "auto";
    localStorage.setItem("onds_api_key", state.apiKey);
    localStorage.setItem("onds_model", state.model);
    showSettingsError("");
    loadModels();
    loadKnowledgeBases();
    loadApprovals(false);
    els.settings.classList.add("hidden");
    els.settingsBtn.setAttribute("aria-expanded", "false");
  });

  els.knowledgeBtn.addEventListener("click", function () {
    setKbPanel(els.kbPanel.classList.contains("hidden"));
  });
  els.kbClose.addEventListener("click", function () { setKbPanel(false); });

  els.approvalsBtn.addEventListener("click", function () {
    setApprovalsPanel(els.approvalsPanel.classList.contains("hidden"));
  });
  els.approvalsClose.addEventListener("click", function () { setApprovalsPanel(false); });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      setKbPanel(false);
      setApprovalsStatus("", false);
      if (!els.approvalsPanel.classList.contains("hidden")) setApprovalsPanel(false);
    }
  });

  els.apiKey.value = state.apiKey;
  loadModels();
  loadKnowledgeBases();
  loadApprovals(false);
  setInterval(function () {
    if (state.apiKey && els.approvalsPanel.classList.contains("hidden")) loadApprovals(false);
  }, 10000);
})();
