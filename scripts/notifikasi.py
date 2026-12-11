"""Kirim notifikasi lewat Telegram dan/atau email. Rahasia diambil dari environment (GitHub Secrets)."""
import os, smtplib, requests
from email.mime.text import MIMEText

def kirim(judul, isi):
    terkirim = []
    tok, chat = os.getenv('TELEGRAM_TOKEN'), os.getenv('TELEGRAM_CHAT_ID')
    if tok and chat:
        teks = (judul + '\n\n' + isi)[:4000]
        r = requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', data={'chat_id': chat, 'text': teks, 'disable_web_page_preview': 'true'}, timeout=30)
        r.raise_for_status(); terkirim.append('telegram')
    host, ke = os.getenv('SMTP_HOST'), os.getenv('EMAIL_KE')
    if host and ke:
        msg = MIMEText(isi, 'plain', 'utf-8'); msg['Subject'] = judul
        msg['From'] = os.getenv('SMTP_USER', ke); msg['To'] = ke
        with smtplib.SMTP_SSL(host, int(os.getenv('SMTP_PORT', '465')), timeout=30) as s:
            s.login(os.getenv('SMTP_USER', ''), os.getenv('SMTP_PASS', '')); s.send_message(msg)
        terkirim.append('email')
    if not terkirim:
        print('[notifikasi] tidak ada saluran yang diatur; pesan hanya dicetak:\n' + judul + '\n' + isi)
    return terkirim
