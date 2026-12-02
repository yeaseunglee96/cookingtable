import sys, json, cv2
d = json.load(open(sys.argv[1], encoding='utf8')); base = sys.argv[2]
det = cv2.QRCodeDetector(); aru = cv2.QRCodeDetectorAruco()
def dec(path):
    img = cv2.imread(path)
    img = cv2.copyMakeBorder(img, 40, 40, 40, 40, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    t = det.detectAndDecode(img)[0] or aru.detectAndDecode(img)[0]
    return t
for name, dev in d['devices'].items():
    p = dev['pages'].get('/app/', {})
    if p.get('qr_expected'): print(name, 'app QR', dec(f"{base}/{name}_qr.png") == p['qr_expected'], p['qr_expected'])
    r = dev.get('receipt') or {}
    if r.get('qr'): print(name, 'participate QR', dec(f"{base}/{name}_participate_qr.png") == r['qr_expected'], r['qr_expected'])
