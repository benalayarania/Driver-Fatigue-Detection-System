/* Browser port of src/fatigue_monitor (metrics, analyzer, calibration, simulation script).
   Same rules and default thresholds; tests/test_web.py checks that both give the same results. */
(function (root) {
  "use strict";
  var S = {
    eye_closed_ratio: 0.72, microsleep_warn_s: 0.8, microsleep_critical_s: 1.5, perclos_low: 0.12, perclos_medium: 0.22,
    yawn_mar: 0.55, yawn_min_s: 1.2, yawns_medium: 3, head_tilt_deg: 20, head_nod_deg: 18, head_hold_s: 1.5, alert_hold_s: 3
  };
  var LEFT_EYE = [33, 160, 158, 133, 153, 144], RIGHT_EYE = [362, 385, 387, 263, 373, 380];
  var deg = 180 / Math.PI;

  /* ---- metrics ---- */
  function dist(p, a, b) { return Math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1]); }
  function eyeRatio(p, e) { var w = dist(p, e[0], e[3]); return w < 1e-6 ? 0 : (dist(p, e[1], e[5]) + dist(p, e[2], e[4])) / (2 * w); }
  function mouthRatio(p) { var w = dist(p, 78, 308); return w < 1e-6 ? 0 : (dist(p, 81, 178) + dist(p, 13, 14) + dist(p, 311, 402)) / (3 * w); }
  /* m: 4x4 matrix as 16 numbers, row by row */
  function headAngles(m) {
    var n = [0, 1, 2].map(function (c) { return Math.hypot(m[c], m[4 + c], m[8 + c]); });
    var r = function (i, c) { return m[4 * i + c] / n[c]; };
    return { pitch: Math.asin(Math.max(-1, Math.min(1, -r(1, 2)))) * deg, yaw: Math.atan2(r(0, 2), r(2, 2)) * deg, roll: Math.atan2(r(1, 0), r(1, 1)) * deg };
  }
  function measure(points, matrix) {
    var a = headAngles(matrix);
    return { ear: (eyeRatio(points, LEFT_EYE) + eyeRatio(points, RIGHT_EYE)) / 2, mar: mouthRatio(points), pitch: a.pitch, yaw: a.yaw, roll: a.roll };
  }

  /* ---- analyzer ---- */
  function Timer() { this.since = null; }
  Timer.prototype.update = function (t, active) {
    if (!active) { this.since = null; return 0; }
    if (this.since === null) this.since = t;
    return t - this.since;
  };
  function Analyzer(calibration) { this.cal = calibration || { open_ear: 0.30, neutral_pitch: 0, neutral_roll: 0 }; this.reset(); }
  Analyzer.prototype = {
    reset: function () {
      this.last = null; this.recent = []; this.eyesClosed = false; this.closedFor = 0; this.yawnCounted = false;
      this.closed = new Timer(); this.mouth = new Timer(); this.tilt = new Timer(); this.nod = new Timer();
      this.observed = []; this.blinks = []; this.yawns = []; this.level = 0; this.calmSince = null;
    },
    update: function (t, m) {
      var gap = this.last === null ? 0 : t - this.last, seen = gap > 0 && gap <= 0.5 ? gap : 0, threshold = this.cal.open_ear * S.eye_closed_ratio;
      this.last = t;
      if (gap > 0.5) this.clearTimers();
      var out = { signs: [], face: !!m, reliable: false, ear: 0, threshold: threshold, mar: 0, pitch: 0, roll: 0, yaw: 0, closed: 0 };
      if (!m) { this.clearTimers(); this.expire(t); out.level = this.settle(t, 0); }
      else {
        out.reliable = Math.abs(m.yaw) <= 35;
        out.pitch = m.pitch - this.cal.neutral_pitch; out.roll = m.roll - this.cal.neutral_roll; out.yaw = m.yaw; out.mar = m.mar;
        this.recent.push(m.ear); if (this.recent.length > 3) this.recent.shift();
        out.ear = this.recent.slice().sort(function (a, b) { return a - b; })[Math.floor(this.recent.length / 2)];
        out.closed = out.reliable ? this.trackEyes(t, out.ear, threshold, seen) : this.pauseEyes();
        var open = this.mouth.update(t, out.reliable && m.mar > S.yawn_mar);
        if (open === 0) this.yawnCounted = false;
        else if (open >= S.yawn_min_s && !this.yawnCounted) { this.yawns.push(t); this.yawnCounted = true; }
        var tilt = this.tilt.update(t, Math.abs(out.roll) > S.head_tilt_deg), nod = this.nod.update(t, out.pitch > S.head_nod_deg);
        this.expire(t);
        out.signs = this.signs(out.closed, tilt, nod);
        out.level = this.settle(t, combine(out.signs));
      }
      out.perclos = this.perclos(); out.blinks = this.blinks.length; out.yawns = this.yawns.length;
      return out;
    },
    trackEyes: function (t, ear, threshold, seen) {
      this.eyesClosed = ear < (this.eyesClosed ? threshold * 1.08 : threshold);
      var before = this.closedFor, now = this.closed.update(t, this.eyesClosed);
      if (!this.eyesClosed && before >= 0.05 && before <= 0.5) this.blinks.push(t);
      this.closedFor = now;
      if (seen) this.observed.push([t, seen, this.eyesClosed]);
      return now;
    },
    pauseEyes: function () { this.eyesClosed = false; this.closedFor = 0; this.recent = []; return this.closed.update(0, false); },
    perclos: function () {
      var total = 0, shut = 0;
      this.observed.forEach(function (o) { total += o[1]; if (o[2]) shut += o[1]; });
      return total < 20 ? 0 : shut / total;
    },
    signs: function (closed, tilt, nod) {
      var s = [], p = this.perclos(), y = this.yawns.length, pc = "Eyes closed " + Math.round(p * 100) + "% of the last minute";
      if (closed >= S.microsleep_critical_s) s.push(["eyes", 3, "Eyes closed for " + closed.toFixed(1) + " s"]);
      else if (closed >= S.microsleep_warn_s) s.push(["eyes", 2, "Long eye closure"]);
      if (p >= S.perclos_medium) s.push(["perclos", 2, pc]); else if (p >= S.perclos_low) s.push(["perclos", 1, pc]);
      if (y >= S.yawns_medium) s.push(["yawn", 2, y + " yawns in five minutes"]); else if (y) s.push(["yawn", 1, "Yawning"]);
      if (nod >= S.head_hold_s) s.push(["nod", 2, "Head dropped forward"]);
      if (tilt >= S.head_hold_s) s.push(["tilt", 1, "Head tilted sideways"]);
      return s;
    },
    settle: function (t, raw) {
      if (raw >= this.level) { this.level = raw; this.calmSince = null; }
      else if (this.calmSince === null) this.calmSince = t;
      else if (t - this.calmSince >= S.alert_hold_s) { this.level = raw; this.calmSince = null; }
      return this.level;
    },
    clearTimers: function () { this.pauseEyes(); [this.mouth, this.tilt, this.nod].forEach(function (x) { x.update(0, false); }); this.yawnCounted = false; },
    expire: function (t) {
      while (this.observed.length && t - this.observed[0][0] > 60) this.observed.shift();
      while (this.blinks.length && t - this.blinks[0] > 60) this.blinks.shift();
      while (this.yawns.length && t - this.yawns[0] > 300) this.yawns.shift();
    }
  };
  function combine(signs) { // two separate medium signs together are critical
    if (signs.filter(function (s) { return s[1] >= 2; }).length >= 2) return 3;
    return signs.reduce(function (a, s) { return Math.max(a, s[1]); }, 0);
  }

  /* ---- calibration ---- */
  function median(v) { v = v.slice().sort(function (a, b) { return a - b; }); var h = v.length >> 1; return v.length % 2 ? v[h] : (v[h - 1] + v[h]) / 2; }
  function spread(v) { var a = v.reduce(function (x, y) { return x + y; }, 0) / v.length; return Math.sqrt(v.reduce(function (x, y) { return x + (y - a) * (y - a); }, 0) / v.length); }
  function Calibrator() { this.start = null; this.frames = 0; this.samples = []; }
  Calibrator.prototype.add = function (t, m) { if (this.start === null) this.start = t; this.frames++; if (m) this.samples.push(m); return Math.min((t - this.start) / 5, 1); };
  Calibrator.prototype.result = function () {
    var s = this.samples, of = function (k) { return s.map(function (m) { return m[k]; }); };
    if (s.length < 30 || s.length < 0.7 * this.frames) throw new Error("Your face was not visible long enough. Face the camera and try again.");
    if (spread(of("pitch")) > 6 || spread(of("roll")) > 6) throw new Error("Your head moved too much. Keep still and try again.");
    if (median(of("ear")) < 0.15) throw new Error("Your eyes looked closed. Open them normally, add light, and try again.");
    return { open_ear: median(of("ear")), neutral_pitch: median(of("pitch")), neutral_roll: median(of("roll")) };
  };

  /* ---- 60-second simulation ---- */
  function script(t) {
    var s = t % 60, sin = Math.sin, m = { ear: 0.31 + 0.008 * sin(s * 2.1), mar: 0.04, pitch: 1.5 * sin(s * 0.7), roll: 1.2 * sin(s * 0.5), yaw: 5 * sin(s * 0.35) };
    if (s % 4 < 0.17) m.ear = 0.07;
    if (s >= 14 && s < 16.5) { m.mar = 0.04 + 0.75 * sin((s - 14) / 2.5 * Math.PI); m.ear = 0.25; }
    if (s >= 25 && s < 26.1) m.ear = 0.08;
    if (s >= 34 && s < 37) m.pitch = 27 * Math.pow(sin((s - 34) / 3 * Math.PI), 0.4);
    if (s >= 44 && s < 46.6) { m.ear = 0.05; m.pitch = 9 * (s - 44); }
    return m;
  }

  var api = { Analyzer: Analyzer, Calibrator: Calibrator, measure: measure, script: script, settings: S, LEFT_EYE: LEFT_EYE, RIGHT_EYE: RIGHT_EYE };
  if (typeof module !== "undefined" && module.exports) module.exports = api; else root.Fatigue = api;
})(this);
