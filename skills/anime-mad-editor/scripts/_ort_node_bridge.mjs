// Zero-pip Node.js ONNX Runtime bridge (CPU + DirectML GPU) for Anime MAD Editor v1.5.1.
// Supports BOTH:
//   1. Persistent worker mode (`node _ort_node_bridge.mjs --worker <init.json>`): loads the ONNX model ONCE
//      onto DirectML GPU / CPU and executes multiple NDJSON inference requests over stdin/stdout with minimal latency.
//   2. One-shot mode (`node _ort_node_bridge.mjs <job.json>`): backward-compatible single job execution.
import fs from 'node:fs';
import { createRequire } from 'node:module';
import readline from 'node:readline';

const require = createRequire(import.meta.url);
const ort = require('onnxruntime-node');

function extractInputShapes(session) {
  const shapes = {};
  try {
    const meta = session.inputMetadata;
    if (Array.isArray(meta)) {
      for (const item of meta) {
        if (item && item.name && Array.isArray(item.shape)) {
          shapes[item.name] = item.shape.map((d) => (typeof d === 'number' ? d : -1));
        }
      }
    } else if (meta && typeof meta === 'object') {
      for (const [k, v] of Object.entries(meta)) {
        if (v && Array.isArray(v.shape)) {
          shapes[k] = v.shape.map((d) => (typeof d === 'number' ? d : -1));
        }
      }
    }
  } catch (_e) {
    // Optional metadata; Python side handles unknown shapes cleanly.
  }
  return shapes;
}

async function createSession(modelPath, providers) {
  const want = Array.isArray(providers) && providers.length > 0 ? providers : ['dml', 'cpu'];
  let session = null;
  let activeProvider = 'cpu';
  for (const prov of want) {
    try {
      session = await ort.InferenceSession.create(modelPath, { executionProviders: [prov] });
      activeProvider = prov;
      break;
    } catch (_e) {
      session = null;
    }
  }
  if (!session) {
    session = await ort.InferenceSession.create(modelPath, { executionProviders: ['cpu'] });
    activeProvider = 'cpu';
  }
  return { session, activeProvider };
}

async function executeRun(session, activeProvider, req) {
  const feeds = {};
  for (const inp of req.inputs || []) {
    const raw = fs.readFileSync(inp.bin_path);
    const dtype = inp.dtype || 'float32';
    const Type = {int64: BigInt64Array, int32: Int32Array, float32: Float32Array}[dtype];
    if (!Type || raw.byteLength !== inp.shape.reduce((n, d) => n * d, 1) * Type.BYTES_PER_ELEMENT)
      throw new Error('Invalid local tensor length or dtype');
    const typed = new Type(raw.buffer, raw.byteOffset, raw.byteLength / Type.BYTES_PER_ELEMENT);
    feeds[inp.name] = new ort.Tensor(dtype, typed, inp.shape);
  }

  const results = await session.run(feeds);
  const outMeta = [];
  for (const [idx, name] of session.outputNames.entries()) {
    const tensor = results[name];
    const outPath = `${req.out_prefix}_${idx}.bin`;
    const buf = Buffer.from(tensor.data.buffer, tensor.data.byteOffset, tensor.data.byteLength);
    fs.writeFileSync(outPath, buf);
    outMeta.push({
      name,
      dtype: tensor.type,
      dims: Array.from(tensor.dims),
      bin_path: outPath,
    });
  }
  return {
    ok: true,
    provider: activeProvider,
    inputNames: session.inputNames,
    outputNames: session.outputNames,
    inputShapes: extractInputShapes(session),
    outputs: outMeta,
  };
}

async function runWorker(initPath) {
  const cfg = JSON.parse(fs.readFileSync(initPath, 'utf-8'));
  const { session, activeProvider } = await createSession(cfg.model_path, cfg.providers);
  process.stdout.write(JSON.stringify({
    ok: true,
    ready: true,
    provider: activeProvider,
    inputNames: session.inputNames,
    outputNames: session.outputNames,
    inputShapes: extractInputShapes(session),
  }) + '\n');

  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    let req;
    try {
      req = JSON.parse(trimmed);
    } catch (e) {
      process.stdout.write(JSON.stringify({ ok: false, error: String(e) }) + '\n');
      continue;
    }
    if (req.action === 'quit') {
      break;
    }
    try {
      const resp = await executeRun(session, activeProvider, req);
      process.stdout.write(JSON.stringify(resp) + '\n');
    } catch (e) {
      process.stdout.write(JSON.stringify({ ok: false, error: e && e.stack ? e.stack : String(e) }) + '\n');
    }
  }
  if (typeof session.release === 'function') {
    try { await session.release(); } catch (_e) {}
  }
}

async function runOneShot(jobPath) {
  const job = JSON.parse(fs.readFileSync(jobPath, 'utf-8'));
  const { session, activeProvider } = await createSession(job.model_path, job.providers);
  if (job.action === 'inspect') {
    fs.writeFileSync(job.result_json, JSON.stringify({
      ok: true,
      provider: activeProvider,
      inputNames: session.inputNames,
      outputNames: session.outputNames,
      inputShapes: extractInputShapes(session),
    }), 'utf-8');
    return;
  }
  const resp = await executeRun(session, activeProvider, job);
  fs.writeFileSync(job.result_json, JSON.stringify(resp), 'utf-8');
}

async function main() {
  if (process.argv[2] === '--worker') {
    if (!process.argv[3]) throw new Error('Usage: node _ort_node_bridge.mjs --worker <init.json>');
    await runWorker(process.argv[3]);
    return;
  }
  const jobPath = process.argv[2];
  if (!jobPath) throw new Error('Usage: node _ort_node_bridge.mjs <job.json>');
  await runOneShot(jobPath);
}

main().catch((err) => {
  console.error(err && err.stack ? err.stack : String(err));
  process.exit(2);
});
