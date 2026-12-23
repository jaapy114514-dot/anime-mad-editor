"""Sample authorized local video intervals, detect cuts, index visual properties,
run optional strictly-offline visual classification, and perform combinatorial retrieval."""
import csv
from collections import deque
import math
import subprocess

import numpy as np
from PIL import Image

import vision

TAG_ALIASES = {
    'still': ('still', 'static', '静态', '静止', '静か'),
    'gentle': ('gentle', '轻微运动', '小さな動き'),
    'dynamic': ('dynamic', '运动明显', '大きな動き'),
    'dark': ('dark', '偏暗', '暗め'),
    'bright': ('bright', '明亮', '明るめ'),
    'midtone': ('midtone', '中间调', '中間調'),
    'warm': ('warm', '暖色'),
    'cool': ('cool', '冷色', '寒色'),
    'neutral': ('neutral', '中性', '中間色'),
    'muted': ('muted', '低饱和', '低彩度'),
    'soft': ('soft', 'moderate', '中饱和', '中彩度'),
    'vivid': ('vivid', '高饱和', '高彩度'),
    'detailed': ('detailed', '细节密集', '細部多め'),
    'simple': ('simple', '简洁', '簡潔'),
    'short': ('short', '短镜头', '短い'),
    'medium': ('medium', '中镜头', '中程度'),
    'long': ('long', '长镜头', '長い'),
}

_TERM_TO_TAG = {}
for _tag, _words in TAG_ALIASES.items():
    for _w in _words:
        _TERM_TO_TAG[_w.strip().lower()] = _tag


def read_labels(p):
    if not p:
        return []
    with p.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if not {'start', 'end', 'label'} <= set(reader.fieldnames or ()):
            raise ValueError('Labels CSV requires start,end,label')
        rows = []
        for row in reader:
            lo, hi = float(row.get('start') or 'nan'), float(row.get('end') or 'nan')
            name = (row.get('label') or '').strip()
            if not (0 <= lo < hi and math.isfinite(hi) and name):
                raise ValueError(f'Invalid tag at CSV line {reader.line_num}')
            rows.append((lo, hi, name))
    return rows


def _review_text(text):
    text = (text or '').strip()
    if text.startswith("'") and text[1:].lstrip().startswith(('=', '+', '-', '@')):
        return text[1:]
    return text


def _split_pipe(text):
    if not text:
        return []
    return [part.strip().replace('%7C', '|').replace('%25', '%')
            for part in _review_text(text).split('|') if part.strip()]


def read_review(p):
    """Read human review override CSV (exported by report.html or edited manually)."""
    if not p:
        return []
    with p.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        cols = set(reader.fieldnames or ())
        if not {'start', 'end'} <= cols:
            raise ValueError('Review CSV requires start,end columns')
        rows = []
        for row in reader:
            lo = float(row.get('start') or 'nan')
            hi = float(row.get('end') or 'nan')
            if not (0 <= lo < hi and math.isfinite(hi)):
                raise ValueError(f'Invalid review interval at CSV line {reader.line_num}')
            decision = (row.get('decision') or '').strip().lower()
            if decision not in ('', 'keep', 'exclude', 'review'):
                raise ValueError(f'Invalid review decision "{decision}" at CSV line {reader.line_num}')
            confirmed = _split_pipe(row.get('confirmed_labels'))
            rejected = _split_pipe(row.get('rejected_labels'))
            # Support concise start,end,label,decision rows as well.
            single_lbl = (row.get('label') or '').strip()
            if single_lbl:
                if decision == 'exclude':
                    rejected.append(single_lbl)
                else:
                    confirmed.append(single_lbl)
            note = _review_text(row.get('note'))
            rows.append({
                'start': lo,
                'end': hi,
                'decision': decision,
                'confirmed_labels': list(dict.fromkeys(confirmed)),
                'rejected_labels': list(dict.fromkeys(rejected)),
                'note': note,
            })
    return rows


def compute_allowed_ranges(start, end, excluded_ranges):
    """Subtract omitted intervals before selecting frames for analysis."""
    if not excluded_ranges:
        return [(start, end)]
    # Sort and merge excluded intervals.
    merged = []
    for lo, hi in sorted(excluded_ranges):
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    allowed = []
    cur = start
    for lo, hi in merged:
        if hi <= cur:
            continue
        if end is not None and lo >= end:
            break
        if lo > cur:
            seg_hi = min(lo, end) if end is not None else lo
            if seg_hi > cur + 1e-7:
                allowed.append((cur, seg_hi))
        cur = max(cur, hi)
        if end is not None and cur >= end - 1e-7:
            break
    if end is None:
        allowed.append((cur, None))
    elif cur < end - 1e-7:
        allowed.append((cur, end))
    if not allowed:
        raise ValueError('All requested video ranges were excluded by --exclude-range. Nothing to decode.')
    return allowed


def range_ffmpeg_cmd(base_cmd, seg_start, seg_end):
    """Limit both input and output duration. Inter-frame codecs can require seek preroll."""
    out = []
    i = 0
    while i < len(base_cmd):
        tok = base_cmd[i]
        if tok == '-ss' and i + 1 < len(base_cmd):
            out.extend(['-ss', str(seg_start)])
            i += 2
            continue
        if tok == '-t' and i + 1 < len(base_cmd):
            i += 2
            continue
        out.append(tok)
        if tok == '-i' and i + 1 < len(base_cmd):
            if seg_end is not None:
                # Limit input reading in addition to the output limit. Frame trimming
                # below keeps later frames out of the sampler, including lookahead.
                out[-1:-1] = ['-t', str(seg_end - seg_start)]
            out.append(base_cmd[i + 1])
            if seg_end is not None:
                out.extend(['-t', str(seg_end - seg_start)])
            i += 2
            continue
        i += 1
    return out


