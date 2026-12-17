"""Optional strictly-offline local visual classification backends for Anime MAD Editor.

Nothing in this module downloads models, calls remote APIs, or loads weights
unless explicitly enabled and approved by the user with a local model path.
"""
import json
import math
import os
from pathlib import Path

import numpy as np
from PIL import Image

# Trilingual MAD concept prompt bank prioritizing instruments, playing actions,
# hand close-ups, stage/empty shots, and common exclusions.
CONCEPT_BANK = {
    'guitar': {
        'aliases': ('guitar', 'electric guitar', 'acoustic guitar', '吉他', '电吉他', '木吉他', 'ギター', 'エレキギター'),
        'prompts': ('an anime frame showing a guitar', 'close-up of an electric or acoustic guitar in anime'),
    },
    'bass_guitar': {
        'aliases': ('bass guitar', 'electric bass', '贝斯', '电贝斯', 'ベース', 'エレキベース'),
        'prompts': ('an anime musician playing a four-string bass guitar',),
    },
    'hand_closeup': {
        'aliases': ('hand close-up', 'hands close-up', 'hand closeup', 'fingers', '手部特写', '手元特写', '手部', '手指特写', '手元', '手元クローズアップ', '手のアップ'),
        'prompts': ('an anime close-up of human hands or fingers', 'close-up framing of hands playing a musical instrument in anime'),
    },
    'playing_guitar': {
        'aliases': ('playing guitar', 'guitar performance', '弹吉他', '吉他演奏', '拨弦', 'ギター演奏', 'ギターを弾く'),
        'prompts': ('an anime character playing a guitar with fingers on strings',),
    },
    'piano': {
        'aliases': ('piano', 'keyboard', 'piano keys', '钢琴', '琴键', '键盘', 'ピアノ', '鍵盤', 'キーボード'),
        'prompts': ('an anime frame of piano keys or a musical keyboard',),
    },
    'drums': {
        'aliases': ('drums', 'drum kit', 'drummer', '架子鼓', '鼓', '打鼓', 'ドラム', 'ドラムセット'),
        'prompts': ('an anime frame of a drum kit or drummer playing drums',),
    },
    'violin': {
        'aliases': ('violin', 'cello', 'strings', '小提琴', '提琴', 'バイオリン', '弦楽器'),
        'prompts': ('an anime frame of a violin or bowed string instrument',),
    },
    'microphone': {
        'aliases': ('microphone', 'mic', 'singing', '麦克风', '话筒', '唱歌', '演唱', 'マイク', '歌唱', '歌う'),
        'prompts': ('an anime frame showing a microphone or a character singing',),
    },
    'performance': {
        'aliases': ('performance', 'band performance', 'live performance', 'playing instrument', '演奏', '演奏动作', '乐队演出', '演奏シーン', 'ライブ演奏'),
        'prompts': ('an anime band or musician performing on instruments',),
    },
    'stage': {
        'aliases': ('stage', 'concert stage', 'spotlight', '舞台', '演出舞台', '聚光灯', 'ステージ', '舞台照明'),
        'prompts': ('an anime concert or school stage with stage lighting',),
    },
    'empty_stage': {
        'aliases': ('empty stage', 'quiet stage', 'stage scenery', '舞台空镜', '空舞台', '安静的舞台空镜', '無人のステージ', '静かなステージ'),
        'prompts': ('an empty anime concert stage with no people on it', 'a quiet unoccupied stage scene in anime'),
    },
    'empty_shot': {
        'aliases': ('empty shot', 'scenery', 'establishing shot', 'empty room', '空镜', '风景空镜', '场景空镜', '情景カット', '風景カット', '無人の風景'),
        'prompts': ('a quiet anime scenery or empty room shot with no characters',),
    },
    'sun': {
        'aliases': ('sun', 'sunlight', 'solar flare', '太阳', '烈日', '日光', '太陽', '朝日', '夕日'),
        'prompts': ('a bright sun disc in the sky in anime', 'strong sunlight and solar glare in anime'),
    },
    'sky': {
        'aliases': ('sky', 'clouds', '天空', '云', '空', '青空'),
        'prompts': ('an anime sky with clouds',),
    },
    'closeup': {
        'aliases': ('close-up', 'closeup', 'face close-up', '特写', '面部特写', 'クローズアップ', 'アップ'),
        'prompts': ('a tight close-up shot in anime',),
    },
}

