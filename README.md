# Buscador de fotos

Buscador local de imágenes: escribes en español y muestra las que más se parecen (CLIP) o las que contienen ese texto (OCR de Windows). Las fotos no salen de tu PC.

## Requisitos

Windows 11 y Python. La primera ejecución descarga los modelos (cerca de 1,2 GB).

## Uso

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe buscador.py indexar "$env:USERPROFILE\Pictures"
.\.venv\Scripts\python.exe buscador.py web
```

Abre http://127.0.0.1:8765. Pruebas: `.\.venv\Scripts\python.exe -m unittest`.

La carpeta `datos/` guarda sin cifrar el texto leído de tus imágenes. No la subas ni la compartas.
