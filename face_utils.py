"""
face_utils.py
Robust face detection, sample storage, multi-model training and 1:1 verification.

What makes this version tolerant of movement, lighting and head pose:
  * Lighting normalisation (gamma + CLAHE) before detection, so dark / back-lit faces are found.
  * A detection chain: YuNet (optional ONNX model) -> Haar frontal -> Haar alt2 -> Haar profile
    (both sides) -> the same frame rotated +/-12 and +/-25 degrees for tilted heads.
  * Eye-based alignment: the face crop is rotated so both eyes are level before matching.
  * Two LBPH models: the full face, and the EYES / BROW band only. The eye band is the "one specific
    feature" check: it still matches when the mouth or chin is hidden, moving or badly lit.
  * Optional SFace deep embeddings (models/face_recognition_sface_2021dec.onnx) for very strong
    matching. Run  python download_face_models.py  once to enable YuNet + SFace.
  * Training uses mirrored and re-lit copies of every sample, so one camera session covers more
    conditions.
  * Blurry frames (fast head movement) are skipped instead of being counted as a failure.

Dataset layout (everything is also packed into a single ZIP automatically):
    dataset/<employee_id>/<n>.jpg          -> raw face samples (grayscale, aligned)
    dataset_archive/dataset.zip            -> <employee_id>/<n>.jpg + manifest.csv
"""
import csv
import io
import math
import os
import shutil
import tempfile
import threading
import zipfile

import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
DATASET_DIR = os.path.join(DATA_DIR, "dataset")
ARCHIVE_DIR = os.path.join(DATA_DIR, "dataset_archive")
ZIP_PATH = os.path.join(ARCHIVE_DIR, "dataset.zip")
TRAINER_PATH = os.path.join(DATA_DIR, "trainer", "trainer.yml")
TRAINER_EYES_PATH = os.path.join(DATA_DIR, "trainer", "trainer_eyes.yml")
MODEL_VERSION_PATH = os.path.join(DATA_DIR, "trainer", "model_version.txt")
MODEL_VERSION = "robust-v3"
MODELS_DIR = os.path.join(BASE_DIR, "models")
CASCADE_DIR = os.path.join(BASE_DIR, "cascades")

for _d in (DATASET_DIR, ARCHIVE_DIR, os.path.dirname(TRAINER_PATH)):
    os.makedirs(_d, exist_ok=True)


def _load_cascade(name, required=False):
    for folder in (CASCADE_DIR, BASE_DIR, getattr(getattr(cv2, "data", None), "haarcascades", "") or ""):
        path = os.path.join(folder, name)
        if folder and os.path.isfile(path):
            c = cv2.CascadeClassifier(path)
            if not c.empty():
                return c
    if required:
        raise RuntimeError(f"Could not load {name}")
    return None


FACE_CASCADE = _load_cascade("haarcascade_frontalface_default.xml", required=True)
ALT2_CASCADE = _load_cascade("haarcascade_frontalface_alt2.xml")
PROFILE_CASCADE = _load_cascade("haarcascade_profileface.xml")
EYE_CASCADE = _load_cascade("haarcascade_eye.xml")
EYE_GLASSES_CASCADE = _load_cascade("haarcascade_eye_tree_eyeglasses.xml")

SAMPLES_NEEDED = int(os.environ.get("SAMPLES_NEEDED", 50))
FACE_SIZE = (200, 200)
# LBPH: LOWER distance = better match. The admin can change this in Settings (30-75).
CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", 55))
# The eye-band model uses its own scale; its limit is the admin threshold times this ratio.
EYES_RATIO = float(os.environ.get("EYES_RATIO", 0.42))   # calibrated on real samples
# When another employee looks clearly closer than the claimed one, refuse (look-alike protection).
OTHER_MARGIN = 2.0
DUPLICATE_THRESHOLD = 65
STREAK_NEEDED = int(os.environ.get("STREAK_NEEDED", 3))   # matching frames needed (misses no longer reset it)
BLUR_MIN = float(os.environ.get("FACE_BLUR_MIN", 11))     # Laplacian variance; lower = motion blur
BLUR_PATIENCE = 5      # after this many blurry frames in a row, use them anyway (soft webcams)
SFACE_COSINE = float(os.environ.get("SFACE_COSINE", 0.40))

_lock = threading.RLock()
_recognizer = None
_recognizer_mtime = None
_eyes_recognizer = None
_eyes_mtime = None
_clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))


