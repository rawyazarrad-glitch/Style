#!/usr/bin/env python3
"""Downloads the free fonts and models this skill uses, straight from their official sources.

Run by setup.sh. Safe to run again: files that are already there are skipped.
Each file is checked against the checksum it had when the skill was made; if a source has since
published an update, the new file is kept as long as it loads, and a note is printed.
"""
import hashlib, os, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GF = 'https://raw.githubusercontent.com/google/fonts/main/'

ASSETS = [
    ('fonts/Cairo.ttf', GF + 'ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf', '667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964'),
    ('fonts/Amiri-Bold.ttf', GF + 'ofl/amiri/Amiri-Bold.ttf', 'cfccb794268e7d573d857e6d6a67f89cf8a053e8ffd85dfa0c8ec1bb36fc4827'),
    ('fonts/Amiri-Regular.ttf', GF + 'ofl/amiri/Amiri-Regular.ttf', 'ab391c4147d054c48976e98322ad0eefe1427aa0e0502a12a4c75d80a70cfcd7'),
    ('fonts/ReemKufi.ttf', GF + 'ofl/reemkufi/ReemKufi%5Bwght%5D.ttf', '33ead1986cd48c138c4d906c9e5a6341877268461f97623409a2014de1cd4aa4'),
    ('fonts/ArefRuqaa-Bold.ttf', GF + 'ofl/arefruqaa/ArefRuqaa-Bold.ttf', '247071015b7eefd63f94d6e47949c5d10294ed31bd432f809ba9a219d93f91bb'),
    ('fonts/Inter.ttf', GF + 'ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf', '29160a80ff49ddcab2c97711247e08b1fab27a484a329ce8b813d820dc559031'),
    ('fonts/PlayfairDisplay.ttf', GF + 'ofl/playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf', 'c40f2293766a503bc70cce9e512ef844a4ccb7cbcde792fe2ea31d191917d8d6'),
    ('fonts/PlayfairDisplay-Italic.ttf', GF + 'ofl/playfairdisplay/PlayfairDisplay-Italic%5Bwght%5D.ttf', 'a5e26dc5e2e77fb2803a0bf02fd4f81ee136ec8dea863ccdb0c59a263b21378b'),
    ('fonts/Anton-Regular.ttf', GF + 'ofl/anton/Anton-Regular.ttf', 'a4ba3a92350ebb031da0cb47630ac49eb265082ca1bc0450442f4a83ab947cab'),
    ('fonts/PermanentMarker-Regular.ttf', GF + 'apache/permanentmarker/PermanentMarker-Regular.ttf', '28f82c8a7943cb8e9d599f8554da1d4fc75dbcf69b9885ad6c0611d20c6946c5'),
    ('models/yunet.onnx', 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx',
     '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'),
    ('models/selfie_segmenter.tflite', 'https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_segmenter/float16/latest/selfie_segmenter.tflite',
     '191ac9529ae506ee0beefa6b2c945a172dab9d07d1e802a290a4e4038226658b'),
]

def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def loads(path):
    if path.endswith('.ttf'):
        from PIL import ImageFont
        ImageFont.truetype(path, 20); return True
    if path.endswith('.onnx'):
        import cv2
        cv2.FaceDetectorYN.create(path, '', (320, 320)); return True
    return os.path.getsize(path) > 100_000

def main():
    failed = []
    for rel, url, want in ASSETS:
        path = os.path.join(ROOT, rel)
        if os.path.exists(path) and os.path.getsize(path) > 1000:
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + '.part'
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'style-skill-setup'})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, 'wb') as f:
                f.write(r.read())
            got = sha(tmp)
            if got != want:
                if not loads(tmp): raise ValueError('downloaded file does not load')
                print(f'note: {rel} was updated at its source; using the new version')
            os.replace(tmp, path)
            print(f'got {rel}')
        except Exception as ex:
            if os.path.exists(tmp): os.remove(tmp)
            failed.append(f'{rel} ({ex})')
    if failed:
        print('ASSETS_FAILED: could not download ' + ', '.join(failed) + '. Check the internet connection and run setup again.')
        sys.exit(1)

if __name__ == '__main__':
    main()
