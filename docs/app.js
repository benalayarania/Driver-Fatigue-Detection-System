(function () {
  "use strict";
  var F = window.Fatigue, $ = function (id) { return document.getElementById(id); };
  var NAMES = ["Awake", "Early signs", "Drowsy", "Danger"], COLORS = ["#4cc38a", "#f2c94c", "#f2994a", "#ff6b6b"];
  var ADVICE = ["No signs of fatigue.", "First signs of fatigue. Plan a break.", "Take a break at the next safe place.", "Stop as soon as it is safe."];
  var VERSION = "0.10.14", CDN = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@" + VERSION;
  var MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
  var view = $("view"), g = view.getContext("2d"), analyzer = new F.Analyzer(), personal = null, detector = null;
  var job = 0, stream = null, calibrator = null, history = [], shownLevel = 0, audio = null, lastSound = -99, lastPaint = 0;

  /* ---- drawing ---- */
  function drawFace(m) {
    var line = "#b2c8d6", soft = "#586878", dx = 2 * m.yaw, dy = 2.2 * m.pitch;
    g.fillStyle = "#161c26"; g.fillRect(0, 0, 640, 480);
    g.save(); g.translate(320 + dx * 0.5, 232 + dy); g.rotate(m.roll / 57.2958); g.lineWidth = 3; g.lineCap = "round";
    function oval(x, y, rx, ry, c, a, b, fill) { g.beginPath(); g.ellipse(x, y, Math.max(rx, 1), Math.max(ry, 1), 0, (a || 0) / 57.2958, (b || 360) / 57.2958); if (fill) { g.fillStyle = c; g.fill(); } else { g.strokeStyle = c; g.stroke(); } }
    oval(0, 250, 190, 110, soft, 180, 360); oval(0, 0, 118, 152, line);
    [-48, 48].forEach(function (s) {
      var x = s + dx, y = -28 + dy * 0.3, o = 27 * m.ear / 0.31 * 0.55;
      oval(x, y, 27, o, line); if (o > 6) oval(x + dx * 0.2, y, 7, 7, line, 0, 360, true);
      oval(x, -58 + dy * 0.3, 30, 9, soft, 200, 340);
    });
    g.beginPath(); g.moveTo(dx, -12 + dy * 0.4); g.lineTo(dx * 1.4 - 5, 26 + dy * 0.4); g.strokeStyle = soft; g.stroke();
    oval(dx, 74 + dy * 0.2, 36, 3 + 34 * m.mar, line); g.restore();
  }
  function drawEyes(points, level) {
    g.strokeStyle = COLORS[level]; g.lineWidth = 2;
    [F.LEFT_EYE, F.RIGHT_EYE].forEach(function (e) { g.beginPath(); e.forEach(function (i, n) { g[n ? "lineTo" : "moveTo"](points[i][0], points[i][1]); }); g.closePath(); g.stroke(); });
  }
  function drawChart(now) {
    var c = $("chart"), r = window.devicePixelRatio || 1, w = c.clientWidth, h = 150, k = c.getContext("2d");
    if (c.width !== Math.round(w * r)) { c.width = Math.round(w * r); c.height = h * r; c.style.height = h + "px"; }
    k.setTransform(r, 0, 0, r, 0, 0); k.clearRect(0, 0, w, h);
    var x = function (t) { return w - (now - t) / 30 * w; }, y = function (v) { return h - 6 - Math.min(v, 0.45) / 0.45 * (h - 12); };
    var lim = y(analyzer.cal.open_ear * F.settings.eye_closed_ratio);
    k.strokeStyle = "#9aa7b5"; k.setLineDash([5, 5]); k.beginPath(); k.moveTo(0, lim); k.lineTo(w, lim); k.stroke(); k.setLineDash([]);
    k.strokeStyle = "#5fb4e8"; k.lineWidth = 2; k.beginPath(); var pen = false;
    history.forEach(function (p) { if (p[1] === null) { pen = false; return; } k[pen ? "lineTo" : "moveTo"](x(p[0]), y(p[1])); pen = true; });
    k.stroke();
  }

  /* ---- panel ---- */
  function gauge(label, text, v, max, limit) {
    var over = limit !== null && v > limit;
    return '<div class="g">' + label + "<span>" + text + "</span><div><i" + (over ? ' class="over"' : "") + ' style="width:' + Math.max(0, Math.min(100, v / max * 100)) + '%"></i>' + (limit === null ? "" : '<b style="left:' + limit / max * 100 + '%"></b>') + "</div></div>";
  }
  function show(a, t, clock) {
    if (a.level !== shownLevel) {
      if (a.level > 0) {
        if (!$("log").querySelector("[data-t]")) $("log").innerHTML = "";
        var li = document.createElement("li"); li.dataset.t = t;
        li.textContent = clock + "  " + NAMES[a.level] + (a.signs.length ? ": " + a.signs.map(function (s) { return s[2]; }).join(", ") : "");
        $("log").prepend(li); while ($("log").children.length > 40) $("log").lastChild.remove();
      }
      $("level").dataset.level = a.level; $("name").textContent = NAMES[a.level]; $("advice").textContent = ADVICE[a.level];
      if (a.level > shownLevel) lastSound = -99;
      shownLevel = a.level;
    }
    beep(t, a.level);
    if (performance.now() - lastPaint < 66) return;
    lastPaint = performance.now();
    var why = a.face ? (a.reliable ? a.signs.map(function (s) { return "<li>" + s[2] + "</li>"; }).join("") : "<li>Head turned away: eyes and mouth are ignored</li>") : "<li>No face visible</li>";
    if ($("signs").innerHTML !== why) $("signs").innerHTML = why;
    $("gauges").innerHTML = gauge("Eyes closed, last minute", Math.round(a.perclos * 100) + "%", a.perclos, 0.4, F.settings.perclos_low) +
      gauge("Eyes closed now", a.closed.toFixed(1) + " s", a.closed, 3, F.settings.microsleep_warn_s) + gauge("Mouth opening", a.mar.toFixed(2), a.mar, 1, F.settings.yawn_mar) +
      gauge("Head drop", Math.round(a.pitch) + "°", a.pitch, 40, F.settings.head_nod_deg) + gauge("Sideways tilt", Math.round(Math.abs(a.roll)) + "°", Math.abs(a.roll), 40, F.settings.head_tilt_deg) +
      '<div class="g">Blinks per minute<span>' + a.blinks + '</span></div><div class="g">Yawns, last 5 min<span>' + a.yawns + "</span></div>";
    drawChart(t);
  }
  function beep(t, level) {
    if (!audio || !level || t - lastSound < [0, 20, 8, 2][level]) return;
    lastSound = t;
    for (var i = 0; i < level; i++) {
      var o = audio.createOscillator(), v = audio.createGain(), at = audio.currentTime + i * 0.22;
      o.frequency.value = 520 + 160 * level; v.gain.setValueAtTime(0.12, at); v.gain.exponentialRampToValueAtTime(0.001, at + 0.18);
      o.connect(v).connect(audio.destination); o.start(at); o.stop(at + 0.2);
    }
  }
  function step(t, m, clock) {
    if (calibrator) {
      var p = calibrator.add(t, m); $("status").textContent = "Calibrating… look ahead normally (" + Math.round(p * 100) + "%)";
      if (p >= 1) {
        try { personal = calibrator.result(); analyzer = new F.Analyzer(personal); $("status").textContent = "Calibrated for you."; } catch (e) { $("status").textContent = e.message; }
        calibrator = null; $("cal").disabled = false;
      }
    }
    var a = analyzer.update(t, m);
    history.push([t, m ? a.ear : null]); while (history.length && t - history[0][0] > 30) history.shift();
    show(a, t, clock); return a;
  }
  function fresh(cal) {
    if (stream) stream.getTracks().forEach(function (x) { x.stop(); });
    stream = null; calibrator = null; analyzer = new F.Analyzer(cal); history = []; lastSound = -99; shownLevel = 0;
    $("level").dataset.level = 0; $("name").textContent = NAMES[0]; $("advice").textContent = ADVICE[0]; $("signs").innerHTML = "";
    $("log").innerHTML = '<li class="muted">No alerts yet.</li>'; $("cam").textContent = "Use my webcam"; $("cal").disabled = true;
    return ++job;
  }

  /* ---- sources ---- */
  function simulate(message) {
    var me = fresh(), start = performance.now(), n = 0;
    $("tag").textContent = "Simulation"; view.width = 640; view.height = 480; $("status").textContent = message || "";
    (function loop() {
      if (me !== job) return;
      var target = Math.floor((performance.now() - start) / 1000 * 30), m = null;
      if (target - n > 60) { start += (target - n) / 30 * 1000; target = n; } // the tab was in the background
      for (; n <= target; n++) { m = F.script(n / 30); step(n / 30, m, Math.floor(n / 1800) + ":" + ("0" + Math.floor(n / 30) % 60).slice(-2)); }
      if (m) drawFace(m);
      requestAnimationFrame(loop);
    })();
  }
  async function loadDetector() {
    if (detector) return detector;
    var V = await import(CDN + "/vision_bundle.mjs"), files = await V.FilesetResolver.forVisionTasks(CDN + "/wasm");
    var make = function (d) { return V.FaceLandmarker.createFromOptions(files, { baseOptions: { modelAssetPath: MODEL, delegate: d }, runningMode: "VIDEO", numFaces: 1, outputFacialTransformationMatrixes: true }); };
    try { detector = await make("GPU"); } catch (e) { detector = await make("CPU"); }
    return detector;
  }
  async function webcam() {
    var got;
    $("status").textContent = "Waiting for the camera…";
    try { got = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 } } }); }
    catch (e) { $("status").textContent = "No camera access. Allow the camera in your browser, or keep watching the simulation."; return; }
    var me = fresh(personal); stream = got; $("cam").textContent = "Stop webcam"; $("tag").textContent = "Webcam"; $("status").textContent = "Loading the face model (about 13 MB the first time)…";
    var video = document.createElement("video"); video.muted = true; video.playsInline = true; video.srcObject = got;
    try {
      await video.play(); await loadDetector();
      if (me !== job) return;
      view.width = video.videoWidth; view.height = video.videoHeight; $("cal").disabled = false;
      $("status").textContent = personal ? "" : "For better results, press Calibrate and look ahead normally for 5 seconds.";
      var last = -1;
      (function loop() {
        if (me !== job) return;
        if (video.currentTime !== last && video.videoWidth) {
          last = video.currentTime;
          g.save(); g.scale(-1, 1); g.drawImage(video, -view.width, 0, view.width, view.height); g.restore(); // mirrored, like the desktop app
          var now = performance.now(), r = detector.detectForVideo(view, now), m = null, points = null;
          if (r.faceLandmarks.length) {
            points = r.faceLandmarks[0].map(function (p) { return [p.x * view.width, p.y * view.height]; });
            var d = r.facialTransformationMatrixes[0].data, rows = [];
            for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) rows.push(d[4 * j + i]); // stored column by column
            m = F.measure(points, rows);
          }
          var a = step(now / 1000, m, new Date().toLocaleTimeString());
          if (points) drawEyes(points, a.level);
        }
        requestAnimationFrame(loop);
      })();
    } catch (e) { console.error(e); if (me === job) simulate("The face model could not be loaded. Check your connection. Showing the simulation instead."); }
  }

  $("cam").onclick = function () { if (stream) simulate("Webcam stopped."); else webcam(); };
  $("sim").onclick = function () { simulate(); };
  $("cal").onclick = function () { calibrator = new F.Calibrator(); this.disabled = true; };
  $("snd").onclick = function () {
    if (audio) { audio.close(); audio = null; } else { audio = new (window.AudioContext || window.webkitAudioContext)(); lastSound = -99; }
    this.textContent = audio ? "Sound on" : "Sound off"; this.setAttribute("aria-pressed", !!audio);
  };
  simulate();
})();
