"""Unified Offline ONNX Runtime Execution Bridge (Python `onnxruntime` OR persistent `onnxruntime-node` DirectML/CPU).

Allows Anime MAD Editor v1.6.0 to execute real `.onnx` models (both CLIP visual models and NeuFlow v2 /
RAFT / SEA-RAFT / GMFlow / UniMatch optical flow models) offline on EVERY machine with ZERO hardcoded user paths:
  1. Python `onnxruntime` (CUDAExecutionProvider / DmlExecutionProvider / CoreMLExecutionProvider / CPUExecutionProvider)
     when installed in the active Python environment;
  2. Automatic persistent IPC fallback to locally installed Node.js + `onnxruntime-node` (`dml` DirectML GPU / `cpu`),
     loading the model ONCE into GPU VRAM and serving repeated frame inferences in milliseconds!
Zero network downloads, strictly local `.onnx` files only.
"""
import atexit
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import threading
import queue
import numpy as np


_CACHED_NPM_GLOBAL_ROOT: str | None = None
_NPM_PROBED = False


def find_node_exe() -> str | None:
    """Locate local `node` executable cleanly via env override, PATH, or standard OS install directories."""
    env_node = os.environ.get("MAD_NODE_BIN")
    if env_node and Path(env_node).is_file():
        return env_node
    exe = shutil.which("node")
    if exe:
        return exe
    std_cands = (
        [
            Path(os.environ[k]) / "nodejs" / "node.exe"
            for k in ("ProgramFiles", "ProgramFiles(x86)") if os.environ.get(k)
        ]
        if os.name == "nt"
        else [
            Path("/usr/local/bin/node"),
            Path("/opt/homebrew/bin/node"),
            Path("/usr/bin/node"),
        ]
    )
    for cand in std_cands:
        if cand.is_file():
            return str(cand)
    return None


def _discover_npm_global_root(node_exe: str | None) -> list[str]:
    """Auto-discover global `node_modules` directories portably across Windows/Linux/macOS."""
    global _CACHED_NPM_GLOBAL_ROOT, _NPM_PROBED
    dirs: list[str] = []

    env_mod = os.environ.get("MAD_ORT_NODE_PATH")
    if env_mod and Path(env_mod).is_dir():
        dirs.append(env_mod)

    if node_exe:
        ndir = Path(node_exe).resolve().parent
        for rel in (
            ndir / "npm-global" / "node_modules",
            ndir / "node_modules",
            ndir.parent / "lib" / "node_modules",
        ):
            if rel.is_dir():
                dirs.append(str(rel))

    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            p = Path(appdata) / "npm" / "node_modules"
            if p.is_dir():
                dirs.append(str(p))
    else:
        for p in (Path("/usr/local/lib/node_modules"), Path("/opt/homebrew/lib/node_modules"), Path("/usr/lib/node_modules")):
            if p.is_dir():
                dirs.append(str(p))

    if not _NPM_PROBED:
        _NPM_PROBED = True
        npm_cmd = shutil.which("npm.cmd") if os.name == "nt" else shutil.which("npm")
        if not npm_cmd and node_exe:
            cand = Path(node_exe).resolve().parent / ("npm.cmd" if os.name == "nt" else "npm")
            if cand.is_file():
                npm_cmd = str(cand)
        if npm_cmd:
            try:
                out = sp.check_output([npm_cmd, "root", "-g"], stderr=sp.DEVNULL, timeout=4).decode("utf-8", "replace").strip()
                if out and Path(out).is_dir():
                    _CACHED_NPM_GLOBAL_ROOT = out
            except (OSError, sp.SubprocessError):
                pass
    if _CACHED_NPM_GLOBAL_ROOT:
        dirs.append(_CACHED_NPM_GLOBAL_ROOT)

    # Deduplicate preserving order
    seen = set()
    uniq = []
    for d in dirs:
        norm = str(Path(d).resolve())
        if norm not in seen:
            seen.add(norm)
            uniq.append(norm)
    return uniq