DEFAULT_CONCEPTS = ('guitar', 'hand_closeup', 'playing_guitar', 'piano', 'drums', 'microphone', 'performance', 'stage', 'empty_stage', 'empty_shot')

NEUTRAL_PROMPTS = (
    'an ordinary anime video frame',
    'a generic animated scene background',
    'a neutral everyday frame from an anime film',
)

BACKEND_CREDITS = {
    'transformers': {
        'name': 'Hugging Face Transformers + PyTorch',
        'authors': 'Hugging Face Inc. & PyTorch contributors',
        'source': 'https://github.com/huggingface/transformers',
        'license': 'Apache-2.0 (transformers), BSD-3-Clause (torch)',
        'install': 'python -m pip install -r requirements-vision.txt  (or: pip install transformers torch)',
    },
    'open_clip': {
        'name': 'OpenCLIP',
        'authors': 'ML Foundations / OpenCLIP contributors',
        'source': 'https://github.com/mlfoundations/open_clip',
        'license': 'MIT',
        'install': 'python -m pip install open-clip-torch torch',
    },
    'onnx_clip': {
        'name': 'ONNX Runtime',
        'authors': 'Microsoft / ONNX Runtime contributors',
        'source': 'https://github.com/microsoft/onnxruntime',
        'license': 'MIT',
        'install': 'python -m pip install onnxruntime',
    },
    'mock': {
        'name': 'Deterministic local mock backend (testing only)',
        'authors': 'Anime MAD Editor contributors',
        'source': 'local test fixture',
        'license': 'MIT',
        'install': 'built-in (test use only; not a real visual model)',
    },
}

_ALIAS_TO_KEY = {}
for _k, _entry in CONCEPT_BANK.items():
    _ALIAS_TO_KEY[_k] = _k
    for _al in _entry['aliases']:
        _ALIAS_TO_KEY[_al.strip().lower()] = _k


def alias_index():
    """A read-only snapshot for matching the same trilingual terms in the report."""
    return dict(_ALIAS_TO_KEY)


def _embedding_tensor(value):
    """Handle both a projected tensor and a pooled model output."""
    if callable(getattr(value, 'norm', None)):
        return value
    for key in ('pooler_output', 'image_embeds', 'text_embeds'):
        tensor = getattr(value, key, None)
        if tensor is not None and getattr(tensor, 'ndim', 0) == 2:
            return tensor
    raise ValueError('Local encoder did not return a pooled embedding')


def canonical_key(term):
    t = (term or '').strip().lower()
    return _ALIAS_TO_KEY.get(t, t)


def expand_aliases(term):
    """Return normalized exact term plus known trilingual dictionary equivalents."""
    t = (term or '').strip().lower()
    if not t:
        return set()
    key = _ALIAS_TO_KEY.get(t)
    if key and key in CONCEPT_BANK:
        return {t, key} | {a.strip().lower() for a in CONCEPT_BANK[key]['aliases']}
    return {t}


def prompts_for_label(label):
    key = _ALIAS_TO_KEY.get(label.strip().lower())
    if key and key in CONCEPT_BANK:
        return list(CONCEPT_BANK[key]['prompts'])
    clean = label.strip()
    return [f'an anime frame showing {clean}', clean]


def _sigmoid(x):
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, float(x)))))


def _status(enabled, state, backend, message, model=None, score_definition=None, is_real_model=True):
    info = {
        'enabled': enabled,
        'state': state,
        'backend': backend,
        'model': model,
        'is_real_model': is_real_model,
        'message': message,
        'score_definition': score_definition or (
            'Calibrated 0..1 prompt-vs-neutral similarity score. Visual similarity is a candidate cue only, not confirmed character identity, plot, or emotion.'
        ),
    }
    if backend in BACKEND_CREDITS:
        info['dependency'] = BACKEND_CREDITS[backend]
    return info


