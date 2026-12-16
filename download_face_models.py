"""Optional: download two small OpenCV deep-learning models for even stronger face recognition.

    python download_face_models.py

  * YuNet face detector  (~0.2 MB)  - finds faces at almost any angle, distance and light.
  * SFace face recogniser (~37 MB)  - deep "face fingerprint" matching.

The app works without them (it then uses its built-in multi-angle Haar + eye-band LBPH engine).
When the files exist in the models/ folder they are picked up automatically on the next start.
Needs OpenCV 4.8 or newer (already in requirements.txt).
"""
import os
import sys
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(BASE, "models")
FILES = {
    "face_detection_yunet_2023mar.onnx":
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    "face_recognition_sface_2021dec.onnx":
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
}


def main():
    os.makedirs(MODELS, exist_ok=True)
    for name, url in FILES.items():
        target = os.path.join(MODELS, name)
        if os.path.isfile(target) and os.path.getsize(target) > 100_000:
            print(f"[ok] {name} already present")
            continue
        print(f"[..] downloading {name}")
        tmp = target + ".part"
        try:
            urllib.request.urlretrieve(url, tmp)
            if os.path.getsize(tmp) < 100_000:
                raise RuntimeError("file too small - the download was blocked or redirected")
            os.replace(tmp, target)
            print(f"[ok] saved {target}")
        except Exception as exc:
            if os.path.exists(tmp):
                os.remove(tmp)
            print(f"[!!] could not download {name}: {exc}")
            print(f"     You can download it in a browser from:\n     {url}\n     and put it in {MODELS}")
    try:
        import cv2
        print("OpenCV", cv2.__version__, "- FaceDetectorYN:", hasattr(cv2, "FaceDetectorYN"),
              "FaceRecognizerSF:", hasattr(cv2, "FaceRecognizerSF"))
    except Exception:
        pass
    print("Done. Restart the app (python app.py).")


if __name__ == "__main__":
    sys.exit(main())
