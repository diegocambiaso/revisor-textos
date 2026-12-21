"""Auditor CLI de estilo para archivos Markdown (.md) y de texto (.txt)."""

import argparse
import math
from pathlib import Path
import re
import sys

EXTENSIONES_ADMITIDAS = {".md", ".txt"}
PATRON_PALABRA = re.compile(r"\b[^\W_]+\b", re.UNICODE)
PATRON_LETRAS = re.compile(r"[^\W\d_]+", re.UNICODE)
PATRON_DOS_PUNTOS = re.compile(r": +([A-ZÁÉÍÓÚÜÑ][^\W\d_]*)", re.UNICODE)
PATRON_ENCABEZADO_MD = re.compile(r"^\s*(#{1,3})\s+(.+?)\s*$")
PATRON_ORACION = re.compile(r".+?(?:[.!?…]+(?=\s|$)|$)")
PATRON_LISTA_MD = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _es_delimitador_codigo(linea: str) -> bool:
    """Indica si una línea abre o cierra un bloque de código cercado."""
    return linea.lstrip().startswith(("```", "~~~"))


def _iterar_lineas_fuera_de_codigo(texto: str):
    """Genera pares (numero_linea, linea) omitiendo bloques de código cercados."""
    en_bloque_codigo = False
    for numero_linea, linea in enumerate(texto.splitlines(), start=1):
        if _es_delimitador_codigo(linea):
            en_bloque_codigo = not en_bloque_codigo
            continue
        if not en_bloque_codigo:
            yield numero_linea, linea


def _extraer_fragmento(linea: str, inicio: int, fin: int, radio: int = 30) -> str:
    """Recorta una línea alrededor de un hallazgo para mostrar contexto legible."""
    longitud = len(linea)
    recorte_inicio = max(0, inicio - radio)
    recorte_fin = min(longitud, fin + radio)
    if recorte_inicio == 0 and recorte_fin == longitud:
        return linea.strip()

    fragmento = linea[recorte_inicio:recorte_fin].strip()
    prefijo = "..." if recorte_inicio > 0 else ""
    sufijo = "..." if recorte_fin < longitud else ""
    return f"{prefijo}{fragmento}{sufijo}"


def _resumir_texto(texto: str, limite: int = 80) -> str:
    """Normaliza espacios y acorta un texto largo para el informe."""
    normalizado = " ".join(texto.split())
    if len(normalizado) <= limite:
        return normalizado
    return f"{normalizado[: limite - 3].rstrip()}..."


def _agrupar_bloques_texto(texto: str) -> list[list[tuple[int, str]]]:
    """Agrupa líneas de prosa en bloques separados por blancos, títulos o listas."""
    bloques: list[list[tuple[int, str]]] = []
    bloque_actual: list[tuple[int, str]] = []

    for numero_linea, linea in _iterar_lineas_fuera_de_codigo(texto):
        limpia = linea.strip()
        if not limpia:
            if bloque_actual:
                bloques.append(bloque_actual)
                bloque_actual = []
            continue

        if limpia.startswith("#"):
            if bloque_actual:
                bloques.append(bloque_actual)
                bloque_actual = []
            bloques.append([(numero_linea, limpia)])
            continue

        if PATRON_LISTA_MD.match(linea):
            if bloque_actual:
                bloques.append(bloque_actual)
            bloque_actual = [(numero_linea, limpia)]
            continue

        bloque_actual.append((numero_linea, limpia))

    if bloque_actual:
        bloques.append(bloque_actual)

    return bloques


def _obtener_linea_de_posicion(
    posiciones_lineas: list[tuple[int, int]], posicion: int
) -> int:
    """Devuelve el número de línea que contiene el desplazamiento dado."""
    numero_linea = posiciones_lineas[0][1]
    for offset_inicio, linea in posiciones_lineas:
        if offset_inicio > posicion:
            break
        numero_linea = linea
    return numero_linea


def contar_palabras(texto: str) -> int:
    """Devuelve la cantidad total de palabras presentes en el texto."""
    return len(PATRON_PALABRA.findall(texto))


def tiempo_lectura_minutos(total_palabras: int, ppm: int = 200) -> int:
    """Calcula el tiempo estimado de lectura redondeado hacia arriba."""
    if ppm <= 0:
        raise ValueError("Las palabras por minuto deben ser mayores que cero.")
    if total_palabras <= 0:
        return 0
    return max(1, math.ceil(total_palabras / ppm))


def revisar_dos_puntos(texto: str) -> list[dict[str, object]]:
    """Detecta posibles mayúsculas tras ': ' fuera de bloques de código."""
    hallazgos: list[dict[str, object]] = []
    for numero_linea, linea in _iterar_lineas_fuera_de_codigo(texto):
        for coincidencia in PATRON_DOS_PUNTOS.finditer(linea):
            hallazgos.append(
                {
                    "linea": numero_linea,
                    "fragmento": _extraer_fragmento(
                        linea, coincidencia.start(), coincidencia.end()
                    ),
                }
            )
    return hallazgos


def revisar_encabezados_md(texto: str) -> list[dict[str, object]]:
    """Detecta encabezados #, ## y ### con posible uso de Title Case."""
    hallazgos: list[dict[str, object]] = []
    for numero_linea, linea in _iterar_lineas_fuera_de_codigo(texto):
        coincidencia = PATRON_ENCABEZADO_MD.match(linea)
        if not coincidencia:
            continue

        titulo = re.sub(r"\s+#+\s*$", "", coincidencia.group(2))
        palabras = PATRON_LETRAS.findall(titulo)
        cantidad = sum(
            1 for palabra in palabras if len(palabra) >= 4 and palabra[0].isupper()
        )
        if cantidad >= 3:
            hallazgos.append(
                {
                    "linea": numero_linea,
                    "encabezado": linea.strip(),
                    "palabras_mayuscula": cantidad,
                }
            )
    return hallazgos