def _node_ort_env(node_exe: str | None = None) -> dict[str, str]:
    env = os.environ.copy()
    cur = env.get("NODE_PATH", "")
    parts = [p for p in cur.split(os.pathsep) if p]
    for em in _discover_npm_global_root(node_exe):
        if em not in parts:
            parts.append(em)
    if parts:
        env["NODE_PATH"] = os.pathsep.join(parts)
    return env


def probe_onnx_runtime() -> dict:
    """Detect the strongest locally installed ONNX Runtime backend (Python ORT or Node DirectML ORT)."""
    try:
        import onnxruntime as ort
        return {
            "available": True,
            "runtime": "python_onnxruntime",
            "version": getattr(ort, "__version__", "unknown"),
            "providers": list(ort.get_available_providers()),
        }
    except ImportError:
        pass

    node = find_node_exe()
    if node:
        env = _node_ort_env(node)
        try:
            r = sp.run(
                [node, "-e", "const o=require('onnxruntime-node');console.log('OK'+JSON.stringify(o.listSupportedBackends?.().map(x=>x.name)||[]))"],
                env=env, capture_output=True, text=True, timeout=20,
            )
            if r.returncode == 0 and "OK" in r.stdout:
                provs = json.loads(r.stdout.split("OK")[-1].strip()) or ["cpu"]
                return {
                    "available": True,
                    "runtime": "node_onnxruntime",
                    "node_exe": node,
                    "providers": provs,
                }
        except (OSError, ValueError, sp.SubprocessError):
            pass

    return {"available": False, "runtime": "none", "providers": []}