class _TransformersBackend:
    """Offline Hugging Face Transformers CLIP / SigLIP / Chinese-CLIP local directory backend."""

    def __init__(self, model_path, device='cpu'):
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        import torch
        from transformers import AutoModel, AutoProcessor
        self.torch = torch
        self.device = device
        self.model_path = Path(model_path)
        self.processor = AutoProcessor.from_pretrained(str(self.model_path), local_files_only=True)
        self.model = AutoModel.from_pretrained(str(self.model_path), local_files_only=True)
        self.model.to(device)
        self.model.eval()
        self.model_name = self.model_path.name
        self.is_siglip = 'siglip' in type(self.model).__name__.lower()
        self._text_cache = {}

    def _encode_texts(self, texts):
        key = tuple(texts)
        if key in self._text_cache:
            return self._text_cache[key]
        inputs = self.processor(text=list(texts), return_tensors='pt', padding='max_length' if self.is_siglip else True, truncation=True)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self.torch.no_grad():
            feats = _embedding_tensor(self.model.get_text_features(**inputs))
            feats = feats / feats.norm(dim=-1, keepdim=True).clamp(min=1e-8)
            arr = feats.detach().cpu().numpy().astype('float32')
        self._text_cache[key] = arr
        return arr

    def score_frames(self, images, labels):
        if not images or not labels:
            return []
        inputs = self.processor(images=list(images), return_tensors='pt')
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self.torch.no_grad():
            img_feats = _embedding_tensor(self.model.get_image_features(**inputs))
            img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True).clamp(min=1e-8)
            img_arr = img_feats.detach().cpu().numpy().astype('float32')

        neutral_emb = self._encode_texts(NEUTRAL_PROMPTS)
        neutral_sims = (img_arr @ neutral_emb.T).mean(axis=1)

        label_embs = []
        for lbl in labels:
            p_emb = self._encode_texts(prompts_for_label(lbl))
            mean_e = p_emb.mean(axis=0)
            norm = float(np.linalg.norm(mean_e))
            label_embs.append(mean_e / max(norm, 1e-8))
        label_mat = np.stack(label_embs, axis=0)
        raw_sims = img_arr @ label_mat.T  # shape (N_img, N_lbl)

        # Calibrate cosine margin relative to neutral anime prompts into [0, 1].
        scale = 18.0 if not self.is_siglip else 14.0
        out = []
        for i in range(len(images)):
            row = {}
            base = float(neutral_sims[i])
            for j, lbl in enumerate(labels):
                margin = float(raw_sims[i, j]) - base
                row[lbl] = round(_sigmoid(scale * margin), 4)
            out.append(row)
        return out


class _OpenClipBackend:
    """Offline OpenCLIP local checkpoint backend (no remote tag downloads)."""

    def __init__(self, model_path, arch='ViT-B-32', device='cpu'):
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        if not Path(model_path).is_file() or not arch or any(x in arch for x in (':', '/', chr(92))):
            raise ValueError('Use a local checkpoint file and a built-in architecture')
        import open_clip
        import torch
        self.torch = torch
        self.device = device
        self.model_path = Path(model_path)
        self.arch = arch
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            arch, pretrained=str(self.model_path.resolve()), device=device
        )
        self.tokenizer = open_clip.get_tokenizer(arch)
        self.model.eval()
        self.model_name = f'{arch}:{self.model_path.name}'
        self._text_cache = {}

    def _encode_texts(self, texts):
        key = tuple(texts)
        if key in self._text_cache:
            return self._text_cache[key]
        tokens = self.tokenizer(list(texts)).to(self.device)
        with self.torch.no_grad():
            feats = self.model.encode_text(tokens)
            feats = feats / feats.norm(dim=-1, keepdim=True).clamp(min=1e-8)
            arr = feats.detach().cpu().numpy().astype('float32')
        self._text_cache[key] = arr
        return arr

    def score_frames(self, images, labels):
        if not images or not labels:
            return []
        batch = self.torch.stack([self.preprocess(im.convert('RGB')) for im in images]).to(self.device)
        with self.torch.no_grad():
            img_feats = self.model.encode_image(batch)
            img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True).clamp(min=1e-8)
            img_arr = img_feats.detach().cpu().numpy().astype('float32')

        neutral_emb = self._encode_texts(NEUTRAL_PROMPTS)
        neutral_sims = (img_arr @ neutral_emb.T).mean(axis=1)

        label_embs = []
        for lbl in labels:
            p_emb = self._encode_texts(prompts_for_label(lbl))
            mean_e = p_emb.mean(axis=0)
            label_embs.append(mean_e / max(float(np.linalg.norm(mean_e)), 1e-8))
        label_mat = np.stack(label_embs, axis=0)
        raw_sims = img_arr @ label_mat.T

        out = []
        for i in range(len(images)):
            row = {}
            base = float(neutral_sims[i])
            for j, lbl in enumerate(labels):
                row[lbl] = round(_sigmoid(18.0 * (float(raw_sims[i, j]) - base)), 4)
            out.append(row)
        return out


