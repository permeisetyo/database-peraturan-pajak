"""Baca tanggal penetapan, tanggal pengundangan, nomor Berita/Lembaran Negara, dan ketentuan mulai berlaku
langsung dari PDF naskah. Dipakai bila halaman JDIH tidak memuatnya.

Naskah yang ditandatangani elektronik sering mencetak tanggal pengundangan dan nomor BN dengan "stempel"
yang tidak terbaca pdftotext (keluar sebagai huruf aneh). Untuk halaman itu dipakai OCR (tesseract)."""
import re, subprocess, tempfile, os

BULAN = {'januari': 1, 'februari': 2, 'maret': 3, 'april': 4, 'mei': 5, 'juni': 6, 'juli': 7, 'agustus': 8,
         'september': 9, 'oktober': 10, 'november': 11, 'desember': 12}
TGL = r'(\d{1,2})\s+(' + '|'.join(BULAN) + r')\s+(\d{4})'

def _iso(m):
    return f'{int(m.group(3)):04d}-{BULAN[m.group(2).lower()]:02d}-{int(m.group(1)):02d}' if m else None

def _teks(pdf, hal):
    return subprocess.run(['pdftotext', '-layout', '-f', str(hal), '-l', str(hal), pdf, '-'], capture_output=True, text=True).stdout

def _ocr(pdf, hal, dpi=300):
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['pdftoppm', '-f', str(hal), '-l', str(hal), '-r', str(dpi), '-png', pdf, os.path.join(td, 'p')], check=True)
        png = next(os.path.join(td, f) for f in os.listdir(td) if f.endswith('.png'))
        return subprocess.run(['tesseract', png, '-', '-l', 'ind+eng'], capture_output=True, text=True).stdout

def _ambil(t):
    t1 = re.sub(r'[ \t]+', ' ', t)
    hasil = {}
    m = re.search(r'Ditetapkan di \w+\s+pada tanggal\s+' + TGL, t1, re.I)
    if m: hasil['tgl_ditetapkan'] = _iso(m)
    m = re.search(r'Diundangkan di \w+\s+pada tanggal\s+' + TGL, t1, re.I)
    if m: hasil['tgl_diundangkan'] = _iso(m)
    m = re.search(r'(BERITA|LEMBARAN) NEGARA REPUBLIK INDONESIA TAHUN (\d{4}) NOMOR\s+(\d+)', t1, re.I)
    if m: hasil['dimuat'] = f"{m.group(1).title()} Negara Tahun {m.group(2)} Nomor {m.group(3)}"
    return hasil

def baca(pdf):
    """Kembalikan dict: tgl_ditetapkan, tgl_diundangkan, dimuat, ket_berlaku, tgl_berlaku (yang terbaca saja)."""
    n = int(re.search(r'Pages:\s+(\d+)', subprocess.run(['pdfinfo', pdf], capture_output=True, text=True).stdout).group(1))
    hasil, hal_ttd = {}, None
    for h in range(1, n + 1):
        t = _teks(pdf, h)
        if 'mulai berlaku' in t and 'ket_berlaku' not in hasil:
            m = re.search(r'mulai berlaku pada\s+(tanggal diundangkan|tanggal\s+' + TGL + r')', re.sub(r'\s+', ' ', t), re.I)
            if m:
                hasil['ket_berlaku'] = 'Pada tanggal diundangkan' if 'diundangkan' in m.group(1).lower() else None
                if m.group(2): hasil['tgl_berlaku'] = _iso(re.search(TGL, m.group(1), re.I))
        if re.search(r'Diundangkan di', t):
            hal_ttd = h; hasil.update({k: v for k, v in _ambil(t).items() if v}); break
    if hal_ttd and not (hasil.get('tgl_diundangkan') and hasil.get('dimuat')):
        try:
            for k, v in _ambil(_ocr(pdf, hal_ttd)).items():
                hasil.setdefault(k, v)
            hasil['_ocr'] = True
        except Exception:
            pass
    if hasil.get('ket_berlaku') == 'Pada tanggal diundangkan' and hasil.get('tgl_diundangkan'):
        hasil.setdefault('tgl_berlaku', hasil['tgl_diundangkan'])
    hasil = {k: v for k, v in hasil.items() if v is not None}
    return hasil

if __name__ == '__main__':
    import sys, json
    print(json.dumps(baca(sys.argv[1]), ensure_ascii=False, indent=1))
