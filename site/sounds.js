/* Interface sounds, made live in the browser (no audio files). index.html loads this file only when
   someone turns sound on, and decides when each sound plays.

   The player and all the sounds except "heartbeat" are from Procedural Sounds
   (https://github.com/m1ckc3s/procedural-sounds), which adapted the "core" and "minimal" sounds
   from https://github.com/raphaelsalaja/audio. To swap a sound: press "Copy sound" on
   https://procedural-sounds.vercel.app and paste its {...} over one below.

   MIT License

   Copyright (c) 2026 Mick Cesanek

   Permission is hereby granted, free of charge, to any person obtaining a copy
   of this software and associated documentation files (the "Software"), to deal
   in the Software without restriction, including without limitation the rights
   to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
   copies of the Software, and to permit persons to whom the Software is
   furnished to do so, subject to the following conditions:

   The above copyright notice and this permission notice shall be included in all
   copies or substantial portions of the Software.

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
   SOFTWARE.

   Copyright (c) 2026 Raphael Salaja (raphaelsalaja/audio), under the same MIT License. */
(function () {
  const SOUNDS = {
    on: {"layers": [{"source": {"type": "sine", "frequency": 880}, "envelope": {"attack": 0, "decay": 0.02, "sustain": 0, "release": 0.006}, "gain": 0.08}, {"source": {"type": "sine", "frequency": 1320}, "envelope": {"attack": 0, "decay": 0.02, "sustain": 0, "release": 0.006}, "delay": 0.03, "gain": 0.07}]},  // minimal/toggle-on
    off: {"layers": [{"source": {"type": "sine", "frequency": 1320}, "envelope": {"attack": 0, "decay": 0.02, "sustain": 0, "release": 0.006}, "gain": 0.08}, {"source": {"type": "sine", "frequency": 880}, "envelope": {"attack": 0, "decay": 0.02, "sustain": 0, "release": 0.006}, "delay": 0.03, "gain": 0.07}]},  // minimal/toggle-off
    select: {"source": {"type": "sine", "frequency": 1100}, "envelope": {"attack": 0, "decay": 0.02, "sustain": 0, "release": 0.006}, "gain": 0.08},  // minimal/select
    open: {"source": {"type": "sine", "frequency": {"start": 430, "end": 1400}}, "envelope": {"attack": 0, "decay": 0.08, "sustain": 0, "release": 0.025}, "gain": 0.1},  // core/modal-open
    close: {"source": {"type": "sine", "frequency": {"start": 730, "end": 430}}, "envelope": {"attack": 0, "decay": 0.08, "sustain": 0, "release": 0.025}, "gain": 0.08},  // core/modal-close
    copy: {"layers": [{"source": {"type": "sine", "frequency": 1000}, "envelope": {"attack": 0, "decay": 0.012, "sustain": 0, "release": 0.004}, "gain": 0.08}, {"source": {"type": "sine", "frequency": 1200}, "envelope": {"attack": 0, "decay": 0.012, "sustain": 0, "release": 0.004}, "delay": 0.035, "gain": 0.07}]},  // minimal/copy
    whirl: {"source": {"type": "noise", "color": "white"}, "filter": {"type": "bandpass", "frequency": 300, "resonance": 1.5, "envelope": {"attack": 0.04, "peak": 4000, "decay": 0.16}}, "envelope": {"attack": 0.02, "decay": 0.25, "sustain": 0, "release": 0.08}, "gain": 0.15},  // core/whoosh
    hover: {"source": {"type": "sine", "frequency": 1300}, "envelope": {"attack": 0.005, "decay": 0.015, "sustain": 0, "release": 0.008}, "gain": 0.04},  // core/hover
    leave: {"source": {"type": "noise", "color": "white"}, "filter": {"type": "bandpass", "frequency": 500, "resonance": 1, "envelope": {"attack": 0.02, "peak": 3500, "decay": 0.12}}, "envelope": {"attack": 0.01, "decay": 0.15, "sustain": 0, "release": 0.05}, "gain": 0.07},  // core/slide-up
    // Our own: two soft, low thumps, timed to the heart's two swells in setupHeartbeat().
    heartbeat: {"layers": [
      {"delay": 0.05, "source": {"type": "sine", "frequency": {"start": 170, "end": 75}}, "envelope": {"attack": 0.008, "decay": 0.13, "sustain": 0, "release": 0.04}, "gain": 0.3},
      {"delay": 0.3, "source": {"type": "sine", "frequency": {"start": 200, "end": 90}}, "envelope": {"attack": 0.008, "decay": 0.1, "sustain": 0, "release": 0.04}, "gain": 0.2}]},
  };
  // Evens out how loud they seem (1 = as it came), by the library's own rule: 80% of the way to
  // -25 dB (-35 for hover). Set by hand: the whirl sits a little under the rest, and the heartbeat is low-pitched,
  // which sounds quieter than it measures.
  const LEVELS = { on: 2.3, off: 2.3, select: 2.9, open: 1.4, close: 1.7, copy: 2.9, whirl: 1.5, hover: 1.9, leave: 3.8, heartbeat: 0.9 };

  function playSound(patch, ctx, output) {
    const S = 0.0001;
    const t0 = ctx.currentTime;

    function noiseBuffer(seconds, color) {
      const len = Math.max(1, Math.floor(ctx.sampleRate * seconds));
      const buf = ctx.createBuffer(1, len, ctx.sampleRate);
      const d = buf.getChannelData(0);
      if (color === "pink") {
        let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
        for (let i = 0; i < len; i++) {
          const w = Math.random() * 2 - 1;
          b0 = 0.99886 * b0 + w * 0.0555179;
          b1 = 0.99332 * b1 + w * 0.0750759;
          b2 = 0.969 * b2 + w * 0.153852;
          b3 = 0.8665 * b3 + w * 0.3104856;
          b4 = 0.55 * b4 + w * 0.5329522;
          b5 = -0.7616 * b5 - w * 0.016898;
          d[i] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11;
          b6 = w * 0.115926;
        }
      } else if (color === "brown") {
        let last = 0;
        for (let i = 0; i < len; i++) {
          const w = Math.random() * 2 - 1;
          last = (last + 0.02 * w) / 1.02;
          d[i] = last * 3.5;
        }
      } else {
        for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
      }
      return buf;
    }

    function reverb(o) {
      const decay = o.decay == null ? 0.5 : o.decay;
      const mix = o.mix == null ? 0.3 : o.mix;
      const damping = o.damping == null ? 0 : o.damping;
      const input = ctx.createGain(), output = ctx.createGain();
      const dry = ctx.createGain(); dry.gain.value = 1 - mix;
      input.connect(dry); dry.connect(output);
      const wet = ctx.createGain(); wet.gain.value = mix; input.connect(wet);
      const wetOut = ctx.createGain(); wetOut.connect(output);
      const len = Math.ceil(ctx.sampleRate * decay * (o.roomSize == null ? 1 : o.roomSize));
      const buf = ctx.createBuffer(2, len, ctx.sampleRate);
      for (let ch = 0; ch < 2; ch++) {
        const d = buf.getChannelData(ch);
        for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.exp(-i / (len * 0.28));
        if (damping > 0) {
          const c = Math.min(damping, 0.99);
          let prev = 0;
          for (let i = 0; i < len; i++) { prev = d[i] * (1 - c) + prev * c; d[i] = prev; }
        }
      }
      const conv = ctx.createConvolver(); conv.buffer = buf;
      const pre = o.preDelay == null ? 0 : o.preDelay;
      if (pre > 0) {
        const pd = ctx.createDelay(Math.max(pre + 0.01, 1));
        pd.delayTime.value = pre;
        wet.connect(pd); pd.connect(conv);
      } else {
        wet.connect(conv);
      }
      conv.connect(wetOut);
      return { input: input, output: output };
    }

    function shimmer(o) {
      const input = ctx.createGain(), output = ctx.createGain();
      input.connect(output);
      const delay = ctx.createDelay(1); delay.delayTime.value = o.delay;
      const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = o.lowpass == null ? 4000 : o.lowpass;
      const fb = ctx.createGain(); fb.gain.value = o.feedback;
      const wet = ctx.createGain(); wet.gain.value = o.wet;
      input.connect(delay); delay.connect(lp); lp.connect(fb); fb.connect(delay);
      lp.connect(wet); wet.connect(output);
      return { input: input, output: output };
    }

    for (const layer of (patch.layers || [patch])) {
      const t = t0 + (layer.delay || 0);
      const gain = layer.gain == null ? 0.5 : layer.gain;
      const env = layer.envelope;
      const a = env ? env.attack || 0 : 0;
      const d = env ? env.decay : 0;
      const sus = env ? env.sustain || 0 : 0;
      const rel = env ? env.release || 0 : 0;
      const dur = env ? a + d + rel : 0.5;

      const g = ctx.createGain();
      if (!env) {
        g.gain.setValueAtTime(gain, t);
        g.gain.setTargetAtTime(S, t, 0.15);
      } else if (env.curve === "ramp") {
        const peak = Math.max(gain, S);
        g.gain.setValueAtTime(S, t);
        if (a > 0) g.gain.exponentialRampToValueAtTime(peak, t + a);
        else g.gain.setValueAtTime(peak, t);
        g.gain.exponentialRampToValueAtTime(S, t + a + d);
      } else {
        g.gain.setValueAtTime(S, t);
        if (a > 0) g.gain.linearRampToValueAtTime(gain, t + a);
        else g.gain.setValueAtTime(gain, t);
        if (sus > 0) {
          g.gain.setTargetAtTime(Math.max(sus * gain, S), t + a, d / 3);
          if (rel > 0) g.gain.setTargetAtTime(S, t + a + d, rel / 3);
        } else {
          g.gain.setTargetAtTime(S, t + a, d / 3);
        }
      }

      let src;
      const s = layer.source;
      if (s.type === "noise") {
        src = ctx.createBufferSource();
        src.buffer = noiseBuffer(dur + 0.1, s.color);
      } else {
        src = ctx.createOscillator();
        src.type = s.type;
        const f = s.frequency;
        if (typeof f === "number") {
          src.frequency.setValueAtTime(f, t);
        } else {
          src.frequency.setValueAtTime(f.start, t);
          src.frequency.exponentialRampToValueAtTime(Math.max(f.end, 1), t + Math.min(f.time == null ? dur : f.time, dur));
        }
        if (s.detune) src.detune.value = s.detune;
        if (s.fm) {
          const carrier = typeof f === "number" ? f : f.start;
          const mod = ctx.createOscillator();
          mod.type = "sine";
          mod.frequency.value = carrier * s.fm.ratio;
          const mg = ctx.createGain();
          mg.gain.value = s.fm.depth;
          mod.connect(mg); mg.connect(src.frequency);
          mod.start(t); mod.stop(t + dur + 0.1);
        }
      }
      src.start(t); src.stop(t + dur + 0.1);

      let node = src;
      const filters = !layer.filter ? [] : (Array.isArray(layer.filter) ? layer.filter : [layer.filter]);
      for (const f of filters) {
        const bq = ctx.createBiquadFilter();
        bq.type = f.type;
        bq.frequency.setValueAtTime(f.frequency, t);
        bq.Q.value = f.Q == null ? (f.resonance == null ? 1 : f.resonance) : f.Q;
        if (f.envelope) {
          const peakAt = t + (f.envelope.attack || 0);
          bq.frequency.linearRampToValueAtTime(f.envelope.peak, peakAt);
          bq.frequency.exponentialRampToValueAtTime(Math.max(f.frequency, 1), peakAt + f.envelope.decay);
        }
        node.connect(bq); node = bq;
      }
      node.connect(g);

      let out = g;
      for (const fx of (layer.effects || [])) {
        const built = fx.type === "reverb" ? reverb(fx) : fx.type === "delay" ? shimmer(fx) : null;
        if (!built) continue;
        out.connect(built.input); out = built.output;
      }
      out.connect(output);
    }
  }

  window.playUiSound = (name, ctx, output) => {
    const level = ctx.createGain();
    level.gain.value = LEVELS[name] ?? 1;
    level.connect(output);
    playSound(SOUNDS[name], ctx, level);
  };
  window.playUiSound.names = Object.keys(SOUNDS);
})();