def read_frame(stream):
    # PPM keeps the true thumbnail aspect ratio, even with non-16:9 video.
    magic = stream.readline()
    if not magic:
        return None
    if magic.strip() != b'P6':
        raise ValueError('Expected PPM frames')
    sizes = stream.readline().split()
    if len(sizes) != 2 or stream.readline().strip() != b'255':
        raise ValueError('Invalid PPM header')
    w, h = map(int, sizes)
    if not (0 < w <= 16384 and 0 < h <= 16384 and w*h <= 33554432):
        raise ValueError('Invalid thumbnail dimensions')
    buf = stream.read(3 * w * h)
    if len(buf) != 3 * w * h:
        raise ValueError('Truncated frame')
    im = Image.frombytes('RGB', (w, h), buf)
    small = np.asarray(im.resize((64, 36), Image.Resampling.BILINEAR), dtype='f') / 255.
    bins = (small * 7.999).astype('i')
    hist = np.bincount((bins[:, :, 0] * 64 + bins[:, :, 1] * 8 + bins[:, :, 2]).ravel(), minlength=512)
    y = small @ np.array([.2126, .7152, .0722], dtype='f')
    return (im, small, hist / hist.sum(), y)


def delta(left, right):
    pixel = float(np.abs(left[1] - right[1]).mean())
    hist = float(np.abs(left[2] - right[2]).sum() * .5)
    # Histograms alone can jump across a bin boundary under small exposure changes.
    score = pixel * (.85 + .85 * hist) + .15 * hist * min(1., pixel * 12)
    move = float(np.abs(left[3] - right[3]).mean())
    return score, move