class _OnnxClipBackend:
    """Lightweight offline ONNX Runtime visual encoder backend (Python ORT OR Node DirectML/CPU bridge).

    Expects a local directory containing:
      - visual.onnx (input: float32 NCHW [B, 3, H, W], output: float32 [B, D])
      - label_embeddings.npz (maps label or canonical key -> float32 [D], optional _neutral [K, D])
      - optional config.json ({image_size: 224, mean: [...], std: [...], logit_scale: 18.0})
    """

    def __init__(self, model_dir):
        import ort_bridge

        self.model_dir = Path(model_dir)
        vis_path = self.model_dir / 'visual.onnx'
        emb_path = self.model_dir / 'label_embeddings.npz'
        cfg_path = self.model_dir / 'config.json'
        if not vis_path.is_file() or not emb_path.is_file():
            raise FileNotFoundError(
                'onnx_clip directory requires local visual.onnx and label_embeddings.npz'
            )
        cfg = json.loads(cfg_path.read_text(encoding='utf-8')) if cfg_path.is_file() else {}
        self.image_size = int(cfg.get('image_size', 224))
        self.mean = np.asarray(cfg.get('mean', [0.48145466, 0.4578275, 0.40821073]), dtype='float32')
        self.std = np.asarray(cfg.get('std', [0.26862954, 0.26130258, 0.27577711]), dtype='float32')
        self.logit_scale = float(cfg.get('logit_scale', 18.0))
        if not (1 <= self.image_size <= 4096 and self.mean.shape == (3,) and self.std.shape == (3,)
                and np.all(np.isfinite(self.mean)) and np.all(np.isfinite(self.std))
                and np.all(self.std > 0) and math.isfinite(self.logit_scale) and self.logit_scale > 0):
            raise ValueError('Invalid image preprocessing configuration')
        self.session = ort_bridge.UnifiedOnnxSession(vis_path, prefer_gpu=True)
        if len(self.session.input_names) != 1:
            self.session.close()
            raise ValueError("Visual encoder requires one NCHW image input")
        self.input_name = self.session.input_names[0]
        shape = self.session.input_shapes.get(self.input_name) or []
        if shape and (len(shape) != 4 or any(d > 0 and d != e for d, e in zip(
                shape[1:], (3, self.image_size, self.image_size)))):
            self.session.close()
            raise ValueError("Encoder input does not match RGB image_size")
        self.batch_size = shape[0] if shape else 1
        self.model_name = self.model_dir.name

        self.embeddings = {}
        with np.load(str(emb_path), allow_pickle=False) as raw_npz:
            for k in raw_npz.files:
                v = np.asarray(raw_npz[k], dtype='float32')
                if v.ndim not in (1, 2) or not v.size or not np.isfinite(v).all():
                    raise ValueError('Invalid label vector')
                norms = np.linalg.norm(v, axis=-1, keepdims=True)
                if np.any(norms < 1e-8):
                    raise ValueError('Zero label vector')
                self.embeddings[k.strip().lower()] = v / norms
        self.neutral = self.embeddings.get('_neutral')

    def _preprocess(self, images):
        arrs = []
        for im in images:
            res = im.convert('RGB').resize((self.image_size, self.image_size), Image.Resampling.BILINEAR)
            x = (np.asarray(res, dtype='float32') / 255.0 - self.mean) / self.std
            arrs.append(np.transpose(x, (2, 0, 1)))
        return np.stack(arrs, axis=0)

    def _lookup_embedding(self, label):
        candidates = [label.strip().lower(), canonical_key(label), *sorted(expand_aliases(label))]
        for cand in dict.fromkeys(candidates):
            if cand in self.embeddings:
                vec = self.embeddings[cand]
                if vec.ndim == 1:
                    return vec
                avg = vec.mean(axis=0)
                return avg / max(float(np.linalg.norm(avg)), 1e-8)
        return None

    def score_frames(self, images, labels):
        if not images or not labels:
            return []
        batch = self._preprocess(images)
        # Many exported vision models accept only one image per call.
        size = self.batch_size if isinstance(self.batch_size, int) and self.batch_size > 0 else len(batch)
        chunks = []
        for lo in range(0, len(batch), size):
            group = batch[lo:lo + size]
            count = len(group)
            if count < size:
                group = np.concatenate([group, np.repeat(group[-1:], size - count, axis=0)])
            block = np.asarray(self.session.run({self.input_name: group})[0], dtype='float32')
            if block.ndim != 2 or block.shape[0] != size or not np.isfinite(block).all():
                raise ValueError('Expected one finite embedding per input image')
            chunks.append(block[:count])
        feats = np.concatenate(chunks, axis=0)
        norms = np.linalg.norm(feats, axis=-1, keepdims=True)
        if np.any(norms < 1e-8) or not np.isfinite(norms).all():
            raise ValueError('Invalid visual embedding norm')
        feats = feats / norms

        if self.neutral is not None:
            n_mat = self.neutral if self.neutral.ndim > 1 else self.neutral[None, :]
            neutral_sims = (feats @ n_mat.T).mean(axis=1)
        else:
            neutral_sims = np.zeros(len(images), dtype='float32')

        out = []
        for i in range(len(images)):
            row = {}
            base = float(neutral_sims[i])
            for lbl in labels:
                vec = self._lookup_embedding(lbl)
                if vec is None:
                    continue
                sim = float(np.dot(feats[i], vec))
                row[lbl] = round(_sigmoid(self.logit_scale * (sim - base)), 4)
            out.append(row)
        return out


