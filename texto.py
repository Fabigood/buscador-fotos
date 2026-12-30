"""Texto dentro de las imágenes: lo lee (OCR de Windows) y lo compara con la búsqueda."""
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

GUION = Path(__file__).parent / "ocr.ps1"
TANDA = 200
VACIAS = set("de la el los las un una unos unas en y o a con por para del al que mi su es se lo".split())


def ocr_windows(rutas):
    """{ruta: texto} de cada imagen."""
    with tempfile.TemporaryDirectory() as tmp:
        lista = Path(tmp) / "rutas.txt"
        lista.write_text("\n".join(rutas), encoding="utf-8")
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", str(GUION), "-Lista", str(lista)],
            capture_output=True,
            encoding="utf-8",
        )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "falló el OCR")
    lineas = (json.loads(x) for x in r.stdout.split("\n") if x.startswith("{"))
    return {d["r"]: d["t"] for d in lineas}


def cargar_textos(archivo):
    """{ruta: [firma, texto]}."""
    archivo = Path(archivo)
    return json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}


def leer(indice, archivo, ocr=ocr_windows, avisar=print):
    """Lee el texto de lo que aún no se ha leído o cambió, y olvida lo que salió del índice."""
    archivo = Path(archivo)
    textos = {r: v for r, v in cargar_textos(archivo).items() if r in indice}
    pendientes = [r for r, (firma, _) in indice.items() if r not in textos or textos[r][0] != firma]
    avisar(f"{len(pendientes)} imágenes por leer (texto)")

    def guardar():
        archivo.parent.mkdir(parents=True, exist_ok=True)
        temporal = archivo.with_name("tmp-" + archivo.name)
        temporal.write_text(json.dumps(textos, ensure_ascii=False), encoding="utf-8")
        temporal.replace(archivo)

    for i in range(0, len(pendientes), TANDA):
        tanda = pendientes[i : i + TANDA]
        for ruta, texto in ocr(tanda).items():
            textos[ruta] = [indice[ruta][0], texto]
        guardar()
        avisar(f"  {i + len(tanda)}/{len(pendientes)}")
    guardar()


def plano(s):
    """Minúsculas y sin tildes, porque el OCR a veces las pierde."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def coincidencia(frase, texto):
    """0 si no coincide; hasta 1 según las palabras halladas, y 0,5 más si la frase aparece seguida."""
    frase, texto = plano(frase).strip(), plano(texto)
    palabras = [p for p in re.findall(r"\w+", frase) if p not in VACIAS and len(p) > 1]
    if not palabras:
        return 0.0
    # Al inicio de palabra: «red» no debe coincidir dentro de «credencial».
    parte = sum(bool(re.search(r"\b" + re.escape(p), texto)) for p in palabras) / len(palabras)
    if parte < 0.5:
        return 0.0
    return parte + (0.5 if len(palabras) > 1 and frase in " ".join(texto.split()) else 0.0)