class Shot:
    def __init__(self, first, score, range_start):
        self.first = first
        self.range_start = range_start
        self.cut = score
        self.best = None
        self.best_score = -1.
        self.movements = []
        self.metrics = []
        self.recent = deque(maxlen=3)
        # Bounded sample buffer for multi-frame verification without O(N) RAM growth.
        self.samples = []
        self._sample_stride = 1
        self._count = 0

    def add(self, index, frame, motion):
        im, small, _, y = frame
        light = float(y.mean())
        saturation = float((small.max(2) - small.min(2)).mean())
        warmth = float((small[:, :, 0] - small[:, :, 2]).mean())
        detail = float(np.abs(np.diff(y, axis=0)).mean() + np.abs(np.diff(y, axis=1)).mean())
        self.metrics.append((light, saturation, warmth, detail))
        if index > self.first:
            self.movements.append(motion)
        rating = detail + .23 * min(light, 1 - light) - .2 * motion
        if self.best is None or rating > self.best_score:
            self.best = (index, im)
            self.best_score = rating
        if self._count % self._sample_stride == 0:
            self.samples.append((index, im))
            if len(self.samples) > 24:
                self.samples = self.samples[::2]
                self._sample_stride *= 2
        self._count += 1

    def _pick_evidence_frames(self, dur, a, vision_enabled):
        """Select 1..verify_frames evenly spaced frames within this shot's authorized interval."""
        want = 1
        if (vision_enabled or a.verify_frames > 1) and dur >= 1.5 and len(self.samples) > 1:
            want = min(a.verify_frames, len(self.samples))
        if want <= 1:
            return [self.best]
        idxs = np.linspace(0, len(self.samples) - 1, want, dtype=int)
        picked = {}
        for pos in idxs:
            fi, im = self.samples[int(pos)]
            picked[fi] = im
        # Always ensure the key thumbnail frame is represented.
        if self.best[0] not in picked:
            if len(picked) >= want:
                # Replace whichever sample is closest in time to self.best.
                closest = min(picked.keys(), key=lambda k: abs(k - self.best[0]))
                del picked[closest]
            picked[self.best[0]] = self.best[1]
        return sorted(picked.items(), key=lambda kv: kv[0])

    def finish(self, n, stop, a, labels, reviews, vision_backend, vision_labels, vision_status):
        start = self.range_start + self.first / a.sample_fps
        frame, im = self.best
        path = f'thumbs/shot-{n:05d}.jpg'
        im.save(a.out / path, quality=87, optimize=True)
        light, saturation, warmth, detail = np.median(self.metrics, axis=0)
        motion = float(np.mean(self.movements)) if self.movements else 0.
        motion12 = motion * a.sample_fps / 12
        dur = stop - start
        tags = ['dark' if light < .28 else 'bright' if light > .70 else 'midtone',
                'warm' if warmth > .065 else 'cool' if warmth < -.065 else 'neutral',
                'muted' if saturation < .10 else 'vivid' if saturation > .33 else 'soft',
                'unknown' if not self.movements else 'still' if motion12 < .013 else 'dynamic' if motion12 > .060 else 'gentle',
                'detailed' if detail > .10 else 'simple',
                'short' if dur < .8 else 'long' if dur >= 3 else 'medium']
        custom = list(dict.fromkeys(label for lo, hi, label in labels if hi > start + 1e-7 and lo < stop - 1e-7))

        # Merge any overlapping human review overrides.
        ov_decision = ''
        ov_confirmed, ov_rejected, ov_notes = [], [], []
        for rev in reviews:
            if rev['end'] > start + 1e-7 and rev['start'] < stop - 1e-7:
                # Never let a later keep silently cancel an overlapping veto.
                priority = {'': 0, 'keep': 1, 'review': 2, 'exclude': 3}
                if priority[rev['decision']] > priority[ov_decision]:
                    ov_decision = rev['decision']
                ov_confirmed.extend(rev['confirmed_labels'])
                ov_rejected.extend(rev['rejected_labels'])
                if rev['note']:
                    ov_notes.append(rev['note'])
        ov_confirmed = list(dict.fromkeys(ov_confirmed))
        ov_rejected = list(dict.fromkeys(ov_rejected))
        human_review = {
            'decision': ov_decision,
            'confirmed_labels': ov_confirmed,
            'rejected_labels': ov_rejected,
            'note': '; '.join(dict.fromkeys(ov_notes)),
        }

        # Multi-frame evidence selection & optional strictly-local visual inference.
        evidence = self._pick_evidence_frames(dur, a, vision_backend is not None)
        sampled_times = [round(self.range_start + fi / a.sample_fps, 5) for fi, _ in evidence]
        evidence_thumbs = []
        if len(evidence) > 1:
            for e_idx, (fi, e_im) in enumerate(evidence, start=1):
                t_abs = round(self.range_start + fi / a.sample_fps, 5)
                if fi == frame:
                    evidence_thumbs.append({'time': t_abs, 'thumb': path})
                else:
                    ep = f'thumbs/shot-{n:05d}-f{e_idx}.jpg'
                    e_im.save(a.out / ep, quality=84, optimize=True)
                    evidence_thumbs.append({'time': t_abs, 'thumb': ep})

        if dur >= 3.0 and len(evidence) < 2:
            sampling_note = 'sparse_long_shot'
        elif len(evidence) >= 2:
            sampling_note = 'multi_frame'
        else:
            sampling_note = 'single_frame'

        semantic_candidates = []
        evaluated = set()
        if vision_backend is not None and vision_labels and vision_status.get('enabled'):
            imgs = [e_im for _, e_im in evidence]
            try:
                if vision_status.get('backend') == 'mock':
                    per_frame = vision_backend.score_frames(imgs, vision_labels, frame_times=sampled_times)
                else:
                    per_frame = vision_backend.score_frames(imgs, vision_labels)
                if len(per_frame) != len(imgs) or not all(isinstance(r, dict) for r in per_frame):
                    raise ValueError('Invalid vision result count')
                if any(not 0 <= float(v) <= 1 for r in per_frame for v in r.values()):
                    raise ValueError('Invalid vision scores')
            except Exception as err:
                # Keep the shot index, never substitute labels for a failed prediction.
                # Do not serialize third-party error text containing private paths.
                vision_status.update(enabled=False, state='inference_error',
                    failed_at_shot=n, error_type=type(err).__name__,
                    message=f'Vision stopped at shot {n}. Earlier evidence retained. Check the remaining shots manually.')
                print('Vision notice:', vision_status['message'])
                per_frame = []
            if vision_status.get('backend') == 'mock' and per_frame:
                # The deterministic test fixture defines unspecified labels as absent.
                evaluated.update(vision.canonical_key(x) for x in vision_labels)

            review_floor = min(a.min_confidence, max(0.20, a.min_confidence - 0.20))
            rej_aliases = set()
            for r_lbl in ov_rejected:
                rej_aliases |= vision.expand_aliases(r_lbl)
            conf_aliases = set()
            for c_lbl in ov_confirmed:
                conf_aliases |= vision.expand_aliases(c_lbl)

            src_tag = f"vision:{vision_status.get('backend')}"
            for lbl in vision_labels:
                f_scores = []
                for t_abs, row_map in zip(sampled_times, per_frame):
                    if lbl in row_map:
                        f_scores.append({'time': t_abs, 'score': round(float(row_map[lbl]), 4)})
                if not f_scores:
                    continue
                if len(f_scores) == len(evidence):
                    evaluated.add(vision.canonical_key(lbl))
                best_item = max(f_scores, key=lambda x: x['score'])
                max_s = best_item['score']
                min_s = min(x['score'] for x in f_scores)
                lbl_aliases = vision.expand_aliases(lbl)
                is_rejected = bool(lbl_aliases & rej_aliases)
                is_confirmed = bool(lbl_aliases & conf_aliases) and not is_rejected
                # Multi-frame conflict: strong hit on one frame but very weak on another in the same shot.
                conflict = (len(f_scores) >= 2 and max_s >= a.min_confidence
                            and min_s < 0.45 * a.min_confidence and (max_s - min_s) >= 0.35)
                if not (is_rejected or is_confirmed or max_s >= review_floor):
                    continue
                if is_rejected:
                    r_stat = 'rejected'
                elif is_confirmed:
                    r_stat = 'confirmed'
                elif conflict or max_s < a.min_confidence:
                    r_stat = 'needs_review'
                else:
                    r_stat = 'suggested'
                semantic_candidates.append({
                    'label': lbl,
                    'canonical': vision.canonical_key(lbl),
                    'source': src_tag,
                    'score': max_s,
                    'evidence_time': best_item['time'],
                    'frame_scores': f_scores,
                    'review_status': r_stat,
                    'conflict': conflict,
                })
            semantic_candidates.sort(key=lambda c: (-c['score'], c['label']))

        from optical_flow import estimate_visual_focus_and_lighting
        focus = estimate_visual_focus_and_lighting(np.asarray(im.convert('RGB')))
        focus.pop('luma')  # Preserve shot-median luminance from v1.2.
        return dict(**focus,
            shot=n,
            start=round(start, 5),
            end=round(stop, 5),
            duration=round(dur, 5),
            key_time=round(self.range_start + frame / a.sample_fps, 5),
            thumb=path,
            tags=tags,
            labels=custom,
            semantic_candidates=semantic_candidates,
            evaluated_concepts=sorted(evaluated),
            human_review=human_review,
            review_decision=ov_decision,
            sampled_frames=len(evidence),
            sampled_times=sampled_times,
            sampling_note=sampling_note,
            evidence_thumbs=evidence_thumbs,
            cut_score=round(self.cut, 4),
            motion=round(motion, 4),
            luma=round(float(light), 4),
            saturation=round(float(saturation), 4),
        )


def _msg(lang, en, ja, zh):
    return (en, ja, zh)[('en', 'ja', 'zh').index(lang)]