def revisar_frases_largas(texto: str, max_palabras: int = 35) -> list[dict[str, object]]:
    """Detecta oraciones que superan el máximo de palabras permitido."""
    if max_palabras <= 0:
        raise ValueError("El máximo de palabras por frase debe ser mayor que cero.")

    hallazgos: list[dict[str, object]] = []
    for bloque in _agrupar_bloques_texto(texto):
        partes: list[str] = []
        posiciones_lineas: list[tuple[int, int]] = []
        offset = 0

        for numero_linea, contenido in bloque:
            posiciones_lineas.append((offset, numero_linea))
            partes.append(contenido)
            offset += len(contenido) + 1

        texto_bloque = " ".join(partes)
        for coincidencia in PATRON_ORACION.finditer(texto_bloque):
            oracion = coincidencia.group(0)
            total = contar_palabras(oracion)
            if total <= max_palabras:
                continue

            desplazamiento_texto = len(oracion) - len(oracion.lstrip())
            posicion_inicio = coincidencia.start() + desplazamiento_texto
            linea_inicio = _obtener_linea_de_posicion(posiciones_lineas, posicion_inicio)
            hallazgos.append(
                {
                    "linea": linea_inicio,
                    "palabras": total,
                    "fragmento": _resumir_texto(oracion),
                }
            )
    return hallazgos


def validar_ruta(ruta: str | Path) -> Path:
    """Valida que la ruta exista, sea un archivo y tenga extensión admitida."""
    camino = Path(ruta)
    if not camino.exists():
        raise FileNotFoundError(f"Error: el archivo '{camino}' no existe.")
    if not camino.is_file():
        raise ValueError(f"Error: la ruta '{camino}' no corresponde a un archivo.")

    extension = camino.suffix.lower()
    if extension not in EXTENSIONES_ADMITIDAS:
        etiqueta = extension or "(sin extensión)"
        raise ValueError(
            f"Error: extensión '{etiqueta}' no admitida. "
            "Solo se permiten archivos .md y .txt."
        )
    return camino


def formatear_informe(
    ruta: Path,
    total_palabras: int,
    minutos_lectura: int,
    hallazgos_dos_puntos: list[dict[str, object]],
    hallazgos_encabezados: list[dict[str, object]],
    hallazgos_frases: list[dict[str, object]],
    max_palabras: int = 35,
) -> str:
    """Construye un informe de auditoría legible en español."""
    lineas = [
        f"Informe de auditoría: {ruta}",
        f"Palabras totales: {total_palabras}",
        f"Tiempo estimado de lectura: {minutos_lectura} min",
        "",
        "Posibles alertas de mayúscula tras dos puntos (revisar si es nombre propio):",
    ]

    if hallazgos_dos_puntos:
        for hallazgo in hallazgos_dos_puntos:
            lineas.append(f"- Línea {hallazgo['linea']}: {hallazgo['fragmento']}")
    else:
        lineas.append("- Sin hallazgos.")

    lineas.append("")
    lineas.append("Alertas de encabezados Markdown (posible Title Case):")
    if hallazgos_encabezados:
        for hallazgo in hallazgos_encabezados:
            lineas.append(
                f"- Línea {hallazgo['linea']}: {hallazgo['encabezado']} "
                f"({hallazgo['palabras_mayuscula']} palabras de 4+ letras en mayúscula inicial)"
            )
    else:
        lineas.append("- Sin hallazgos.")

    lineas.append("")
    lineas.append(f"Alertas de frases largas (más de {max_palabras} palabras):")
    if hallazgos_frases:
        for hallazgo in hallazgos_frases:
            lineas.append(
                f"- Línea {hallazgo['linea']}: {hallazgo['palabras']} palabras - "
                f"\"{hallazgo['fragmento']}\""
            )
    else:
        lineas.append("- Sin hallazgos.")

    total_alertas = (
        len(hallazgos_dos_puntos) + len(hallazgos_encabezados) + len(hallazgos_frases)
    )
    lineas.append("")
    lineas.append(f"Total de alertas detectadas: {total_alertas}")
    return "\n".join(lineas)


def auditar_archivo(ruta: str | Path) -> str:
    """Ejecuta todas las revisiones sobre un archivo y devuelve el informe."""
    camino = validar_ruta(ruta)
    try:
        contenido = camino.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(
            f"Error: no se pudo leer '{camino}' como texto UTF-8."
        ) from error

    total_palabras = contar_palabras(contenido)
    minutos_lectura = tiempo_lectura_minutos(total_palabras)
    hallazgos_dos_puntos = revisar_dos_puntos(contenido)
    hallazgos_encabezados = revisar_encabezados_md(contenido)
    hallazgos_frases = revisar_frases_largas(contenido)

    return formatear_informe(
        ruta=camino,
        total_palabras=total_palabras,
        minutos_lectura=minutos_lectura,
        hallazgos_dos_puntos=hallazgos_dos_puntos,
        hallazgos_encabezados=hallazgos_encabezados,
        hallazgos_frases=hallazgos_frases,
    )


def construir_parser() -> argparse.ArgumentParser:
    """Crea el parser de argumentos para la línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Auditor CLI de estilo para archivos .md y .txt."
    )
    parser.add_argument(
        "archivo",
        help="Ruta del archivo Markdown (.md) o de texto (.txt) que se desea auditar.",
    )
    return parser


def main(argumentos: list[str] | None = None) -> int:
    """Punto de entrada del programa CLI."""
    parser = construir_parser()
    opciones = parser.parse_args(argumentos)
    try:
        informe = auditar_archivo(opciones.archivo)
    except (FileNotFoundError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 1

    print(informe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
