# YouTube → MP3 em lote (128 kbps)

App web local: colas vários links, converte-os em paralelo (3 de cada vez) e descarregas cada MP3 ou tudo num ZIP.

## Requisitos
- Python 3.9+
- ffmpeg
  - Windows: `winget install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

## Instalar e correr
```bash
pip install -r requirements.txt
python app.py
```
Abre http://127.0.0.1:5000

## Notas
- Os ficheiros ficam em `downloads/<id>/`. Apaga a pasta quando quiseres.
- Se começar a falhar com erros do YouTube, atualiza o yt-dlp: `pip install -U yt-dlp`
  (o YouTube muda com frequência e o yt-dlp acompanha).
- Links de playlist: só é descarregado o vídeo indicado (`noplaylist`).