def _term_matches_list(term, items):
    mapped = _TERM_TO_TAG.get(term.strip().lower())
    al = vision.expand_aliases(term)
    if mapped is not None:
        al.update(x.lower() for x in TAG_ALIASES[mapped])
    ck = vision.canonical_key(term)
    for item in items:
        low = item.strip().lower()
        if low in al or vision.canonical_key(item) == ck:
            return item
    return None


def retrieve_shots(rows, a):
    """Run combinatorial AND (--find) / OR (--exclude) / structural / human-override retrieval."""
    query_active = bool(a.find or a.exclude or a.motion or a.min_duration is not None or a.max_duration is not None)
    if not query_active:
        # Still surface any shots explicitly flagged 'review' by human overrides or uncertain candidates.
        review_queue = []
        for s in rows:
            if s['review_decision'] == 'exclude':
                continue
            uncertain = [c for c in s['semantic_candidates'] if c['review_status'] == 'needs_review']
            if s['review_decision'] == 'review' or uncertain:
                reason = _msg(
                    a.lang,
                    'Uncertain semantic candidates or flagged for review: ' + ', '.join(f"{c['label']} ({c['score']})" for c in uncertain),
                    '要確認の候補タグあり: ' + ', '.join(f"{c['label']} ({c['score']})" for c in uncertain),
                    '存在低置信度或待复核语义候选：' + '、'.join(f"{c['label']}({c['score']})" for c in uncertain),
                ) if uncertain else _msg(a.lang, 'Flagged for human review', '手動確認待ちとしてマーク', '人工标记为待复核')
                review_queue.append({
                    'shot': s['shot'],
                    'start': s['start'],
                    'end': s['end'],
                    'duration': s['duration'],
                    'key_time': s['key_time'],
                    'match_status': 'needs_review',
                    'confidence': round(max((c['score'] for c in uncertain), default=0.0), 4),
                    'matched_terms': [c['label'] for c in uncertain],
                    'evidence_time': uncertain[0]['evidence_time'] if uncertain else s['key_time'],
                    'review_state': s['review_decision'] or 'needs_review',
                    'reason': reason,
                })
        return [], review_queue, False

    matches = []
    review_queue = []
    review_floor = min(a.min_confidence, max(0.20, a.min_confidence - 0.20))
    motion_set = set(a.motion or [])

    for s in rows:
        hr = s['human_review']
        decision = hr['decision']
        # Human shot-level exclusion always takes precedence.
        if decision == 'exclude':
            continue

        # Structural filters (motion & duration).
        if motion_set and not (set(s['tags']) & motion_set):
            continue
        if a.min_duration is not None and s['duration'] < a.min_duration - 1e-7:
            continue
        if a.max_duration is not None and s['duration'] > a.max_duration + 1e-7:
            continue

        rejected_lbls = hr['rejected_labels']
        # Build active human-confirmed labels (original --labels minus human-vetoed labels, plus human confirmed).
        active_human = [lbl for lbl in s['labels'] if not _term_matches_list(lbl, rejected_lbls)]
        for lbl in hr['confirmed_labels']:
            if not _term_matches_list(lbl, rejected_lbls) and lbl not in active_human:
                active_human.append(lbl)

        # Check exclusions (ANY hit removes from matches; never auto-relaxed!).
        hard_excluded = False
        borderline_ex = []
        for ex in a.exclude:
            # 1) Human label / confirmed label hit
            if _term_matches_list(ex, active_human):
                hard_excluded = True
                break
            # 2) Visual property tag hit (if not explicitly vetoed)
            mapped_tag = _TERM_TO_TAG.get(ex.strip().lower())
            if mapped_tag and mapped_tag in s['tags'] and not _term_matches_list(ex, rejected_lbls):
                hard_excluded = True
                break
            # 3) Non-rejected semantic candidate hit
            ex_aliases = vision.expand_aliases(ex)
            ex_ck = vision.canonical_key(ex)
            for cand in s['semantic_candidates']:
                if cand['review_status'] == 'rejected':
                    continue
                if cand['label'].strip().lower() in ex_aliases or cand['canonical'] == ex_ck:
                    if cand['review_status'] == 'confirmed' or cand['score'] >= a.min_confidence:
                        hard_excluded = True
                        break
                    elif cand['score'] >= review_floor:
                        borderline_ex.append((ex, cand['score'], cand['evidence_time']))
            if hard_excluded:
                break
        if hard_excluded:
            continue

        # Check required --find terms (ALL must be satisfied).
        term_evidence = []
        missing = []
        has_uncertain = False

        for req in a.find:
            req_low = req.strip().lower()
            # Priority 1: human labels / confirmed review labels
            hm = _term_matches_list(req, active_human)
            if hm is not None:
                src = 'human_review' if hm in hr['confirmed_labels'] else 'labels'
                term_evidence.append((req, src, 1.0, s['key_time'], False))
                continue
            # Priority 2: built-in physical visual property tag (never emotion/plot)
            mapped_tag = _TERM_TO_TAG.get(req_low)
            if mapped_tag and mapped_tag in s['tags'] and not _term_matches_list(req, rejected_lbls):
                term_evidence.append((req, 'visual_tag', 1.0, s['key_time'], False))
                continue
            # Priority 3: non-rejected semantic candidate from local vision model
            req_aliases = vision.expand_aliases(req)
            req_ck = vision.canonical_key(req)
            best_cand = None
            for cand in s['semantic_candidates']:
                if cand['review_status'] == 'rejected':
                    continue
                if cand['label'].strip().lower() in req_aliases or cand['canonical'] == req_ck:
                    if best_cand is None or cand['score'] > best_cand['score']:
                        best_cand = cand
            if best_cand is not None:
                if best_cand['review_status'] == 'confirmed':
                    term_evidence.append((req, 'human_confirmed', best_cand['score'], best_cand['evidence_time'], False))
                elif best_cand['conflict'] or best_cand['score'] < a.min_confidence:
                    if best_cand['score'] >= review_floor:
                        term_evidence.append((req, 'vision_review', best_cand['score'], best_cand['evidence_time'], True))
                        has_uncertain = True
                    else:
                        missing.append(req)
                else:
                    term_evidence.append((req, best_cand['source'], best_cand['score'], best_cand['evidence_time'], False))
                continue
            missing.append(req)

        # "Keep" bookmarks a shot. It never invents evidence for a missing
        # requirement or releases a possible exclusion from review.
        if missing:
            continue

        # All --find and structural constraints matched (or exclude/motion/duration-only query).
        ev_parts = []
        for req, src, sc, et, unc in term_evidence:
            if src in ('labels', 'human_review', 'human_confirmed'):
                ev_parts.append(f"{req} [{_msg(a.lang, 'human', '手動タグ', '人工标签')}]")
            elif src == 'visual_tag':
                ev_parts.append(f"{req} [{_msg(a.lang, 'visual tag', '映像特徴', '画面特征')}]")
            elif unc:
                ev_parts.append(f"{req} [{_msg(a.lang, 'low/conflict', '低信頼/不一致', '低分或帧间冲突')} {sc:.2f} @{et:.2f}s]")
            else:
                ev_parts.append(f"{req} [{src} {sc:.2f} @{et:.2f}s]")
        if motion_set:
            matched_m = next((t for t in s['tags'] if t in motion_set), '')
            ev_parts.append(f"motion={matched_m}")
        if a.min_duration is not None or a.max_duration is not None:
            ev_parts.append(f"dur={s['duration']:.2f}s")
        if a.exclude:
            # Raw color features cannot disprove the presence of a subject.
            unsupported = [x for x in a.exclude if _TERM_TO_TAG.get(x.lower()) is None
                           and vision.canonical_key(x) not in s['evaluated_concepts']]
            if borderline_ex:
                pass  # Give the positive warning below, never a negative claim.
            elif unsupported:
                terms = ', '.join(unsupported)
                ev_parts.append(_msg(a.lang,
                    f'No visual check for {terms}. Only supplied labels were filtered. Check the clip.',
                    f'{terms} の画像判定なし。入力タグのみで絞り込みました。映像を確認してください。',
                    f'未对“{terms}”进行画面识别，仅按已有标签筛选，请复看原片。'))
                if not (s['labels'] or hr['confirmed_labels'] or hr['rejected_labels']):
                    borderline_ex.extend((x, None, s['key_time']) for x in unsupported)
            else:
                ev_parts.append(_msg(a.lang,
                    f'No exclusion matched the available evidence ({s["sampled_frames"]} sample(s)). Verify the full shot.',
                    f'標本 {s["sampled_frames"]} 枚では除外項目なし。カット全体を要確認。',
                    f'在现有证据中没有命中排除项（取样 {s["sampled_frames"]} 帧），仍需复看整镜。'))
            if s['sampling_note'] == 'sparse_long_shot':
                ev_parts.append(_msg(
                    a.lang,
                    'long shot sparsely sampled — review full clip for excluded content',
                    '長尺カットはサンプル少 — 除外要素を本編確認推奨',
                    '长镜头取样偏少，未检出不保证整段无排除画面，建议复看',
                ))

        ev_time = term_evidence[0][3] if term_evidence else s['key_time']
        conf_val = min((x[2] for x in term_evidence), default=1.0)

        # Borderline excluded hit -> NEVER auto-promote into matches; isolate in review_queue.
        if borderline_ex:
            ex_txt = ', '.join(f"{ex} ({sc:.2f} @{et:.2f}s)" for ex, sc, et in borderline_ex if sc is not None)
            reason = _msg(
                a.lang,
                f"Possible excluded content detected ({ex_txt}) — verify before using; matched: " + '; '.join(ev_parts),
                f"除外候補を低信頼で検出 ({ex_txt}) — 使用前に要確認; 一致: " + '; '.join(ev_parts),
                f"疑似检出排除画面（{ex_txt}），未纳入推荐请先复核；匹配项：" + '；'.join(ev_parts),
            )
            review_queue.append({
                'shot': s['shot'],
                'start': s['start'],
                'end': s['end'],
                'duration': s['duration'],
                'key_time': s['key_time'],
                'match_status': 'borderline_excluded' if ex_txt else 'unchecked_exclusion',
                'confidence': round(conf_val, 4),
                'matched_terms': [x[0] for x in term_evidence],
                'evidence_time': borderline_ex[0][2],
                'review_state': 'needs_review',
                'reason': reason if ex_txt else ' · '.join(ev_parts),
            })
            continue

        if has_uncertain or decision == 'review':
            reason = _msg(
                a.lang,
                'Needs review (low score or multi-frame conflict): ' + '; '.join(ev_parts),
                '要確認（低スコアまたはフレーム間不一致）: ' + '; '.join(ev_parts),
                '待复核（模型低分或长镜多帧冲突）：' + '；'.join(ev_parts),
            )
            entry = {
                'shot': s['shot'],
                'start': s['start'],
                'end': s['end'],
                'duration': s['duration'],
                'key_time': s['key_time'],
                'match_status': 'needs_review',
                'confidence': round(conf_val, 4),
                'matched_terms': [x[0] for x in term_evidence],
                'evidence_time': ev_time,
                'review_state': 'needs_review',
                'reason': reason,
            }
            review_queue.append(entry)
            if a.include_review and decision != 'review':
                matches.append(entry)
        else:
            reason = '; '.join(ev_parts) if ev_parts else _msg(a.lang, 'Matched shot filter', '条件に一致', '符合筛选条件')
            matches.append({
                'shot': s['shot'],
                'start': s['start'],
                'end': s['end'],
                'duration': s['duration'],
                'key_time': s['key_time'],
                'match_status': 'human_keep' if decision == 'keep' else 'matched',
                'confidence': round(conf_val, 4),
                'matched_terms': [x[0] for x in term_evidence],
                'evidence_time': ev_time,
                'review_state': 'confirmed' if decision == 'keep' else 'suggested',
                'reason': reason,
            })

    return matches, review_queue, True


