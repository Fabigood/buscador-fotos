"""Buscador de fotos por texto, 100 % local (CLIP).

  python buscador.py indexar "D:\\Fotos"
  python buscador.py buscar "atardecer en la playa"
  python buscador.py web
"""
import argparse
import html
import io
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import numpy as np
from PIL import Image, ImageOps

from texto import cargar_textos, coincidencia, leer

try:  # fotos de iPhone (.heic), opcional
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF = True
except ImportError:
    HEIF = False

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"} | ({".heic", ".heif"} if HEIF else set())
INDICE = Path(__file__).parent / "datos" / "indice.npz"
TEXTOS = INDICE.with_name("textos.json")
MODOS = {"todo": "Todo", "texto": "Solo texto", "imagen": "Solo imagen"}
# Los dos modelos comparten el mismo espacio de vectores: uno lee imágenes, el otro texto en 50+ idiomas.
MODELO_IMAGEN = "clip-ViT-B-32"
MODELO_TEXTO = "sentence-transformers/clip-ViT-B-32-multilingual-v1"
LOTE = 32


class Clip:
    """Carga cada modelo solo cuando hace falta."""

    def __init__(self):
        self._modelos = {}
        self._candado = threading.Lock()  # la web atiende en varios hilos

    def _modelo(self, nombre):
        with self._candado:
            if nombre not in self._modelos:
                from sentence_transformers import SentenceTransformer

                self._modelos[nombre] = SentenceTransformer(nombre)
            return self._modelos[nombre]

    def imagenes(self, fotos):
        return self._modelo(MODELO_IMAGEN).encode(fotos, batch_size=LOTE, show_progress_bar=False)

    def texto(self, frase):
        return self._modelo(MODELO_TEXTO).encode([frase], show_progress_bar=False)[0]