class _MockBackend:
    """Deterministic local rule-driven backend strictly for offline interface tests."""

    def __init__(self, spec_path):
        self.spec_path = Path(spec_path)
        self.spec = json.loads(self.spec_path.read_text(encoding='utf-8'))
        self.model_name = self.spec_path.name

    def score_frames(self, images, labels, frame_times=None):
        rules = self.spec.get('rules', [])
        out = []
        for idx, im in enumerate(images):
            arr = np.asarray(im.convert('RGB').resize((16, 9)), dtype='float32')
            mean_rgb = arr.mean(axis=(0, 1))
            t_val = frame_times[idx] if frame_times and idx < len(frame_times) else None
            row = {}
            for rule in rules:
                matched = True
                if 'start' in rule and 'end' in rule:
                    if t_val is None or not (rule['start'] - 1e-6 <= t_val < rule['end']):
                        matched = False
                if matched and 'rgb' in rule:
                    target = np.asarray(rule['rgb'], dtype='float32')
                    tol = float(rule.get('tolerance', 40.0))
                    if float(np.abs(mean_rgb - target).mean()) > tol:
                        matched = False
                if matched:
                    for lbl, score in rule.get('scores', {}).items():
                        row[lbl] = max(row.get(lbl, 0.0), round(float(score), 4))
            # Filter to requested labels (or alias matches) while preserving requested label wording.
            filtered = {}
            for req in labels:
                req_aliases = expand_aliases(req)
                best = None
                for k, v in row.items():
                    if k.strip().lower() in req_aliases or canonical_key(k) == canonical_key(req):
                        best = v if best is None else max(best, v)
                if best is not None:
                    filtered[req] = best
            out.append(filtered)
        return out