def analyze(a, cmd, write):
    labels = read_labels(a.labels)
    reviews = read_review(a.review)
    allowed_ranges = compute_allowed_ranges(a.start, a.end, a.excluded_ranges)

    # Load optional strictly-offline local visual model only if approved and enabled.
    vision_backend, vision_status = vision.load_backend(
        a.vision_backend, a.vision_model, arch=a.vision_arch, device=a.vision_device
    )
    if a.vision_backend != 'none' and not vision_status['enabled']:
        print('Vision notice:', vision_status['message'])

    # Compose target concept labels for visual model (user custom labels + find + exclude + MAD defaults).
    vision_labels = []
    if vision_backend is not None:
        raw_concepts = list(a.vision_labels) + list(a.find) + list(a.exclude)
        if not a.vision_labels:
            for dk in vision.DEFAULT_CONCEPTS:
                # Avoid adding default duplicate if already represented by user query alias.
                if not any(vision.canonical_key(x) == dk for x in raw_concepts):
                    raw_concepts.append(dk)
        seen = set()
        for c in raw_concepts:
            cl = c.strip()
            if cl and cl.lower() not in seen:
                seen.add(cl.lower())
                vision_labels.append(cl)

    (a.out / 'thumbs').mkdir()
    fps = a.sample_fps
    limit = .41 - .33 * a.sensitivity
    filters = f"fps=fps={fps}:start_time=0:round=up,scale=320:-2:flags=fast_bilinear,format=rgb24"

    rows = []
    suppressed = 0
    max_end = a.start

    for seg_start, seg_end in allowed_ranges:
        trim = f'trim=start=0:end={seg_end-seg_start:.9f},' if seg_end is not None else 'trim=start=0,'
        seg_cmd = range_ffmpeg_cmd(cmd, seg_start, seg_end) + [
            '-map', '0:V:0', '-an', '-vf', trim + filters, '-threads', '1', '-c:v', 'ppm', '-f', 'image2pipe', '-'
        ]
        proc = subprocess.Popen(seg_cmd, stdout=subprocess.PIPE)
        try:
            one = read_frame(proc.stdout)
            if one is None:
                proc.stdout.close()
                if proc.wait() != 0:
                    raise ValueError("FFmpeg could not decode the selected video.")
                continue
            selected = Shot(0, 0, seg_start)
            selected.add(0, one, 0.)
            prev = one
            current = read_frame(proc.stdout)
            i = 1
            while current is not None:
                future = read_frame(proc.stdout)
                t = seg_start + i / fps
                if seg_end is not None and t >= seg_end:
                    current = future
                    continue
                score, motion = delta(prev, current)
                can_cut = (i - selected.first) / fps + 1e-8 >= a.min_shot
                # A hard cut can keep the same palette. Accept a smaller jump only
                # between quiet frames, with a persistent change in spatial layout.
                weak = False
                if (can_cut and .78 * limit <= score < limit and future is not None
                        and len(selected.recent) == 3 and max(selected.recent) < .35 * limit):
                    weak = (float(np.std(prev[3] - current[3])) > .04
                            and delta(current, future)[0] < .35 * limit
                            and delta(prev, future)[0] > .70 * limit)
                if score >= limit and future is not None and delta(prev, future)[0] < limit * .6:
                    # A -> flash -> A. Keep the previous image as the comparison frame.
                    suppressed += 1
                else:
                    if (score >= limit or weak) and can_cut:
                        rows.append(selected.finish(len(rows) + 1, t, a, labels, reviews,
                                                    vision_backend, vision_labels, vision_status))
                        selected = Shot(i, score, seg_start)
                        motion = 0.
                    else:
                        selected.recent.append(score)
                    selected.add(i, current, motion)
                    prev = current
                i += 1
                current = future
            proc.stdout.close()
            if proc.wait() != 0:
                raise ValueError("FFmpeg could not decode the selected video.")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
        end = seg_start + i / fps
        if seg_end is not None:
            end = min(end, seg_end)
        max_end = max(max_end, end)
        rows.append(selected.finish(len(rows) + 1, end, a, labels, reviews,
                                    vision_backend, vision_labels, vision_status))

    if not rows:
        raise ValueError("No video frames in the selected interval.")

    matches, review_queue, query_active = retrieve_shots(rows, a)

    # Write full authorized shot index (shots.csv) + retrieval matches (matches.csv) + review_queue.csv.
    shot_csv_rows = []
    for r in rows:
        sem_txt = [f"{c['label']}:{c['score']}({c['review_status']})" for c in r['semantic_candidates']]
        shot_csv_rows.append(dict(r, semantic_summary=sem_txt))
    shot_fields = [
        'shot', 'start', 'end', 'duration', 'key_time', 'thumb', 'tags', 'labels',
        'cut_score', 'motion', 'luma', 'saturation', 'sampled_frames', 'sampling_note',
        'review_decision', 'semantic_summary',
    ]
    match_fields = [
        'shot', 'start', 'end', 'duration', 'key_time', 'match_status', 'confidence',
        'matched_terms', 'evidence_time', 'review_state', 'reason',
    ]
    write(a.out / 'shots.csv', shot_csv_rows, shot_fields)
    write(a.out / 'matches.csv', matches, match_fields)
    write(a.out / 'review_queue.csv', review_queue, match_fields)

    print(len(rows), 'shots,', suppressed, 'isolated flashes skipped,',
          len(matches), 'matches,', len(review_queue), 'needs review')

    return dict(
        end=round(max_end, 6),
        sample_fps=fps,
        min_shot=a.min_shot,
        cut_threshold=round(limit, 4),
        suppressed_flashes=suppressed,
        allowed_ranges=[[round(lo, 5), None if hi is None else round(hi, 5)] for lo, hi in allowed_ranges],
        excluded_ranges=[[round(lo, 5), round(hi, 5)] for lo, hi in a.excluded_ranges],
        query={
            'active': query_active,
            'find': list(a.find),
            'exclude': list(a.exclude),
            'motion': list(a.motion),
            'min_duration': a.min_duration,
            'max_duration': a.max_duration,
            'min_confidence': a.min_confidence,
            'include_review': bool(a.include_review),
            'verify_frames': a.verify_frames,
        },
        vision_status=vision_status,
        concept_aliases=vision.alias_index(),
        tag_aliases=_TERM_TO_TAG,
        score_notes={
            'semantic_score': vision_status['score_definition'],
            'sampling_caveat': _msg(
                a.lang,
                'Excluded content is rejected when detected on sampled frames. Non-detection on sampled frames does not guarantee absence across every unseen frame of a shot.',
                '除外対象はサンプルフレームで検出された場合に除外します。未検出でも未抽出フレームに一切含まれない保証はありません。',
                '在抽检帧中检出禁用画面时会立即排除；未检出不保证整段未抽样帧中完全没有，长镜头取样不足处已标注需复看。',
            ),
        },
        shots=rows,
        matches=matches,
        review_queue=review_queue,
    )


