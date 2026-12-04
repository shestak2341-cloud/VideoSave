import os, tempfile, shutil
from urllib.parse import urlparse
from flask import Flask, request, send_file, jsonify
from yt_dlp import YoutubeDL
from threading import BoundedSemaphore
app=Flask(__name__, static_folder='static')
slots=BoundedSemaphore(2)
@app.get('/')
def index(): return app.send_static_file('index.html')
@app.post('/download')
def download():
    if os.environ.get('ACCESS_CODE') and request.form.get('code') != os.environ['ACCESS_CODE']: return jsonify(error='Неверный код доступа'),403
    url=request.form.get('url','').strip(); mode=request.form.get('mode','mp4'); quality=request.form.get('quality','720')
    try:
        p=urlparse(url); host=p.hostname or ''
        assert p.scheme=='https' and not p.username and not p.password and p.port in (None,443)
        assert any(host==d or host.endswith('.'+d) for d in ('youtube.com','youtu.be','instagram.com','tiktok.com'))
        assert mode in ('mp4','mp3') and quality in ('360','720','1080','best')
    except Exception: return jsonify(error='Введите корректную HTTPS-ссылку на поддерживаемую платформу'),400
    if not slots.acquire(False): return jsonify(error='Сервер занят. Повторите позже.'),429
    folder=tempfile.mkdtemp()
    try:
        limit='' if quality=='best' else '[height<='+quality+']'
        opts={'outtmpl':folder+'/video.%(ext)s','noplaylist':True,'socket_timeout':20,'retries':1,'max_filesize':200*1024*1024,'match_filter':lambda info, **kw: 'Видео длиннее 20 минут' if (info.get('duration') or 0)>1200 else None,'quiet':True}
        if mode=='mp3': opts.update(format='bestaudio/best',postprocessors=[{'key':'FFmpegExtractAudio','preferredcodec':'mp3','preferredquality':'192'}])
        else: opts.update(format=f'bestvideo{limit}[ext=mp4]+bestaudio[ext=m4a]/best{limit}[ext=mp4]',merge_output_format='mp4')
        with YoutubeDL(opts) as y: y.extract_info(url,download=True)
        path=os.path.join(folder,'video.'+mode)
        if not os.path.isfile(path): raise ValueError('missing output')
        if os.path.getsize(path)>200*1024*1024: raise ValueError('size')
        response=send_file(path,as_attachment=True,download_name='VideoSave.'+mode)
        # Linux keeps the opened file readable after unlinking.
        shutil.rmtree(folder,ignore_errors=True)
        return response
    except Exception:
        return jsonify(error='Не удалось скачать. Возможно, платформа ограничивает доступ, видео слишком большое или формат недоступен.'),422
    finally:
        shutil.rmtree(folder,ignore_errors=True); slots.release()