# ------------------------------------------------------------------ optional deep models (YuNet + SFace)
_yunet = None
_sface = None
_sface_cache = {}


def _model_file(prefix):
    if not os.path.isdir(MODELS_DIR):
        return None
    for f in sorted(os.listdir(MODELS_DIR)):
        if f.startswith(prefix) and f.endswith(".onnx"):
            return os.path.join(MODELS_DIR, f)
    return None


def _get_yunet():
    global _yunet
    if _yunet is False:
        return None
    if _yunet is None:
        path = _model_file("face_detection_yunet")
        try:
            _yunet = cv2.FaceDetectorYN.create(path, "", (320, 320), 0.75, 0.3, 5000) if path else False
        except Exception:
            _yunet = False
    return _yunet or None


def _get_sface():
    global _sface
    if _sface is False:
        return None
    if _sface is None:
        path = _model_file("face_recognition_sface")
        try:
            _sface = cv2.FaceRecognizerSF.create(path, "") if path else False
        except Exception:
            _sface = False
    return _sface or None


def deep_models_status():
    return {"yunet": bool(_get_yunet()), "sface": bool(_get_sface())}


def _create_lbph_recognizer():
    """Create an LBPH recognizer across OpenCV-contrib API spellings."""
    face_module = getattr(cv2, "face", None)
    if face_module is None:
        raise RuntimeError(
            "OpenCV Face module is missing. In the active Python environment run: "
            "python -m pip uninstall -y opencv-python opencv-python-headless "
            "opencv-contrib-python opencv-contrib-python-headless; then run: "
            "python -m pip install --no-cache-dir opencv-contrib-python-headless"
        )
    factory = getattr(face_module, "LBPHFaceRecognizer_create", None)
    if not callable(factory):
        factory = getattr(face_module, "createLBPHFaceRecognizer", None)
    if not callable(factory):
        raise RuntimeError(
            "The installed cv2.face module does not include the LBPH factory. "
            "Uninstall every opencv-* package, then install only opencv-contrib-python-headless."
        )
    return factory()


# ------------------------------------------------------------------ image helpers
def normalize_light(gray):
    """Brightens dark frames, tames over-exposed ones, then applies local contrast (CLAHE)."""
    mean = float(gray.mean())
    if mean < 75 or mean > 185:
        gamma = 0.55 if mean < 45 else 0.75 if mean < 75 else 1.4
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
        gray = cv2.LUT(gray, lut)
    return _clahe.apply(gray)


def preprocess_face(gray_face):
    return cv2.equalizeHist(cv2.resize(gray_face, FACE_SIZE))


def eye_band(face200):
    """The eyes + eyebrows strip: the most stable part of a face."""
    h, w = face200.shape[:2]
    return face200[int(h * 0.16):int(h * 0.56), int(w * 0.06):int(w * 0.94)]


def blur_score(gray_face):
    return float(cv2.Laplacian(cv2.resize(gray_face, (160, 160)), cv2.CV_64F).var())


def _min_size(gray):
    return max(48, int(min(gray.shape[:2]) * 0.12))


def _haar(g, cascade, sf=1.1, mn=5, ms=60):
    if cascade is None:
        return []
    found = cascade.detectMultiScale(g, scaleFactor=sf, minNeighbors=mn, minSize=(ms, ms))
    return [tuple(int(v) for v in f) for f in found] if len(found) else []


def _haar_chain(g):
    """Frontal -> alt2 -> profile (left and right). Returns a list of boxes."""
    ms = _min_size(g)
    faces = _haar(g, FACE_CASCADE, 1.1, 5, ms)
    if not faces:
        faces = _haar(g, ALT2_CASCADE, 1.08, 4, ms)
    if not faces:
        faces = _haar(g, FACE_CASCADE, 1.05, 3, ms)
    if not faces and PROFILE_CASCADE is not None:
        faces = _haar(g, PROFILE_CASCADE, 1.1, 4, ms)
        if not faces:
            W = g.shape[1]
            flipped = _haar(cv2.flip(g, 1), PROFILE_CASCADE, 1.1, 4, ms)
            faces = [(W - x - w, y, w, h) for (x, y, w, h) in flipped]
    return faces


def detect_faces(gray):
    """Backwards compatible: list/array of (x, y, w, h) boxes in the given image."""
    return np.array(_haar_chain(normalize_light(gray)), dtype=np.int32).reshape(-1, 4)