def load_backend(backend_name, model_path, arch='ViT-B-32', device='cpu'):
    """Load an explicitly approved local visual backend without any network access.

    Returns (backend_instance_or_None, status_dict).
    """
    name = (backend_name or 'none').strip().lower()
    if name == 'none':
        return None, _status(
            False, 'disabled', 'none',
            'Visual classification not enabled (offline base mode).',
            is_real_model=False,
        )

    if not model_path:
        return None, _status(
            False, 'missing_weights', name,
            f'Local model path (--vision-model) is required for {name}. No silent download was attempted; keeping offline base shot features.',
            is_real_model=(name != 'mock'),
        )

    p = Path(model_path).expanduser()

    def scrub(exc):
        # Arbitrary model loader exceptions can include absolute paths or settings.
        return type(exc).__name__

    if not p.exists():
        return None, _status(
            False, 'missing_weights', name,
            f'Local model path not found for {name} ({p.name}). No silent download was attempted; keeping offline base shot features.',
            model=p.name,
            is_real_model=(name != 'mock'),
        )

    if name == 'mock':
        try:
            b = _MockBackend(p)
            return b, _status(
                True, 'ready', 'mock',
                'Deterministic mock visual backend active (testing only; not a real visual model).',
                model=b.model_name,
                score_definition='Synthetic fixture score in [0, 1] for offline interface verification only.',
                is_real_model=False,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            return None, _status(
                False, 'missing_weights', 'mock',
                f'Invalid mock specification file: {scrub(exc)}',
                model=p.name,
                is_real_model=False,
            )

    if name == 'transformers':
        if not p.is_dir():
            return None, _status(
                False, 'missing_weights', 'transformers',
                'transformers backend requires a local downloaded model directory (--vision-model DIR). No network download attempted.',
                model=p.name,
            )
        try:
            b = _TransformersBackend(p, device=device)
            return b, _status(
                True, 'ready', 'transformers',
                f'Local offline Transformers visual model ready ({b.model_name}).',
                model=b.model_name,
                score_definition='0..1 sigmoid-calibrated cosine similarity margin vs neutral anime prompts (transformers local CLIP/SigLIP). Candidate cue only, not confirmed identity or emotion.',
            )
        except ImportError as exc:
            return None, _status(
                False, 'missing_dependency', 'transformers',
                f'Optional dependency missing ({scrub(exc)}). Install transformers and torch separately; keeping offline base shot analysis.',
                model=p.name,
            )
        except Exception as exc:
            return None, _status(
                False, 'missing_weights', 'transformers',
                f'Could not load local Transformers weights offline ({scrub(exc)}). No download attempted; keeping offline base shot analysis.',
                model=p.name,
            )

    if name == 'open_clip':
        try:
            b = _OpenClipBackend(p, arch=arch or 'ViT-B-32', device=device)
            return b, _status(
                True, 'ready', 'open_clip',
                f'Local offline OpenCLIP model ready ({b.model_name}).',
                model=b.model_name,
                score_definition='0..1 sigmoid-calibrated cosine similarity margin vs neutral anime prompts (OpenCLIP local checkpoint). Candidate cue only, not confirmed identity or emotion.',
            )
        except ImportError as exc:
            return None, _status(
                False, 'missing_dependency', 'open_clip',
                f'Optional dependency missing ({scrub(exc)}). Install open-clip-torch and torch separately; keeping offline base shot analysis.',
                model=p.name,
            )
        except Exception as exc:
            return None, _status(
                False, 'missing_weights', 'open_clip',
                f'Could not load local OpenCLIP checkpoint offline ({scrub(exc)}). No download attempted; keeping offline base shot analysis.',
                model=p.name,
            )

    if name == 'onnx_clip':
        if not p.is_dir():
            return None, _status(
                False, 'missing_weights', 'onnx_clip',
                'onnx_clip backend requires a local directory containing visual.onnx and label_embeddings.npz. No download attempted.',
                model=p.name,
            )
        try:
            b = _OnnxClipBackend(p)
            return b, _status(
                True, 'ready', 'onnx_clip',
                f'Local offline ONNX Runtime visual encoder ready ({b.model_name}).',
                model=b.model_name,
                score_definition='0..1 sigmoid-calibrated cosine similarity margin vs neutral embeddings (ONNX Runtime local encoder). Candidate cue only, not confirmed identity or emotion.',
            )
        except ImportError as exc:
            return None, _status(
                False, 'missing_dependency', 'onnx_clip',
                f'Optional dependency missing ({scrub(exc)}). Install onnxruntime separately; keeping offline base shot analysis.',
                model=p.name,
            )
        except Exception as exc:
            return None, _status(
                False, 'missing_weights', 'onnx_clip',
                f'Could not load local ONNX visual model offline ({scrub(exc)}). No download attempted; keeping offline base shot analysis.',
                model=p.name,
            )

    return None, _status(
        False, 'disabled', name,
        f'Unknown visual backend: {name}. Keeping offline base shot analysis.',
        is_real_model=False,
    )
