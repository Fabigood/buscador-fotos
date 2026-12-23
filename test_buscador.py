"""Prueba la lógica con un modelo falso (color medio), sin descargar nada.

  python -m unittest
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from buscador import buscar, cargar, indexar
from texto import coincidencia, leer, ocr_windows

COLORES = {"rojo": (255, 0, 0), "verde": (0, 255, 0), "azul": (0, 0, 255)}


class ClipFalso:
    def __init__(self):
        self.procesadas = 0

    def imagenes(self, fotos):
        self.procesadas += len(fotos)
        return [np.asarray(f, dtype=np.float32).mean(axis=(0, 1)) for f in fotos]

    def texto(self, frase):
        return np.array(COLORES[frase], dtype=np.float32)


class PruebaBuscador(unittest.TestCase):
    def test_indexar_buscar_y_actualizar(self):
        with tempfile.TemporaryDirectory() as tmp:
            fotos, indice = Path(tmp) / "fotos", Path(tmp) / "indice.npz"
            (fotos / "sub").mkdir(parents=True)
            for nombre, color in COLORES.items():
                Image.new("RGB", (64, 64), color).save(fotos / "sub" / f"{nombre}.png")
            (fotos / "rota.jpg").write_bytes(b"esto no es una foto")
            clip = ClipFalso()

            indexar(fotos, clip, indice, avisar=lambda _: None)
            self.assertEqual(len(cargar(indice)), 3)
            self.assertTrue(buscar("azul", clip, cargar(indice))[0][0].endswith("azul.png"))

            indexar(fotos, clip, indice, avisar=lambda _: None)
            self.assertEqual(clip.procesadas, 3, "no debe reprocesar lo que no cambió")

            (fotos / "sub" / "rojo.png").unlink()
            indexar(fotos, clip, indice, avisar=lambda _: None)
            self.assertEqual(len(cargar(indice)), 2)

    def test_texto_manda_sobre_imagen(self):
        with tempfile.TemporaryDirectory() as tmp:
            indice = {"azul.png": ("1", np.array([0.6, 0, 0.8])), "factura.png": ("1", np.array([1.0, 0, 0]))}
            archivo = Path(tmp) / "textos.json"
            leer(indice, archivo, ocr=lambda rutas: {r: "Factura número 25" if r == "factura.png" else "" for r in rutas}, avisar=lambda _: None)
            textos = json.loads(archivo.read_text(encoding="utf-8"))
            self.assertEqual(buscar("azul", ClipFalso(), indice, textos=textos)[0][0], "azul.png")
            solo = buscar("azul", ClipFalso(), indice, textos={"factura.png": ["1", "cielo azul"]})
            self.assertEqual(solo[0][0], "factura.png")
            self.assertEqual([r for r, _ in buscar("factura numero", ClipFalso(), indice, textos=textos, modo="texto")], ["factura.png"])

    def test_coincidencia(self):
        self.assertEqual(coincidencia("red", "credencial"), 0)
        self.assertEqual(coincidencia("de la", "de la"), 0)
        self.assertGreater(coincidencia("error de conexión", "ERROR DE CONEXION al servidor"), 1)

    @unittest.skipUnless(sys.platform == "win32", "OCR de Windows")
    def test_ocr_real(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = str(Path(tmp) / "año prueba.png")
            img = Image.new("RGB", (900, 200), "white")
            ImageDraw.Draw(img).text((30, 60), "Factura pendiente 4821", fill="black", font=ImageFont.truetype("arial.ttf", 60))
            img.save(ruta)
            self.assertIn("4821", ocr_windows([ruta])[ruta])

    def test_indice_vacio(self):
        self.assertEqual(buscar("azul", ClipFalso(), {}), [])


if __name__ == "__main__":
    unittest.main()