# ---------- Group D (v1.7.0-rc.1): Shot Action Phases, Separate Sync Metrics & Frame Cadence Anomaly Classifier ----------

def analyze_shot_action_phases(
    frames_or_energy,
    *,
    fps: float = 24.0,
    shot_start_s: float = 0.0,
    manual_phases: dict | None = None,
) -> dict:
    """Label in-shot action phases: anticipation -> contact -> reaction -> exit (or unknown if flat)."""
    if manual_phases:
        return {
            "schema": "shot_action_phases.v1",
            "status": "ok",
            "source": "manual_annotation",
            "fps": float(fps),
            "shot_start_s": float(shot_start_s),
            "phases": dict(manual_phases),
        }
    arr = np.asarray(frames_or_energy, dtype=np.float32)
    if arr.ndim >= 3:
        # Compute per-frame mean absolute inter-frame motion energy
        if arr.ndim == 4:
            gray = 0.2126 * arr[:, :, :, 0] + 0.7152 * arr[:, :, :, 1] + 0.0722 * arr[:, :, :, 2]
        else:
            gray = arr
        if len(gray) < 4:
            return {"schema": "shot_action_phases.v1", "status": "unknown", "reasons": ["shot_too_short"], "phases": None}
        energy = np.concatenate([[0.0], np.mean(np.abs(np.diff(gray, axis=0)), axis=(1, 2))])
    else:
        energy = arr.ravel()
        if len(energy) < 4:
            return {"schema": "shot_action_phases.v1", "status": "unknown", "reasons": ["shot_too_short"], "phases": None}

    peak_val = float(np.max(energy))
    med_val = float(np.median(energy))
    if peak_val < 1.5 or (peak_val - med_val) < 1.0:
        return {
            "schema": "shot_action_phases.v1",
            "status": "unknown",
            "reasons": ["insufficient_motion_peak"],
            "peak_energy": round(peak_val, 3),
            "phases": None,
        }
    contact_f = int(np.argmax(energy))
    # Anticipation: rising lead-in before contact; Reaction: decay right after contact; Exit: tail settling
    thr = med_val + 0.25 * (peak_val - med_val)
    ant_start = contact_f
    while ant_start > 0 and energy[ant_start - 1] >= thr * 0.5:
        ant_start -= 1
    react_end = min(len(energy) - 1, contact_f + 1)
    while react_end < len(energy) - 1 and energy[react_end] >= thr * 0.4:
        react_end += 1

    def _f2t(fi: int) -> float:
        return round(float(shot_start_s) + fi / max(1.0, float(fps)), 4)

    return {
        "schema": "shot_action_phases.v1",
        "status": "ok",
        "source": "motion_energy_heuristic",
        "fps": float(fps),
        "shot_start_s": float(shot_start_s),
        "peak_energy": round(peak_val, 3),
        "phases": {
            "anticipation": {"start_frame": ant_start, "end_frame_excl": contact_f, "start_s": _f2t(ant_start), "end_s": _f2t(contact_f)},
            "contact": {"frame": contact_f, "time_s": _f2t(contact_f)},
            "reaction": {"start_frame": contact_f + 1, "end_frame_excl": react_end + 1, "start_s": _f2t(contact_f + 1), "end_s": _f2t(react_end + 1)},
            "exit": {"start_frame": react_end + 1, "end_frame_excl": len(energy), "start_s": _f2t(react_end + 1), "end_s": _f2t(len(energy))},
        },
    }


