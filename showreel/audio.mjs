// Generates a WAV soundtrack: kick on every beat, accent hits on scene changes
import { writeFileSync } from 'fs';

const SR = 44100;
const DUR = 15.5;
const BPM = 120;
const BEAT = 60/BPM; // 0.5s
const NS = Math.ceil(SR * DUR);
const buf = new Float32Array(NS);

function addSine(buf, startS, freq, amp, decayRate) {
  const len = Math.min(buf.length - startS, Math.ceil(SR * 0.5));
  for (let i = 0; i < len; i++) {
    const t = i / SR;
    const env = amp * Math.exp(-decayRate * t);
    buf[startS + i] += env * Math.sin(2 * Math.PI * freq * t);
  }
}

function kick(buf, tSec) {
  const s = Math.floor(tSec * SR);
  if (s >= buf.length) return;
  // Pitch-swept sine: 80Hz → 30Hz
  const len = Math.min(buf.length - s, Math.ceil(SR * 0.18));
  for (let i = 0; i < len; i++) {
    const t = i / SR;
    const freq = 80 * Math.exp(-t * 25);
    const env = Math.exp(-t * 22) * 0.9;
    buf[s + i] += env * Math.sin(2 * Math.PI * freq * t);
  }
  // Noise click transient
  for (let i = 0; i < Math.min(60, buf.length - s); i++) {
    buf[s + i] += (Math.random() * 2 - 1) * 0.3 * Math.exp(-i / 8);
  }
}

function hihat(buf, tSec, vol=0.18) {
  const s = Math.floor(tSec * SR);
  const len = Math.min(buf.length - s, Math.ceil(SR * 0.04));
  for (let i = 0; i < len; i++) {
    buf[s + i] += (Math.random() * 2 - 1) * vol * Math.exp(-i / (len * 0.5));
  }
}

function accent(buf, tSec, freq=440, vol=0.5) {
  addSine(buf, Math.floor(tSec * SR), freq, vol, 8);
  addSine(buf, Math.floor(tSec * SR), freq * 1.5, vol * 0.3, 12);
}

// Kick on every beat
for (let b = 0; b * BEAT < DUR; b++) {
  kick(buf, b * BEAT);
  // hi-hat on off-beats
  hihat(buf, b * BEAT + BEAT * 0.5);
}

// Scene change accents
const hits = [0.0, 2.0, 6.0, 8.5, 11.0, 13.0];
hits.forEach(t => accent(buf, t, 660, 0.4));

// Normalize
let peak = 0;
for (let i = 0; i < buf.length; i++) peak = Math.max(peak, Math.abs(buf[i]));
if (peak > 0) for (let i = 0; i < buf.length; i++) buf[i] = buf[i] / peak * 0.88;

// Write WAV
function writeWav(samples, sr, path) {
  const dataLen = samples.length * 2; // 16-bit mono
  const header = Buffer.alloc(44);
  header.write('RIFF', 0);
  header.writeUInt32LE(36 + dataLen, 4);
  header.write('WAVE', 8);
  header.write('fmt ', 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);  // PCM
  header.writeUInt16LE(1, 22);  // mono
  header.writeUInt32LE(sr, 24);
  header.writeUInt32LE(sr * 2, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write('data', 36);
  header.writeUInt32LE(dataLen, 40);

  const pcm = Buffer.alloc(dataLen);
  for (let i = 0; i < samples.length; i++) {
    const v = Math.max(-1, Math.min(1, samples[i]));
    pcm.writeInt16LE(Math.round(v * 32767), i * 2);
  }
  writeFileSync(path, Buffer.concat([header, pcm]));
  console.log('Audio written:', path);
}

writeWav(buf, SR, new URL('./audio.wav', import.meta.url).pathname);
