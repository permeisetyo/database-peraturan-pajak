"""Mengganti teks pasal yang terbukti tertukar dengan naskah resmi JDIH Kemenkeu.

Daftar di data/naskah_ganti.json: id peraturan, alamat naskah resmi, dan frasa 'cek' yang wajib ada di naskah
(pengaman agar tidak menimpa dengan naskah yang salah). Yang sudah berhasil diberi tanda 'selesai'.
"""
import json, os, re, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jdih, lengkapi
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAFTAR = os.path.join(ROOT, 'data', 'naskah_ganti.json')
PASAL = os.path.join(ROOT, 'data', 'pasal')

def teks_html(isi):
    soup = BeautifulSoup(isi, 'html.parser')
    for t in soup(['script', 'style']): t.decompose()
    for br in soup.find_all(['br', 'p', 'tr', 'div', 'li']): br.append('\n')
    t = soup.get_text(' ')
    t = re.sub(r'[ \t\xa0|]+', ' ', t)
    t = re.sub(r' *\n[ \n]*', '\n', t)
    return t.strip()

def main():
    daftar = json.load(open(DAFTAR, encoding='utf8'))
    tamb = lengkapi.muat(lengkapi.TAMBAHAN, {})
    n = 0
    for it in daftar:
        if it.get('selesai'): continue
        try:
            r = jdih.ambil(it['url']); r.raise_for_status()
        except Exception as e:
            print('  ! gagal unduh', it['kode'], e); continue
        if r.content[:5] == b'%PDF-':
            txt, ocr = lengkapi.teks_pdf(r.content); sumber = 'ocr' if ocr else 'pdf'
        else:
            r.encoding = r.encoding or 'utf-8'
            if r.encoding.lower() in ('iso-8859-1', 'ascii'): r.encoding = r.apparent_encoding or 'windows-1252'
            txt, sumber = teks_html(r.text), 'html'
        if it['cek'].lower() not in txt.lower():
            print('  ! frasa cek tidak ditemukan, dilewati', it['kode']); continue
        ps = lengkapi.pecah_teks(txt)
        if not ps:
            print('  ! tidak bisa dipecah', it['kode']); continue
        lengkapi.simpan(os.path.join(PASAL, f"{it['id']}.json"), [dict(x, peraturan_id=it['id']) for x in ps])
        tamb[str(it['id'])] = {'sumber': sumber, 'naskah': it['url'], 'diganti': it.get('catatan')}
        it['selesai'] = dt.date.today().isoformat(); n += 1
        print(f"  + {it['kode']}: {len(ps)} pasal dari {sumber}")
    lengkapi.simpan(lengkapi.TAMBAHAN, tamb)
    json.dump(daftar, open(DAFTAR, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'Naskah diganti: {n}')

if __name__ == '__main__':
    main()
