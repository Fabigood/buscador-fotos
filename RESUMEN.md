# Buscador de fotos: resumen

**Qué es:** escribo lo que quiero encontrar y el programa me muestra las imágenes que se parecen. Todo corre en mi PC.

## Cómo funciona
1. **Preparar (una sola vez).** Recorre la carpeta de imágenes, convierte cada imagen en una lista de 512 números y lee su texto con el OCR de Windows.
2. **Buscar.** Mi frase también se convierte en números. El programa calcula cuáles imágenes quedan más cerca.
3. **Mostrar.** Una página web local enseña primero las más parecidas.

## Los tres modos
- **Solo imagen:** lo que se ve ("un mapa").
- **Solo texto:** lo que está escrito en la captura ("error").
- **Todo:** combina los dos.

## La idea matemática
- Cada cosa es un **vector**: una lista de números.
- Se **normaliza** (Pitágoras) para que todos midan 1.
- El **producto punto** da la similitud del coseno: cerca de 1 se parecen, cerca de 0 no.
- El modelo (CLIP) aprendió con millones de pares de foto y frase: acercar los que van juntos y alejar los que no.

## Lo que aprendí
- La IA puede comparar significados, no solo palabras iguales.
- No entrené ningún modelo: usé uno ya hecho.
- Ningún modelo hace todo: CLIP casi no lee, por eso se sumó el OCR.
- Hay que probar con datos reales.
- Es la misma base del RAG.

## Para usarlo
En PowerShell:

```powershell
# desde la carpeta del proyecto
.\.venv\Scripts\python.exe buscador.py web
```

Abrir http://127.0.0.1:8765. Para imágenes nuevas: `.\.venv\Scripts\python.exe buscador.py indexar "$env:USERPROFILE\Pictures"` y reiniciar la web.

**Cuidado:** el texto de las capturas está sin cifrar en la carpeta `datos`. No compartirla.
