// OpenNodeShift — web meetings UI (AGPL-3.0-or-later)
// Simple English meetings screen: upload, list, transcript, summary,
// action items and masked search. Talks to /api/v1/meetings.
(function () {
  "use strict";

  var state = {
    apiKey: localStorage.getItem("onds_api_key") || "",
    meetings: [],
    listed: false,
    listError: "",
    selectedId: null,
    selected: null,
    segments: [],
    detailError: "",
    uploadBusy: false,
    projects: [],
    projectsLoaded: false,
    droppedFile: null,
    ingestToken: "",
  };

  var els = {
    settings: document.getElementById("settings"),
    settingsBtn: document.getElementById("settings-btn"),
    apiKey: document.getElementById("api-key"),
    saveBtn: document.getElementById("save-btn"),
    settingsError: document.getElementById("settings-error"),
    needKey: document.getElementById("need-key"),
    uploadForm: document.getElementById("upload-form"),
    uploadFile: document.getElementById("upload-file"),
    uploadTitle: document.getElementById("upload-title"),
    uploadLang: document.getElementById("upload-lang"),
    uploadVis: document.getElementById("upload-vis"),
    uploadBtn: document.getElementById("upload-btn"),
    uploadStatus: document.getElementById("upload-status"),
    uploadDiarise: document.getElementById("upload-diarise"),
    uploadEnqueue: document.getElementById("upload-enqueue"),
    dropZone: document.getElementById("drop-zone"),
    ingestTokenInput: document.getElementById("ingest-token-input"),
    ingestCreateBtn: document.getElementById("ingest-create-btn"),
    ingestStatus: document.getElementById("ingest-status"),
    searchForm: document.getElementById("search-form"),
    searchInput: document.getElementById("search-input"),
    searchMode: document.getElementById("search-mode"),
    searchStatus: document.getElementById("search-status"),
    searchResults: document.getElementById("search-results"),
    meetingCount: document.getElementById("meeting-count"),
    refreshBtn: document.getElementById("refresh-btn"),
    meetingList: document.getElementById("meeting-list"),
    detail: document.getElementById("detail"),
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function setStatus(node, text, isError) {
    if (!text) {
      node.classList.add("hidden");
      node.classList.remove("is-error");
      return;
    }
    node.textContent = text;
    node.classList.toggle("is-error", !!isError);
    node.classList.remove("hidden");
  }

  function api(path, options) {
    options = options || {};
    var headers = options.headers || {};
    if (state.apiKey) headers.Authorization = "Bearer " + state.apiKey;
    options.headers = headers;
    return fetch(path, options).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (body) {
        if (!res.ok) {
          var msg = (body && body.error && body.error.message) || ("Error " + res.status);
          var err = new Error(msg);
          err.code = body && body.error && body.error.code;
          err.status = res.status;
          throw err;
        }
        return body;
      });
    });
  }

  function fmtTime(ms) {
    var total = Math.max(0, Math.floor((Number(ms) || 0) / 1000));
    var h = Math.floor(total / 3600);
    var m = Math.floor((total % 3600) / 60);
    var s = total % 60;
    var two = function (n) { return String(n).padStart(2, "0"); };
    return h ? h + ":" + two(m) + ":" + two(s) : two(m) + ":" + two(s);
  }

  function fmtDuration(ms) {
    if (ms == null) return "—";
    return fmtTime(ms);
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.toISOString().slice(0, 16).replace("T", " ") + " UTC";
  }

  // ------------------------------------------------------------ settings
  function showSettingsError(text) {
    setStatus(els.settingsError, text, true);
  }

  function requireKey() {
    els.needKey.classList.toggle("hidden", !!state.apiKey);
    return !!state.apiKey;
  }

  // --------------------------------------------------------------- list
  function meetingMeta(m) {
    var parts = [m.status || "unknown"];
    if (m.started_at) parts.push(fmtDate(m.started_at));
    if (m.duration_ms != null) parts.push(fmtDuration(m.duration_ms));
    if (m.detected_language || m.language_hint) parts.push(m.detected_language || m.language_hint);
    if (m.visibility) parts.push(m.visibility);
    return parts.join(" · ");
  }

  function renderList() {
    els.meetingList.innerHTML = "";
    els.meetingCount.textContent = String(state.meetings.length);
    els.meetingCount.classList.toggle("is-zero", state.meetings.length === 0);
    if (!requireKey()) {
      els.meetingList.appendChild(el("p", "empty-note", "Add an API key to see meetings."));
      return;
    }
    if (state.listError) {
      els.meetingList.appendChild(el("p", "empty-note", state.listError));
      return;
    }
    if (!state.listed) {
      els.meetingList.appendChild(el("p", "empty-note", "Loading meetings..."));
      return;
    }
    if (state.meetings.length === 0) {
      els.meetingList.appendChild(el("p", "empty-note", "No meetings yet. Upload a file to start."));
      return;
    }
    state.meetings.forEach(function (m) {
      var row = el("button", "meeting-row" + (m.id === state.selectedId ? " is-active" : ""));
      row.type = "button";
      row.appendChild(el("span", "meeting-row-title", m.title || m.id));
      row.appendChild(el("span", "meeting-row-meta", meetingMeta(m)));
      if (m.action_count > 0) {
        row.appendChild(el("span", "meeting-row-actions", m.action_count + " action item" + (m.action_count === 1 ? "" : "s")));
      }
      row.addEventListener("click", function () { openMeeting(m.id); });
      els.meetingList.appendChild(row);
    });
  }

  function loadMeetings() {
    if (!requireKey()) {
      state.meetings = [];
      state.listed = false;
      state.listError = "";
      renderList();
      return;
    }
    if (!state.projectsLoaded) loadProjects();
    state.listError = "";
    renderList();
    api("/api/v1/meetings")
      .then(function (data) {
        state.meetings = data.data || [];
        state.listed = true;
        renderList();
      })
      .catch(function (err) {
        state.listed = false;
        state.listError = err.message || "Could not load meetings.";
        renderList();
      });
  }

  function loadProjects() {
    if (!state.apiKey) {
      state.projects = [];
      state.projectsLoaded = false;
      return;
    }
    api("/api/v1/projects")
      .then(function (data) {
        state.projects = data.data || [];
        state.projectsLoaded = true;
        if (state.selected) renderDetail();
      })
      .catch(function () {
        state.projects = [];
        state.projectsLoaded = false;
      });
  }

  // ------------------------------------------------------------- detail
  function renderDetail() {
    els.detail.innerHTML = "";
    if (!state.apiKey) {
      els.detail.appendChild(el("p", "empty-note", "Add your API key in Settings first."));
      return;
    }
    if (state.detailError && !state.selected) {
      els.detail.appendChild(el("p", "empty-note", state.detailError));
      return;
    }
    var m = state.selected;
    if (!m) {
      els.detail.appendChild(el("p", "empty-note", "Pick a meeting to see its summary, action items and transcript."));
      return;
    }

    var head = el("div", "panel-head");
    head.appendChild(el("h2", "detail-title", m.title || m.id));
    var status = el("span", "meeting-status", m.status || "unknown");
    if (m.status === "failed" || m.status === "deleted") status.classList.add("is-bad");
    head.appendChild(status);
    els.detail.appendChild(head);

    els.detail.appendChild(el("p", "detail-meta", meetingMeta(m)));
    if (m.error_code) {
      els.detail.appendChild(el("p", "detail-error", "Error: " + m.error_code));
    }
    if (state.detailError) {
      els.detail.appendChild(el("p", "detail-error", state.detailError));
    }
    var calBtn = el("button", "small ghost", "Export calendar (.ics)");
    calBtn.type = "button";
    calBtn.addEventListener("click", function () { exportCalendar(m, calBtn); });
    els.detail.appendChild(calBtn);

    // Visibility
    var visBox = el("section", "detail-section");
    visBox.appendChild(el("h3", null, "Visibility"));
    var visRow = el("div", "edit-row");
    var visSelect = el("select");
    visSelect.setAttribute("aria-label", "Visibility");
    ["private", "workspace"].forEach(function (v) {
      var o = el("option", null, v);
      o.value = v;
      visSelect.appendChild(o);
    });
    var projects = state.projects || [];
    var hasProject = projects.length > 0 || !!m.project_id;
    if (hasProject) {
      var po = el("option", null, "project");
      po.value = "project";
      visSelect.appendChild(po);
    }
    visSelect.value = m.visibility || "private";
    if (visSelect.value !== (m.visibility || "private")) visSelect.value = "private";
    visRow.appendChild(visSelect);

    var projectSelect = el("select");
    projectSelect.setAttribute("aria-label", "Project");
    var seenProject = false;
    projects.forEach(function (p) {
      var o = el("option", null, p.name || p.id);
      o.value = p.id;
      if (p.id === m.project_id) seenProject = true;
      projectSelect.appendChild(o);
    });
    if (m.project_id && !seenProject) {
      var cur = el("option", null, m.project_id);
      cur.value = m.project_id;
      projectSelect.insertBefore(cur, projectSelect.firstChild);
    }
    if (m.project_id) projectSelect.value = m.project_id;
    visRow.appendChild(projectSelect);
    function syncProjectSelect() {
      projectSelect.classList.toggle("hidden", visSelect.value !== "project");
    }
    syncProjectSelect();
    visSelect.addEventListener("change", syncProjectSelect);

    var visBtn = el("button", "small", "Save visibility");
    visBtn.type = "button";
    visRow.appendChild(visBtn);
    visBox.appendChild(visRow);
    var visStatus = el("p", "status-line hidden");
    visStatus.setAttribute("role", "status");
    visBox.appendChild(visStatus);
    visBtn.addEventListener("click", function () {
      var vis = visSelect.value;
      var body = { visibility: vis };
      if (vis === "project") {
        var pid = projectSelect.value;
        if (!pid) {
          setStatus(visStatus, "Pick a project first.", true);
          return;
        }
        body.project_id = pid;
      }
      visBtn.disabled = true;
      api("/api/v1/meetings/" + encodeURIComponent(m.id), {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
        .then(function (out) {
          state.selected = out;
          loadMeetings();
          renderDetail();
        })
        .catch(function (err) {
          visBtn.disabled = false;
          setStatus(visStatus, err.message || "Could not save visibility.", true);
        });
    });
    els.detail.appendChild(visBox);

    // Summary
    var summaryBox = el("section", "detail-section");
    summaryBox.appendChild(el("h3", null, "Summary"));
    if (m.summary_status === "failed") {
      summaryBox.appendChild(el("p", "detail-error", "Summary failed: " + (m.summary_error || "unknown")));
    } else if (m.summary && m.summary.text) {
      summaryBox.appendChild(el("p", "summary-text", m.summary.text));
      if (m.summary.edited_by) {
        summaryBox.appendChild(el("p", "detail-note", "Edited by " + m.summary.edited_by + " at " + fmtDate(m.summary.edited_at)));
      }
    } else {
      summaryBox.appendChild(el("p", "empty-note", "No summary yet."));
    }
    var sumCol = el("div", "edit-col");
    var sumInput = document.createElement("textarea");
    sumInput.rows = 5;
    sumInput.maxLength = 20000;
    sumInput.placeholder = "Write the summary here.";
    sumInput.setAttribute("aria-label", "Summary text");
    sumInput.value = (m.summary && m.summary.text) || "";
    sumCol.appendChild(sumInput);
    var sumRow = el("div", "edit-row");
    var sumBtn = el("button", "small", "Save summary");
    sumBtn.type = "button";
    sumRow.appendChild(sumBtn);
    sumCol.appendChild(sumRow);
    summaryBox.appendChild(sumCol);
    var sumStatus = el("p", "status-line hidden");
    sumStatus.setAttribute("role", "status");
    summaryBox.appendChild(sumStatus);
    sumBtn.addEventListener("click", function () {
      var text = sumInput.value.trim();
      if (!text) {
        setStatus(sumStatus, "Type the summary text first.", true);
        return;
      }
      sumBtn.disabled = true;
      api("/api/v1/meetings/" + encodeURIComponent(m.id) + "/summary", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text }),
      })
        .then(function (out) {
          state.selected = out;
          renderDetail();
        })
        .catch(function (err) {
          sumBtn.disabled = false;
          setStatus(sumStatus, err.message || "Could not save the summary.", true);
        });
    });
    els.detail.appendChild(summaryBox);

    // Action items
    var actionsBox = el("section", "detail-section");
    actionsBox.appendChild(el("h3", null, "Action items"));
    var items = (m.action_items || []).filter(function (i) { return i.status !== "dismissed"; });
    if (m.action_items_status === "failed") {
      actionsBox.appendChild(el("p", "detail-error", "Action items failed: " + (m.action_items_error || "unknown")));
    }
    if (items.length === 0) {
      actionsBox.appendChild(el("p", "empty-note", "No action items."));
    } else {
      items.forEach(function (item) {
        var row = el("div", "action-row" + (item.status === "done" ? " is-done" : ""));
        var check = el("button", "small ghost action-toggle", item.status === "done" ? "Reopen" : "Mark done");
        check.type = "button";
        check.addEventListener("click", function () { toggleAction(item, check); });
        row.appendChild(check);
        var body = el("div", "action-body");
        body.appendChild(el("span", "action-task", item.task || ""));
        var metaParts = [];
        if (item.owner_label) metaParts.push("Owner: " + item.owner_label);
        if (item.due_text) metaParts.push("Due: " + item.due_text);
        metaParts.push(item.status || "open");
        body.appendChild(el("span", "action-meta", metaParts.join(" · ")));
        row.appendChild(body);
        actionsBox.appendChild(row);
      });
    }
    els.detail.appendChild(actionsBox);

    // Ask about this meeting
    var askBox = el("section", "detail-section");
    var askHead = el("div", "panel-head");
    askHead.appendChild(el("h3", null, "Ask about this meeting"));
    askBox.appendChild(askHead);
    var askInput = document.createElement("textarea");
    askInput.rows = 2;
    askInput.placeholder = "Ask a question about this meeting...";
    askBox.appendChild(askInput);
    var askBtn = el("button", "small", "Ask");
    askBtn.type = "button";
    askBox.appendChild(askBtn);
    var askStatus = el("p", "status-line hidden");
    askStatus.setAttribute("role", "status");
    askBox.appendChild(askStatus);
    var askAnswer = el("p", "summary-text hidden");
    askBox.appendChild(askAnswer);
    askBtn.addEventListener("click", function () {
      var q = askInput.value.trim();
      if (!q) {
        setStatus(askStatus, "Type a question first.", true);
        return;
      }
      askBtn.disabled = true;
      api("/api/v1/meetings/" + encodeURIComponent(m.id) + "/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      })
        .then(function (out) {
          askBtn.disabled = false;
          askAnswer.textContent = out.answer || "";
          askAnswer.classList.remove("hidden");
          if (out.citations && out.citations.length) {
            askAnswer.textContent += "\n\nSegments: " + out.citations.join(", ");
          }
          setStatus(askStatus, "", false);
        })
        .catch(function (err) {
          askBtn.disabled = false;
          setStatus(askStatus, err.message || "Could not answer.", true);
        });
    });
    els.detail.appendChild(askBox);

    // Transcript
    var transcriptBox = el("section", "detail-section");
    var tHead = el("div", "panel-head");
    tHead.appendChild(el("h3", null, "Transcript"));
    tHead.appendChild(el("span", "detail-note", state.segments.length + " segment" + (state.segments.length === 1 ? "" : "s")));
    transcriptBox.appendChild(tHead);
    var speakerMap = [];
    var seenSpeakers = {};
    state.segments.forEach(function (seg) {
      var label = seg.speaker_label || "SPEAKER_1";
      if (!seenSpeakers[label]) {
        seenSpeakers[label] = true;
        speakerMap.push({ label: label, name: seg.speaker_name || "" });
      }
    });
    if (speakerMap.length > 0) {
      var spCol = el("div", "edit-col");
      spCol.appendChild(el("span", "detail-note", "Rename speakers"));
      var renStatus = el("p", "status-line hidden");
      renStatus.setAttribute("role", "status");
      speakerMap.forEach(function (sp) {
        var row = el("div", "edit-row");
        row.appendChild(el("span", "seg-speaker", sp.label));
        var input = document.createElement("input");
        input.type = "text";
        input.maxLength = 120;
        input.placeholder = "Speaker name";
        input.value = sp.name;
        input.setAttribute("aria-label", "Name for " + sp.label);
        row.appendChild(input);
        var btn = el("button", "small", "Rename");
        btn.type = "button";
        row.appendChild(btn);
        btn.addEventListener("click", function () {
          var name = input.value.trim();
          if (!name) {
            setStatus(renStatus, "Type a speaker name first.", true);
            return;
          }
          btn.disabled = true;
          api("/api/v1/meetings/" + encodeURIComponent(m.id), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ rename_speaker: { label: sp.label, name: name } }),
          })
            .then(function () { return openMeeting(m.id, null, true); })
            .catch(function (err) {
              btn.disabled = false;
              setStatus(renStatus, err.message || "Could not rename the speaker.", true);
            });
        });
        spCol.appendChild(row);
      });
      spCol.appendChild(renStatus);
      transcriptBox.appendChild(spCol);
    }
    if (state.segments.length === 0) {
      transcriptBox.appendChild(el("p", "empty-note", "No transcript segments."));
    } else {
      state.segments.forEach(function (seg) {
        var row = el("div", "segment" + (seg.withheld ? " is-withheld" : ""));
        row.setAttribute("data-segment-id", seg.id);
        row.appendChild(el("span", "seg-time", fmtTime(seg.start_ms)));
        row.appendChild(el("span", "seg-speaker", seg.speaker_name || seg.speaker_label || "Speaker"));
        if (seg.withheld) {
          row.appendChild(el("span", "seg-text seg-withheld", "Withheld by policy."));
        } else {
          var textSpan = el("span", "seg-text", seg.text || seg.text_masked || "");
          row.appendChild(textSpan);
          var editBtn = el("button", "small", "Edit");
          editBtn.type = "button";
          row.appendChild(editBtn);
          editBtn.addEventListener("click", function () {
            var area = document.createElement("textarea");
            area.value = seg.text || seg.text_masked || "";
            area.rows = 2;
            area.style.width = "100%";
            row.replaceChild(area, textSpan);
            editBtn.disabled = true;
            var saveBtn = el("button", "small", "Save");
            saveBtn.type = "button";
            row.appendChild(saveBtn);
            var cancelBtn = el("button", "small", "Cancel");
            cancelBtn.type = "button";
            row.appendChild(cancelBtn);
            saveBtn.addEventListener("click", function () {
              saveBtn.disabled = true;
              api("/api/v1/meetings/" + encodeURIComponent(m.id) + "/segments/" + encodeURIComponent(seg.id), {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text: area.value }),
              })
                .then(function () { return openMeeting(m.id, null, true); })
                .catch(function (err) {
                  saveBtn.disabled = false;
                  if (typeof renStatus !== "undefined") {
                    setStatus(renStatus, err.message || "Could not edit the segment.", true);
                  }
                });
            });
            cancelBtn.addEventListener("click", function () {
              openMeeting(m.id, null, true);
            });
          });
        }
        transcriptBox.appendChild(row);
      });
    }
    els.detail.appendChild(transcriptBox);

    if (state.jumpSegmentId) {
      jumpToSegment(state.jumpSegmentId);
    }
  }

  var jumpTarget = null;

  function jumpToSegment(segmentId) {
    if (!segmentId) return;
    var row = els.detail.querySelector('[data-segment-id="' + String(segmentId).replace(/"/g, '\\"') + '"]');
    if (!row) return;
    row.scrollIntoView({ block: "center" });
    row.classList.add("is-jump");
    if (jumpTarget) window.clearTimeout(jumpTarget);
    jumpTarget = window.setTimeout(function () { row.classList.remove("is-jump"); }, 2400);
  }

  function toggleAction(item, button) {
    button.disabled = true;
    var next = item.status === "done" ? "open" : "done";
    api("/api/v1/meetings/" + encodeURIComponent(state.selected.id) + "/action-items/" + encodeURIComponent(item.id), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: next }),
    })
      .then(function () { return openMeeting(state.selected.id, null, true); })
      .catch(function (err) {
        button.disabled = false;
        state.detailError = err.message || "Could not update the action item.";
        renderDetail();
      });
  }

  function exportCalendar(m, button) {
    button.disabled = true;
    var headers = {};
    if (state.apiKey) headers.Authorization = "Bearer " + state.apiKey;
    fetch("/api/v1/meetings/" + encodeURIComponent(m.id) + "/calendar.ics", { headers: headers })
      .then(function (res) {
        if (!res.ok) throw new Error("Could not export the calendar file.");
        return res.blob();
      })
      .then(function (blob) {
        var url = window.URL.createObjectURL(blob);
        var a = document.createElement("a");
        a.href = url;
        a.download = (m.id || "meeting") + ".ics";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
        button.disabled = false;
      })
      .catch(function () { button.disabled = false; });
  }

  function openMeeting(meetingId, jumpSegmentId, quiet) {
    if (!requireKey()) return;
    state.selectedId = meetingId;
    state.jumpSegmentId = jumpSegmentId || null;
    if (!quiet) state.detailError = "";
    renderList();
    if (!quiet) {
      els.detail.innerHTML = "";
      els.detail.appendChild(el("p", "empty-note", "Loading meeting..."));
    }
    Promise.all([
      api("/api/v1/meetings/" + encodeURIComponent(meetingId)),
      api("/api/v1/meetings/" + encodeURIComponent(meetingId) + "/transcript?offset=0&limit=500"),
    ])
      .then(function (results) {
        if (state.selectedId !== meetingId) return;
        state.selected = results[0];
        state.segments = (results[1] && results[1].data) || [];
        state.detailError = "";
        renderDetail();
        var card = els.detail;
        if (card.scrollIntoView && window.innerWidth < 860) card.scrollIntoView({ block: "start" });
      })
      .catch(function (err) {
        if (state.selectedId !== meetingId) return;
        state.selected = null;
        state.segments = [];
        state.detailError = err.message || "Could not load the meeting.";
        renderDetail();
      });
  }

  // ------------------------------------------------------------- upload
  function uploadMeeting(ev) {
    ev.preventDefault();
    if (state.uploadBusy) return;
    var token = (els.ingestTokenInput.value || state.ingestToken || "").trim();
    if (!token && !requireKey()) {
      setStatus(els.uploadStatus, "Add your API key in Settings first, or use an ingest token.", true);
      els.settings.classList.remove("hidden");
      els.settingsBtn.setAttribute("aria-expanded", "true");
      return;
    }
    var file = state.droppedFile || (els.uploadFile.files && els.uploadFile.files[0]);
    if (!file) {
      setStatus(els.uploadStatus, "Pick an audio or video file first.", true);
      return;
    }
    state.uploadBusy = true;
    els.uploadBtn.disabled = true;
    setStatus(els.uploadStatus, "Uploading and processing. This can take a moment...", false);

    var form = new FormData();
    form.append("file", file, file.name);
    var title = els.uploadTitle.value.trim();
    if (title) form.append("title", title);
    form.append("language_hint", els.uploadLang.value || "auto");
    form.append("visibility", els.uploadVis.value || "private");
    if (els.uploadDiarise && els.uploadDiarise.checked) form.append("diarise", "true");
    if (els.uploadEnqueue && els.uploadEnqueue.checked) form.append("enqueue", "true");

    var options = { method: "POST", body: form };
    var endpoint = "/api/v1/meetings/upload";
    if (token) {
      endpoint = "/api/v1/meetings/ingest";
      options.headers = { "X-ONDS-Ingest-Token": token };
    }
    api(endpoint, options)
      .then(function (out) {
        var note = out.duplicate ? "This file is already uploaded. Opened the existing meeting." : "Uploaded: " + (out.title || out.id) + " (" + (out.status || "done") + ").";
        if (out.status === "queued") note += " It will process in the background queue.";
        if (out.status === "failed" && out.error_code) note += " Error: " + out.error_code + ".";
        setStatus(els.uploadStatus, note, out.status === "failed");
        state.droppedFile = null;
        els.dropZone.classList.remove("has-file");
        els.uploadForm.reset();
        if (out.id) {
          openMeeting(out.id);
        }
        loadMeetings();
      })
      .catch(function (err) {
        setStatus(els.uploadStatus, err.message || "Upload failed.", true);
      })
      .finally(function () {
        state.uploadBusy = false;
        els.uploadBtn.disabled = false;
      });
  }

  // ------------------------------------------------------------- search
  function renderSearchResults(results, query) {
    els.searchResults.innerHTML = "";
    if (results.length === 0) {
      els.searchResults.appendChild(el("p", "empty-note", "No matches for \"" + query + "\"."));
      return;
    }
    results.forEach(function (r) {
      var row = el("button", "search-row");
      row.type = "button";
      var top = el("span", "search-top");
      top.appendChild(el("span", "search-title", r.title || r.meeting_id));
      top.appendChild(el("span", "search-time", r.timestamp || fmtTime(r.start_ms)));
      row.appendChild(top);
      var who = r.speaker_name || r.speaker_label || "Speaker";
      row.appendChild(el("span", "search-snippet", who + ": " + (r.snippet || "")));
      row.addEventListener("click", function () { openMeeting(r.meeting_id, r.segment_id); });
      els.searchResults.appendChild(row);
    });
  }

  function runSearch(ev) {
    ev.preventDefault();
    if (!requireKey()) {
      setStatus(els.searchStatus, "Add your API key in Settings first.", true);
      return;
    }
    var query = els.searchInput.value.trim();
    if (!query) {
      setStatus(els.searchStatus, "Type one or more words to search.", true);
      els.searchResults.innerHTML = "";
      return;
    }
    setStatus(els.searchStatus, "Searching...", false);
    els.searchResults.innerHTML = "";
    var mode = (els.searchMode && els.searchMode.value) || "keyword";
    api("/api/v1/meetings/search?mode=" + encodeURIComponent(mode) + "&q=" + encodeURIComponent(query))
      .then(function (data) {
        var results = data.data || [];
        setStatus(els.searchStatus, results.length + " match" + (results.length === 1 ? "" : "es") + ".", false);
        renderSearchResults(results, query);
      })
      .catch(function (err) {
        setStatus(els.searchStatus, err.message || "Search failed.", true);
      });
  }

  // ------------------------------------------------------------- events
  els.uploadForm.addEventListener("submit", uploadMeeting);
  els.searchForm.addEventListener("submit", runSearch);

  function acceptDroppedFile(file) {
    if (!file) return;
    state.droppedFile = file;
    els.dropZone.classList.add("has-file");
    els.dropZone.firstElementChild.textContent = "Selected file: " + file.name;
    if (!els.uploadTitle.value.trim()) els.uploadTitle.value = file.name.replace(/\.[^.]+$/, "");
    if (!state.ingestToken && !state.apiKey) requireKey();
  }
  ["dragenter", "dragover"].forEach(function (name) {
    els.dropZone.addEventListener(name, function (ev) {
      ev.preventDefault();
      els.dropZone.classList.add("is-drag");
    });
  });
  els.dropZone.addEventListener("dragleave", function () { els.dropZone.classList.remove("is-drag"); });
  els.dropZone.addEventListener("drop", function (ev) {
    ev.preventDefault();
    els.dropZone.classList.remove("is-drag");
    var file = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
    acceptDroppedFile(file);
  });
  els.dropZone.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      els.uploadFile.click();
    }
  });
  els.uploadFile.addEventListener("change", function () {
    state.droppedFile = null;
    els.dropZone.classList.remove("has-file");
    els.dropZone.firstElementChild.textContent = "Drop an audio or video file here, or use the File field below.";
  });
  els.ingestCreateBtn.addEventListener("click", function () {
    if (!requireKey()) {
      setStatus(els.ingestStatus, "Add your API key in Settings first.", true);
      return;
    }
    els.ingestCreateBtn.disabled = true;
    api("/api/v1/meetings/ingest-tokens", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "Drop zone" }),
    })
      .then(function (out) {
        els.ingestTokenInput.value = out.token || "";
        state.ingestToken = out.token || "";
        setStatus(els.ingestStatus, "Token created. Copy it now: it is shown once.", false);
      })
      .catch(function (err) {
        setStatus(els.ingestStatus, err.message || "Could not create the token.", true);
      })
      .finally(function () { els.ingestCreateBtn.disabled = false; });
  });
  els.refreshBtn.addEventListener("click", function () {
    loadMeetings();
    if (state.selectedId) openMeeting(state.selectedId, null, true);
  });

  els.settingsBtn.addEventListener("click", function () {
    var open = els.settings.classList.toggle("hidden") === false;
    els.settingsBtn.setAttribute("aria-expanded", open ? "true" : "false");
  });

  els.saveBtn.addEventListener("click", function () {
    state.apiKey = els.apiKey.value.trim();
    localStorage.setItem("onds_api_key", state.apiKey);
    showSettingsError("");
    els.settings.classList.add("hidden");
    els.settingsBtn.setAttribute("aria-expanded", "false");
    state.selectedId = null;
    state.selected = null;
    state.segments = [];
    state.detailError = "";
    renderDetail();
    loadProjects();
    loadMeetings();
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") {
      els.settings.classList.add("hidden");
      els.settingsBtn.setAttribute("aria-expanded", "false");
    }
  });

  els.apiKey.value = state.apiKey;
  requireKey();
  renderDetail();
  loadMeetings();
})();