def normalizar(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def abrir(ruta, lado):
    """Abre una foto ya girada según el EXIF y reducida."""
    with Image.open(ruta) as img:
        img.draft("RGB", (lado, lado))  # acelera los JPEG grandes
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((lado, lado))
        return img


def cargar(archivo=INDICE):
    """Devuelve {ruta: (firma, vector)}."""
    if not Path(archivo).exists():
        return {}
    with np.load(archivo) as d:
        return {str(r): (str(f), v) for r, f, v in zip(d["rutas"], d["firmas"], d["vectores"])}


def guardar(indice, archivo=INDICE):
    archivo = Path(archivo)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_name("tmp-" + archivo.name)
    np.savez(
        temporal,
        rutas=np.array(list(indice), dtype=str),
        firmas=np.array([f for f, _ in indice.values()], dtype=str),
        vectores=np.array([v for _, v in indice.values()], dtype=np.float32),
    )
    temporal.replace(archivo)


def indexar(carpeta, clip, archivo=INDICE, avisar=print):
    """Añade lo nuevo, rehace lo cambiado y olvida lo borrado dentro de la carpeta."""
    carpeta = Path(carpeta).resolve()
    if not carpeta.is_dir():
        raise SystemExit(f"No existe la carpeta: {carpeta}")
    indice = cargar(archivo)

    actuales = {}
    for ruta in carpeta.rglob("*"):
        if ruta.suffix.lower() in EXTENSIONES and ruta.is_file():
            s = ruta.stat()
            actuales[str(ruta)] = f"{s.st_size}-{s.st_mtime_ns}"

    for ruta in [r for r in indice if Path(r).is_relative_to(carpeta) and r not in actuales]:
        del indice[ruta]

    pendientes = [r for r, f in actuales.items() if r not in indice or indice[r][0] != f]
    avisar(f"{len(actuales)} fotos, {len(pendientes)} por procesar")

    fallidas = 0
    for i in range(0, len(pendientes), LOTE):
        rutas, fotos = [], []
        for r in pendientes[i : i + LOTE]:
            try:
                fotos.append(abrir(r, 448))
                rutas.append(r)
            except Exception as e:  # archivo dañado o formato raro: se salta
                fallidas += 1
                indice.pop(r, None)
                avisar(f"  no se pudo leer {r}: {e}")
        if fotos:
            for r, v in zip(rutas, normalizar(clip.imagenes(fotos))):
                indice[r] = (actuales[r], v)
            guardar(indice, archivo)  # si se interrumpe, no se pierde lo hecho
        avisar(f"  {min(i + LOTE, len(pendientes))}/{len(pendientes)}")

    guardar(indice, archivo)
    avisar(f"Listo. {len(indice)} fotos en el índice, {fallidas} ilegibles.")


def buscar(frase, clip, indice, cuantas=24, textos=None, modo="todo"):
    """Lista de (ruta, nota), de mayor a menor. Lo que coincide por texto va primero."""
    if not indice:
        return []
    rutas = list(indice)
    letras = np.zeros(len(rutas))
    if textos and modo != "imagen":
        letras = np.array([coincidencia(frase, textos.get(r, ("", ""))[1]) for r in rutas])
    notas = letras.copy()
    if modo != "texto":  # el parecido visual (~0,3) solo desempata entre coincidencias de texto
        notas += np.array([indice[r][1] for r in rutas]) @ normalizar(clip.texto(frase))
    orden = [i for i in np.argsort(-notas) if modo != "texto" or letras[i] > 0]
    return [(rutas[i], float(notas[i])) for i in orden[:cuantas]]


PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Buscador de fotos</title>
<style>
body{{font:16px system-ui,sans-serif;margin:0 auto;max-width:1200px;padding:24px;background:#111;color:#eee}}
form{{display:flex;gap:8px;margin-bottom:20px}}
select{{padding:12px;border-radius:8px;border:1px solid #444;background:#1c1c1c;color:inherit;font:inherit}}
input{{flex:1;min-width:0;padding:12px;border-radius:8px;border:1px solid #444;background:#1c1c1c;color:inherit;font:inherit}}
button{{padding:12px 20px;border:0;border-radius:8px;background:#eee;color:#111;font:inherit;cursor:pointer}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px}}
img{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;display:block}}
p{{color:#aaa}}
</style>
<h1>Buscador de fotos</h1>
<form><input name="q" value="{q}" placeholder="atardecer en la playa" autofocus required><select name="m">{modos}</select><button>Buscar</button></form>
<p>{estado}</p><main>{fotos}</main></html>"""


# Las fotos son privadas: ninguna otra web puede incrustarlas ni meter esta página en un marco.
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "private, no-store",
}


def crear_servidor(clip, puerto, indice, textos):
    rutas = list(indice)
    numero = {r: i for i, r in enumerate(rutas)}

    class Manejador(BaseHTTPRequestHandler):
        def responder(self, cuerpo, tipo):
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            for nombre, valor in CABECERAS.items():
                self.send_header(nombre, valor)
            self.end_headers()
            try:
                self.wfile.write(cuerpo)
            except ConnectionError:  # el navegador se fue antes de terminar
                self.close_connection = True

        def do_GET(self):
            # Solo nombres locales: evita que otra web llegue a las fotos cambiando su DNS.
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send_error(403)
            url = urlparse(self.path)
            args = parse_qs(url.query)
            # Otra web solo puede enlazar a la portada, no pedir fotos ni lanzar búsquedas.
            if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and (url.path != "/" or url.query):
                return self.send_error(403)
            if url.path == "/":
                return self.pagina(args.get("q", [""])[0].strip(), args.get("m", ["todo"])[0])
            if url.path in ("/mini", "/foto"):
                return self.imagen(url.path, args)
            self.send_error(404)

        def pagina(self, q, modo):
            modo = modo if modo in MODOS else "todo"
            fotos = ""
            if q:
                for ruta, _ in buscar(q, clip, indice, textos=textos, modo=modo):
                    i = urlencode({"i": numero[ruta]})
                    nombre = html.escape(ruta)
                    fotos += f'<a href="/foto?{i}" target="_blank" title="{nombre}"><img loading="lazy" src="/mini?{i}" alt="{nombre}"></a>'
            estado = f"{len(indice)} fotos indexadas" if indice else "El índice está vacío: ejecuta primero «indexar»."
            if q and not fotos and indice:
                estado += " · ninguna contiene ese texto"
            modos = "".join(f'<option value="{v}"{" selected" if v == modo else ""}>{n}</option>' for v, n in MODOS.items())
            cuerpo = PAGINA.format(q=html.escape(q), estado=estado, fotos=fotos, modos=modos)
            self.responder(cuerpo.encode(), "text/html; charset=utf-8")

        def imagen(self, camino, args):
            # Se pide por número, nunca por ruta: solo salen fotos que están en el índice.
            try:
                i = int(args["i"][0])
                if i < 0:
                    raise IndexError
                ruta = Path(rutas[i])
                if camino == "/foto" and ruta.suffix.lower() not in (".heic", ".heif"):
                    cuerpo, tipo = ruta.read_bytes(), mimetypes.guess_type(ruta.name)[0] or "image/jpeg"
                else:
                    salida = io.BytesIO()
                    abrir(ruta, 440 if camino == "/mini" else 2400).save(salida, "JPEG", quality=85)
                    cuerpo, tipo = salida.getvalue(), "image/jpeg"
            except Exception:  # número inválido, foto borrada, dañada o gigante
                return self.send_error(404)
            self.responder(cuerpo, tipo)

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)


def servir(clip, puerto):
    servidor = crear_servidor(clip, puerto, cargar(), cargar_textos(TEXTOS))
    print(f"Abre http://127.0.0.1:{puerto}  (Ctrl+C para salir)")
    servidor.serve_forever()


def main():
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description="Buscador de fotos por texto, local.")
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("indexar").add_argument("carpeta")
    sub.add_parser("buscar").add_argument("frase")
    sub.add_parser("web").add_argument("--puerto", type=int, default=8765)
    a = p.parse_args()

    clip = Clip()
    if a.orden == "indexar":
        indexar(a.carpeta, clip)
        leer(cargar(), TEXTOS)
    elif a.orden == "buscar":
        for ruta, nota in buscar(a.frase, clip, cargar(), 10, cargar_textos(TEXTOS)):
            print(f"{nota:.3f}  {ruta}")
    else:
        servir(clip, a.puerto)


if __name__ == "__main__":
    main()