def score_action_vs_cut_sync(
    in_shot_contact_times_s: list[float],
    cut_times_s: list[float],
    beat_times_s: list[float],
    *,
    tolerance_s: float = 0.060,
) -> dict:
    """Separately compute in-shot contact-to-beat hit rate vs cut-to-beat hit rate (never conflated)."""
    beats = np.asarray(sorted(float(b) for b in beat_times_s), dtype=np.float64)

    if not (0 <= tolerance_s < float("inf")) or not np.isfinite(beats).all():
        raise ValueError("Invalid beat grid or tolerance")

    def _rate(ev_times: list[float]) -> dict:
        if not np.isfinite(ev_times).all():
            raise ValueError("Expected finite event times")
        if len(ev_times) == 0 or len(beats) == 0:
            return {"count": len(ev_times), "hits": 0, "hit_rate": None, "median_abs_err_ms": None}
        errs = [float(np.min(np.abs(beats - float(t)))) for t in ev_times]
        hits = sum(1 for e in errs if e <= tolerance_s + 1e-12)
        return {
            "count": len(ev_times),
            "hits": hits,
            "hit_rate": round(hits / float(len(ev_times)), 4),
            "median_abs_err_ms": round(float(np.median(errs) * 1000.0), 2),
        }

    return {
        "schema": "action_vs_cut_sync.v1",
        "tolerance_s": float(tolerance_s),
        "in_shot_contact_sync": _rate(in_shot_contact_times_s),
        "cut_on_beat_sync": _rate(cut_times_s),
        "metrics_strictly_separated": True,
    }