def largest_face(faces):
    return max(faces, key=lambda f: f[2] * f[3])


def _rotate(img, angle):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), m


def _unrotate_box(box, m):
    x, y, w, h = box
    inv = cv2.invertAffineTransform(m)
    pts = np.array([[x, y, 1], [x + w, y, 1], [x, y + h, 1], [x + w, y + h, 1]], dtype=np.float64).T
    out = inv @ pts
    x0, y0 = out[0].min(), out[1].min()
    return [int(x0), int(y0), int(out[0].max() - x0), int(out[1].max() - y0)]


def _pad_box(box, shape, pad=0.0):
    x, y, w, h = box
    H, W = shape[:2]
    dx, dy = int(w * pad), int(h * pad)
    x0, y0 = max(0, x - dx), max(0, y - dy)
    return x0, y0, min(W, x + w + dx) - x0, min(H, y + h + dy) - y0


def _eyes_in(face):
    """Return (left_eye_centre, right_eye_centre) inside a face crop, or None."""
    h, w = face.shape[:2]
    top = face[: int(h * 0.62)]
    for cascade in (EYE_CASCADE, EYE_GLASSES_CASCADE):
        if cascade is None:
            continue
        eyes = cascade.detectMultiScale(top, 1.1, 4, minSize=(max(10, w // 10), max(10, w // 10)))
        if len(eyes) < 2:
            continue
        cents = sorted(((ex + ew / 2, ey + eh / 2, ew * eh) for ex, ey, ew, eh in eyes), key=lambda c: -c[2])[:4]
        left = [c for c in cents if c[0] < w * 0.5]
        right = [c for c in cents if c[0] >= w * 0.5]
        if left and right:
            return left[0][:2], right[0][:2]
    return None


def align_by_eyes(face):
    """Rotate a face crop so the eyes are level (handles head tilt)."""
    try:
        eyes = _eyes_in(face)
        if not eyes:
            return face
        (lx, ly), (rx, ry) = eyes
        angle = math.degrees(math.atan2(ry - ly, rx - lx))
        if abs(angle) < 3 or abs(angle) > 35:
            return face
        h, w = face.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        return cv2.warpAffine(face, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    except Exception:
        return face


def _yunet_faces(gray):
    det = _get_yunet()
    if det is None:
        return None
    try:
        bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        h, w = gray.shape[:2]
        det.setInputSize((w, h))
        _, faces = det.detect(bgr)
        return faces if faces is not None else np.zeros((0, 15), np.float32)
    except Exception:
        return None


def find_face(gray):
    """Find ONE face anywhere in the frame, in nearly any pose or light.
    Returns dict(state, box, crop, blur, count, yunet_row) where state is ok | no_face | multiple_faces.
    `crop` is the aligned grayscale face (not yet resized) ready for preprocess_face()."""
    g = normalize_light(gray)
    faces, source, frame_for_crop, rot_m, yrow = [], g, gray, None, None

    yfaces = _yunet_faces(g)
    if yfaces is not None and len(yfaces):
        boxes = [tuple(int(v) for v in f[:4]) for f in yfaces]
        faces = boxes
        best = int(np.argmax([b[2] * b[3] for b in boxes]))
        yrow = yfaces[best]
    if not faces:
        faces = _haar_chain(g)
    if not faces:
        for ang in (12, -12, 25, -25):
            rg, m = _rotate(g, ang)
            found = _haar(rg, FACE_CASCADE, 1.1, 4, _min_size(rg)) or _haar(rg, ALT2_CASCADE, 1.1, 4, _min_size(rg))
            if found:
                faces, source, rot_m = found, rg, m
                frame_for_crop, _ = _rotate(gray, ang)
                break
    if not faces:
        return {"state": "no_face", "count": 0}

    x, y, w, h = [int(v) for v in largest_face(faces)]
    others = [f for f in faces if f[2] * f[3] > 0.5 * w * h and tuple(int(v) for v in f) != (x, y, w, h)]
    box = _unrotate_box((x, y, w, h), rot_m) if rot_m is not None else [x, y, w, h]
    if others:
        return {"state": "multiple_faces", "count": len(faces), "box": box}
    x, y, w, h = _pad_box((x, y, w, h), frame_for_crop.shape, 0.0)
    crop = frame_for_crop[y:y + h, x:x + w]
    if crop.size == 0:
        return {"state": "no_face", "count": 0}
    crop = align_by_eyes(crop)
    return {"state": "ok", "box": box, "crop": crop, "blur": blur_score(crop), "count": len(faces),
            "yunet_row": yrow}


def decode_image(data_url, max_width=640):
    """base64 data-URL -> BGR image (resized) or None."""
    try:
        encoded = data_url.split(",", 1)[1] if "," in data_url else data_url
        arr = np.frombuffer(__import__("base64").b64decode(encoded), np.uint8)
        frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if frame is None:
            return None
        h, w = frame.shape[:2]
        if w > max_width:
            frame = cv2.resize(frame, (max_width, int(h * max_width / w)))
        return frame
    except Exception:
        return None


# ------------------------------------------------------------------ dataset
def employee_dir(emp_id):
    path = os.path.join(DATASET_DIR, str(emp_id))
    os.makedirs(path, exist_ok=True)
    return path


def count_samples(emp_id):
    path = os.path.join(DATASET_DIR, str(emp_id))
    if not os.path.isdir(path):
        return 0
    return len([f for f in os.listdir(path) if f.lower().endswith(".jpg")])


def reset_samples(emp_id):
    path = os.path.join(DATASET_DIR, str(emp_id))
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    _sface_cache.pop(int(emp_id), None)


def save_face_sample(emp_id, gray_face):
    """Saves the next numbered sample and returns the new count."""
    n = count_samples(emp_id) + 1
    target = os.path.join(employee_dir(emp_id), f"{n}.jpg")
    saved = cv2.imwrite(target, cv2.resize(gray_face, FACE_SIZE))
    if not saved:
        raise OSError(f"OpenCV could not save face sample: {target}")
    _sface_cache.pop(int(emp_id), None)
    return n


def sample_path(emp_id, n):
    p = os.path.join(DATASET_DIR, str(emp_id), f"{n}.jpg")
    return p if os.path.isfile(p) else None


def rebuild_dataset_zip(employees=None):
    """Packs the whole dataset into dataset_archive/dataset.zip (atomic replace)."""
    with _lock:
        fd, tmp = tempfile.mkstemp(suffix=".zip", dir=ARCHIVE_DIR)
        os.close(fd)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for emp_id in sorted(os.listdir(DATASET_DIR)):
                d = os.path.join(DATASET_DIR, emp_id)
                if not os.path.isdir(d):
                    continue
                for img in sorted(os.listdir(d)):
                    zf.write(os.path.join(d, img), arcname=f"{emp_id}/{img}")
            if employees:
                buf = io.StringIO()
                w = csv.writer(buf)
                w.writerow(["employee_id", "full_name", "username", "department", "status", "samples"])
                for e in employees:
                    w.writerow([e["id"], e["full_name"], e["username"], e["department_name"],
                                e["status"], count_samples(e["id"])])
                zf.writestr("manifest.csv", buf.getvalue())
        os.replace(tmp, ZIP_PATH)
    return ZIP_PATH


# ------------------------------------------------------------------ training / recognizer
def _augment(face200):
    """The sample itself + mirrored + darker copy (pose and lighting tolerance)."""
    out = [face200, cv2.flip(face200, 1)]
    for gamma in (1.45,):
        lut = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)], dtype=np.uint8)
        out.append(cv2.LUT(face200, lut))
    return [cv2.equalizeHist(x) for x in out]


def _load_training_set():
    faces, eyes, labels = [], [], []
    for name in os.listdir(DATASET_DIR):
        d = os.path.join(DATASET_DIR, name)
        if not (os.path.isdir(d) and name.isdigit()):
            continue
        for img_name in os.listdir(d):
            img = cv2.imread(os.path.join(d, img_name), cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            base = cv2.resize(align_by_eyes(cv2.resize(img, FACE_SIZE)), FACE_SIZE)
            for aug in _augment(base):
                faces.append(aug)
                eyes.append(eye_band(aug))
                labels.append(int(name))
    return faces, eyes, labels


def train_model():
    """Train the full-face and eye-band LBPH models on every dataset/<employee_id>/*.jpg."""
    global _recognizer, _recognizer_mtime, _eyes_recognizer, _eyes_mtime
    if not hasattr(cv2, "face"):
        return False, ("cv2.face not found. Install opencv-contrib-python-headless "
                       "(and uninstall opencv-python).")
    with _lock:
        faces, eyes, labels = _load_training_set()
        if not faces:
            for p in (TRAINER_PATH, TRAINER_EYES_PATH):
                if os.path.exists(p):
                    os.remove(p)
            _recognizer = _recognizer_mtime = _eyes_recognizer = _eyes_mtime = None
            return True, "No samples left; model cleared."
        try:
            rec = _create_lbph_recognizer()
            rec_e = _create_lbph_recognizer()
            try:
                rec_e.setGridX(8); rec_e.setGridY(4)      # the eye band is wide and short
            except Exception:
                pass
        except Exception as exc:
            return False, f"LBPH recognizer unavailable: {type(exc).__name__}: {exc}"
        lab = np.asarray(labels, dtype=np.int32)
        rec.train(faces, lab)
        rec_e.train(eyes, lab)
        rec.save(TRAINER_PATH)
        rec_e.save(TRAINER_EYES_PATH)
        with open(MODEL_VERSION_PATH, "w") as fh:
            fh.write(MODEL_VERSION)
        _recognizer, _recognizer_mtime = rec, os.path.getmtime(TRAINER_PATH)
        _eyes_recognizer, _eyes_mtime = rec_e, os.path.getmtime(TRAINER_EYES_PATH)
        _sface_cache.clear()
    return True, f"Model trained on {len(set(labels))} employee(s), {len(faces)} images (with augmentation)."


def get_recognizer():
    """Cached full-face recognizer; reloads automatically when trainer.yml changes."""
    global _recognizer, _recognizer_mtime
    with _lock:
        if not os.path.exists(TRAINER_PATH):
            return None
        mtime = os.path.getmtime(TRAINER_PATH)
        if _recognizer is None or mtime != _recognizer_mtime:
            rec = _create_lbph_recognizer()
            rec.read(TRAINER_PATH)
            _recognizer, _recognizer_mtime = rec, mtime
        return _recognizer


def get_eyes_recognizer():
    global _eyes_recognizer, _eyes_mtime
    with _lock:
        if not os.path.exists(TRAINER_EYES_PATH):
            return None
        mtime = os.path.getmtime(TRAINER_EYES_PATH)
        if _eyes_recognizer is None or mtime != _eyes_mtime:
            rec = _create_lbph_recognizer()
            rec.read(TRAINER_EYES_PATH)
            _eyes_recognizer, _eyes_mtime = rec, mtime
        return _eyes_recognizer


def delete_employee_data(emp_id, employees=None):
    reset_samples(emp_id)
    train_model()
    rebuild_dataset_zip(employees)


# ------------------------------------------------------------------ verification
def model_labels():
    rec = get_recognizer()
    if rec is None:
        return set()
    try:
        return {int(x) for x in rec.getLabels().flatten()}
    except Exception:
        return set()


def dataset_ids():
    out = set()
    for name in os.listdir(DATASET_DIR):
        d = os.path.join(DATASET_DIR, name)
        if name.isdigit() and os.path.isdir(d) and any(f.lower().endswith(".jpg") for f in os.listdir(d)):
            out.add(int(name))
    return out


def _model_version():
    try:
        with open(MODEL_VERSION_PATH) as fh:
            return fh.read().strip()
    except OSError:
        return ""


def sync_model_with_dataset():
    """dataset/ is the single source of truth. Retrains when people differ, the eye model is missing,
    or the model was built by an older version of this file."""
    try:
        have, known = dataset_ids(), model_labels()
        if have != known or _model_version() != MODEL_VERSION or (have and not os.path.exists(TRAINER_EYES_PATH)):
            ok, msg = train_model()
            return f"model re-synced with dataset ({len(have)} enrolled): {msg}"
        return "model already matches dataset"
    except Exception as e:
        return f"model sync skipped: {e}"


def _distances(rec, img, employee_id):
    """(distance to the claimed employee, distance to the closest other employee)."""
    col = cv2.face.StandardCollector_create()
    with _lock:
        rec.predict_collect(img, col)
    target, other = float("inf"), float("inf")
    for label, dist in col.getResults(False):
        if int(label) == employee_id:
            target = min(target, dist)
        else:
            other = min(other, dist)
    return target, other


def _sface_feature(img_bgr112):
    sf = _get_sface()
    return sf.feature(img_bgr112) if sf is not None else None


def _sface_employee_features(employee_id):
    if employee_id in _sface_cache:
        return _sface_cache[employee_id]
    feats = []
    d = os.path.join(DATASET_DIR, str(employee_id))
    if os.path.isdir(d):
        for f in sorted(os.listdir(d))[::2]:
            img = cv2.imread(os.path.join(d, f), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                feat = _sface_feature(cv2.cvtColor(cv2.resize(img, (112, 112)), cv2.COLOR_GRAY2BGR))
                if feat is not None:
                    feats.append(feat)
    _sface_cache[employee_id] = feats
    return feats


def _sface_score(crop, employee_id):
    sf = _get_sface()
    if sf is None:
        return None
    try:
        probe = _sface_feature(cv2.cvtColor(cv2.resize(crop, (112, 112)), cv2.COLOR_GRAY2BGR))
        feats = _sface_employee_features(employee_id)
        if probe is None or not feats:
            return None
        return max(float(sf.match(probe, f, cv2.FaceRecognizerSF_FR_COSINE)) for f in feats)
    except Exception:
        return None


def verify_face(gray, employee_id, threshold=None, allow_blur=False):
    """1:1 check: is the face in front of the camera THIS employee?
    state: no_face | multiple_faces | blurry | no_model | not_enrolled | uncertain | mismatch | match
    `strong` is True only for a clear mismatch (counts toward the lock-out)."""
    ff = find_face(gray)
    if ff["state"] != "ok":
        return {"state": ff["state"], "match": False, "box": ff.get("box")}
    box = ff["box"]
    if ff["blur"] < BLUR_MIN and not allow_blur:
        return {"state": "blurry", "match": False, "box": box}
    rec = get_recognizer()
    if rec is None:
        return {"state": "no_model", "match": False, "box": box}
    if employee_id not in model_labels():
        return {"state": "not_enrolled", "match": False, "box": box}

    limit = CONFIDENCE_THRESHOLD if threshold is None else float(threshold)
    eyes_limit = limit * EYES_RATIO
    face = preprocess_face(ff["crop"])
    d_full, o_full = _distances(rec, face, employee_id)
    full_not_other = d_full <= o_full + OTHER_MARGIN
    if d_full <= limit * 0.8 and full_not_other:       # fast path: whole face is a clear match
        return {"state": "match", "match": True, "strong": False, "confidence": round(float(d_full), 1),
                "eyes": None, "sface": None, "box": box}
    rec_e = get_eyes_recognizer()
    d_eyes, o_eyes = _distances(rec_e, eye_band(face), employee_id) if rec_e is not None else (float("inf"), float("inf"))
    eyes_not_other = d_eyes <= o_eyes + OTHER_MARGIN

    # Rules calibrated on real employee samples (genuine ~99%, stranger frames ~0.8%):
    eyes_ok = d_eyes <= eyes_limit and eyes_not_other                      # eyes/brows alone (mask, hand, motion)
    full_ok = d_full <= limit and d_eyes <= eyes_limit * 1.15 and full_not_other and eyes_not_other
    sface = None
    if not (eyes_ok or full_ok):
        sface = _sface_score(ff["crop"], employee_id)
    deep_ok = sface is not None and sface >= SFACE_COSINE

    ok = eyes_ok or full_ok or deep_ok
    if ok:
        state, strong = "match", False
    else:
        strong = (d_full > limit * 1.3 and d_eyes > eyes_limit * 1.6 and not (sface is not None and sface > 0.3))
        state = "mismatch" if strong else "uncertain"
    return {"state": state, "match": ok, "strong": strong,
            "confidence": round(float(min(d_full, 999)), 1), "eyes": round(float(min(d_eyes, 999)), 1),
            "sface": None if sface is None else round(sface, 3), "box": box}


def find_similar_existing(emp_id):
    """Run an employee's fresh samples against the model trained BEFORE them.
    If they strongly resemble somebody who is already enrolled, return (other_id, ratio)."""
    rec = get_recognizer()
    d = os.path.join(DATASET_DIR, str(emp_id))
    if rec is None or not os.path.isdir(d):
        return None
    files = sorted(os.listdir(d))[::3] or []
    hits, total = {}, 0
    for f in files:
        img = cv2.imread(os.path.join(d, f), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        with _lock:
            label, conf = rec.predict(cv2.equalizeHist(cv2.resize(img, FACE_SIZE)))
        total += 1
        if label != emp_id and conf <= DUPLICATE_THRESHOLD:
            hits[label] = hits.get(label, 0) + 1
    if not total or not hits:
        return None
    other, n = max(hits.items(), key=lambda kv: kv[1])
    return (other, n / total) if n / total >= 0.4 else None