class UnifiedOnnxSession:
    """Drop-in offline ONNX session backed by Python `onnxruntime` or persistent `onnxruntime-node` worker."""

    def __init__(self, model_path: Path, prefer_gpu: bool = True):
        self.model_path = Path(model_path).resolve()
        if not self.model_path.is_file():
            raise FileNotFoundError(f"ONNX model not found: {self.model_path}")
        self.prefer_gpu = prefer_gpu
        self.backend = "none"
        self.active_provider = "cpu"
        self.input_names: list[str] = []
        self.output_names: list[str] = []
        self.input_shapes: dict[str, list[int]] = {}
        self._py_sess = None
        self._node_exe: str | None = None
        self._node_proc: sp.Popen | None = None
        self._work_dir: tempfile.TemporaryDirectory | None = None
        self._call_seq = 0
        self._io_lock = threading.Lock()
        self._responses = queue.Queue()
        self._bridge_script = Path(__file__).resolve().with_name("_ort_node_bridge.mjs")

        try:
            import onnxruntime as ort
            avail = set(ort.get_available_providers())
            provs = []
            if prefer_gpu:
                for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider"):
                    if p in avail:
                        provs.append(p)
            provs.append("CPUExecutionProvider")
            self._py_sess = ort.InferenceSession(str(self.model_path), providers=provs)
            self.backend = "python_onnxruntime"
            self.active_provider = self._py_sess.get_providers()[0]
            self.input_names = [i.name for i in self._py_sess.get_inputs()]
            self.output_names = [o.name for o in self._py_sess.get_outputs()]
            for inp in self._py_sess.get_inputs():
                self.input_shapes[inp.name] = [int(d) if isinstance(d, int) and d > 0 else -1 for d in inp.shape]
            return
        except ImportError:
            pass

        node = find_node_exe()
        if not node:
            raise RuntimeError("Neither Python `onnxruntime` nor Node.js `onnxruntime-node` is installed.")
        self._node_exe = node
        self.backend = "node_onnxruntime"
        try:
            self._start_node_worker()
        except Exception:
            self.close()
            raise
        atexit.register(self.close)

    def _start_node_worker(self):
        assert self._node_exe is not None
        self._work_dir = tempfile.TemporaryDirectory(prefix="mad_ort_")
        init_path = Path(self._work_dir.name) / "init.json"
        if self.prefer_gpu:
            provs = ["dml", "cpu"] if os.name == "nt" else ["cuda", "coreml", "cpu"]
        else:
            provs = ["cpu"]
        init_path.write_text(json.dumps({"model_path": str(self.model_path), "providers": provs}), encoding="utf-8")

        self._node_proc = sp.Popen(
            [self._node_exe, str(self._bridge_script), "--worker", str(init_path)],
            stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL,
            env=_node_ort_env(self._node_exe),
            text=True, encoding="utf-8", errors="replace",
        )
        assert self._node_proc.stdout is not None
        def receive(stream, responses):
            try:
                for line in stream:
                    responses.put(line)
            finally:
                responses.put("")
        threading.Thread(target=receive, args=(self._node_proc.stdout, self._responses), daemon=True).start()
        line = self._receive()
        meta = json.loads(line)
        if not meta.get("ok"):
            self.close()
            raise RuntimeError(f"onnxruntime-node init error: {meta}")
        self.active_provider = meta.get("provider", "cpu")
        self.input_names = list(meta.get("inputNames") or [])
        self.output_names = list(meta.get("outputNames") or [])
        self.input_shapes = dict(meta.get("inputShapes") or {})

    def run(self, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
        with self._io_lock:
            return self._run(feeds)

    def _receive(self):
        try:
            line = self._responses.get(timeout=120)
        except queue.Empty as exc:
            self.close()
            raise TimeoutError("Local ONNX worker timed out") from exc
        if not line:
            raise RuntimeError("Local ONNX worker exited unexpectedly")
        return line

    def _run(self, feeds):
        if self._py_sess is not None:
            return [np.asarray(x) for x in self._py_sess.run(None, feeds)]

        if self._node_proc is None or self._node_proc.poll() is not None:
            self._start_node_worker()
        assert self._node_proc is not None and self._node_proc.stdin is not None and self._node_proc.stdout is not None
        assert self._work_dir is not None

        self._call_seq += 1
        td_p = Path(self._work_dir.name)
        inp_specs = []
        created_files: list[Path] = []
        try:
            for idx, (name, arr) in enumerate(feeds.items()):
                c_arr = np.ascontiguousarray(arr)
                if c_arr.dtype == np.int64:
                    dt = "int64"
                elif c_arr.dtype == np.int32:
                    dt = "int32"
                else:
                    c_arr = c_arr.astype(np.float32)
                    dt = "float32"
                bp = td_p / f"in_{self._call_seq}_{idx}.bin"
                bp.write_bytes(c_arr.tobytes())
                created_files.append(bp)
                inp_specs.append({"name": name, "dtype": dt, "shape": list(c_arr.shape), "bin_path": str(bp)})

            req = {
                "action": "run",
                "inputs": inp_specs,
                "out_prefix": str(td_p / f"out_{self._call_seq}"),
            }
            self._node_proc.stdin.write(json.dumps(req) + "\n")
            self._node_proc.stdin.flush()
            resp_line = self._receive()
            meta = json.loads(resp_line)
            if not meta.get("ok"):
                raise RuntimeError(f"onnxruntime-node inference error: {meta.get('error')}")
            loaded = []
            for om in meta.get("outputs") or []:
                op = Path(om["bin_path"])
                created_files.append(op)
                raw = op.read_bytes()
                kind = om["dtype"]
                if kind not in {"int64", "int32", "float32", "float16", "float64", "bool", "uint8", "int8"}:
                    raise ValueError(f"Unsupported ONNX output dtype: {kind}")
                np_dt = np.dtype(kind)
                loaded.append(np.frombuffer(raw, dtype=np_dt).reshape(om["dims"]).copy())
            return loaded
        finally:
            for fp in created_files:
                fp.unlink(missing_ok=True)

    def close(self):
        atexit.unregister(self.close)
        if self._node_proc is not None:
            try:
                if self._node_proc.stdin and not self._node_proc.stdin.closed:
                    self._node_proc.stdin.write('{"action":"quit"}\n')
                    self._node_proc.stdin.flush()
                    self._node_proc.stdin.close()
                self._node_proc.wait(timeout=2.0)
            except Exception:
                try:
                    self._node_proc.kill()
                except Exception:
                    pass
            finally:
                for strm in (self._node_proc.stdin, self._node_proc.stdout, self._node_proc.stderr):
                    if strm is not None:
                        try:
                            strm.close()
                        except Exception:
                            pass
            self._node_proc = None
        if self._work_dir is not None:
            try:
                self._work_dir.cleanup()
            except Exception:
                pass
            self._work_dir = None