def classify_frame_cadence_and_anomalies(
    frames_or_diffs,
    *,
    src_fps: float = 24.0,
    out_fps: float = 60.0,
    dup_eps: float = 0.25,
) -> dict:
    """Distinguish normal cadence repeats (e.g. 24->60 3-2-3-2), boundary duplicates, bad/frozen frames, and motion discontinuities."""
    arr = np.asarray(frames_or_diffs, dtype=np.float32)
    if arr.ndim >= 3:
        if arr.ndim == 4:
            gray = 0.2126 * arr[:, :, :, 0] + 0.7152 * arr[:, :, :, 1] + 0.0722 * arr[:, :, :, 2]
        else:
            gray = arr
        n_frames = len(gray)
        diffs = np.mean(np.abs(np.diff(gray, axis=0)), axis=(1, 2)) if n_frames > 1 else np.array([], dtype=np.float32)
        stds = np.std(gray, axis=(1, 2))
    else:
        diffs = arr.ravel()
        n_frames = len(diffs) + 1
        stds = np.full(n_frames, 20.0, dtype=np.float32)

    max_normal_run = max(1, int(math.ceil(float(out_fps) / max(1.0, float(src_fps)))))
    normal_repeats: list[int] = []
    boundary_dups: list[int] = []
    bad_frames: list[dict] = []
    discontinuities: list[dict] = []

    # Check corrupt flat/black frames (std near 0 surrounded by textured frames)
    med_std = float(np.median(stds)) if len(stds) else 0.0
    for i in range(n_frames):
        if med_std >= 5.0 and stds[i] < 0.2:
            bad_frames.append({"frame": i, "kind": "corrupt_flat_or_black_frame"})

    # Walk consecutive duplicate runs (diff <= dup_eps)
    i = 0
    while i < len(diffs):
        if diffs[i] <= dup_eps:
            run_start = i
            while i < len(diffs) and diffs[i] <= dup_eps:
                i += 1
            run_len = (i - run_start) + 1  # total identical frames in run
            if run_start == 0 or i == len(diffs):
                if run_len > max_normal_run:
                    boundary_dups.extend(range(run_start, run_start + run_len))
                else:
                    normal_repeats.extend(range(run_start + 1, run_start + run_len))
            elif run_len <= max_normal_run:
                normal_repeats.extend(range(run_start + 1, run_start + run_len))
            else:
                bad_frames.append({
                    "frame_start": run_start, "frame_end_excl": run_start + run_len,
                    "run_len": run_len, "max_expected_cadence_run": max_normal_run,
                    "kind": "abnormal_freeze_exceeds_cadence",
                })
        else:
            i += 1

    # Detect sudden motion discontinuity spikes on active (non-duplicate) transitions
    active_d = diffs[diffs > dup_eps]
    if len(active_d) >= 4:
        med_d = float(np.median(active_d))
        mad_d = float(np.median(np.abs(active_d - med_d))) + 1e-4
        spike_thr = max(med_d * 4.5, med_d + 8.0 * mad_d, 18.0)
        for idx, d in enumerate(diffs):
            if d >= spike_thr:
                discontinuities.append({"between_frames": [idx, idx + 1], "mae": round(float(d), 3), "threshold": round(spike_thr, 3)})

    return {
        "schema": "frame_cadence_anomaly.v1",
        "frame_count": n_frames,
        "src_fps": float(src_fps),
        "out_fps": float(out_fps),
        "max_expected_cadence_run": max_normal_run,
        "normal_cadence_repeat_frames": normal_repeats,
        "boundary_duplicate_frames": boundary_dups,
        "bad_or_frozen_frames": bad_frames,
        "motion_discontinuities": discontinuities,
    }


def evaluate_audio_shift_sensitivity(
    contact_frame: int,
    base_sfx_frame: int,
    *,
    fps: float = 24.0,
    shifts_frames: tuple[int, ...] = (-2, 0, 2, 4),
) -> dict:
    """Build fixed-picture audio-shift comparison plan (-2f, 0f, +2f, +4f) without guessing perceptual preference."""
    variants = []
    for sh in shifts_frames:
        sfx_f = int(base_sfx_frame) + int(sh)
        delta_f = sfx_f - int(contact_frame)
        variants.append({
            "shift_frames": int(sh),
            "shift_ms": round(int(sh) * 1000.0 / max(1.0, float(fps)), 3),
            "picture_contact_frame_fixed": int(contact_frame),
            "sfx_peak_frame": sfx_f,
            "sfx_minus_contact_frames": delta_f,
            "sfx_minus_contact_ms": round(delta_f * 1000.0 / max(1.0, float(fps)), 3),
            "human_rating": "pending_audition",
        })
    return {
        "schema": "audio_shift_sensitivity.v1",
        "fps": float(fps),
        "picture_locked_identical": True,
        "variants": variants,
    }
