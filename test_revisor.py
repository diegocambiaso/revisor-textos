"""Pruebas unitarias para el auditor CLI de estilo en revisor.py."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import revisor


class TestConteoYLectura(unittest.TestCase):
    def test_contar_palabras_casos_basicos(self) -> None:
        self.assertEqual(revisor.contar_palabras(""), 0)
        self.assertEqual(revisor.contar_palabras("... --- ¡!"), 0)
        self.assertEqual(revisor.contar_palabras("Hola mundo en español niño."), 5)
        self.assertEqual(revisor.contar_palabras("# Título\n- Uno\n- Dos"), 3)

    def test_tiempo_lectura_minutos(self) -> None:
        self.assertEqual(revisor.tiempo_lectura_minutos(0), 0)
        self.assertEqual(revisor.tiempo_lectura_minutos(1), 1)
        self.assertEqual(revisor.tiempo_lectura_minutos(200), 1)
        self.assertEqual(revisor.tiempo_lectura_minutos(201), 2)
        self.assertEqual(revisor.tiempo_lectura_minutos(300, ppm=100), 3)

    def test_tiempo_lectura_ppm_invalido(self) -> None:
        with self.assertRaises(ValueError):
            revisor.tiempo_lectura_minutos(100, ppm=0)
        with self.assertRaises(ValueError):
            revisor.tiempo_lectura_minutos(100, ppm=-50)


class TestRevisarDosPuntos(unittest.TestCase):
    def test_detecta_mayuscula_tras_dos_puntos(self) -> None:
        texto = "Primera línea.\nNota: Importante revisar.\nEjemplo: Árbol antiguo."
        hallazgos = revisor.revisar_dos_puntos(texto)

        self.assertEqual(len(hallazgos), 2)
        self.assertEqual(hallazgos[0]["linea"], 2)
        self.assertIn("Nota: Importante", hallazgos[0]["fragmento"])
        self.assertEqual(hallazgos[1]["linea"], 3)
        self.assertIn("Ejemplo: Árbol", hallazgos[1]["fragmento"])

    def test_ignora_casos_negativos_y_bloques_codigo(self) -> None:
        texto = (
            "Nota: importante revisar.\n"
            "Año: 2026.\n"
            "Enlace: https://Ejemplo.com\n"
            "```Python: Ejemplo\n"
            "Clave: Valor\n"
            "```\n"
        )
        hallazgos = revisor.revisar_dos_puntos(texto)
        self.assertEqual(hallazgos, [])


class TestRevisarEncabezadosMd(unittest.TestCase):
    def test_detecta_encabezados_title_case(self) -> None:
        texto = (
            "# Guía Completa Para Revisar Textos\n"
            "## Buenas Prácticas De Redacción Clara\n"
            "### Revisión Final Antes Publicar\n"
        )
        hallazgos = revisor.revisar_encabezados_md(texto)

        self.assertEqual(len(hallazgos), 3)
        self.assertEqual([h["linea"] for h in hallazgos], [1, 2, 3])
        self.assertEqual(hallazgos[0]["palabras_mayuscula"], 5)
        self.assertEqual(hallazgos[1]["palabras_mayuscula"], 4)
        self.assertEqual(hallazgos[2]["palabras_mayuscula"], 4)

    def test_ignora_oracion_normal_nivel_cuatro_y_codigo(self) -> None:
        texto = (
            "## Guía práctica para revisar textos\n"
            "### Cómo usar Python hoy\n"
            "#### Cuatro Palabras Largas Aquí\n"
            "```bash\n"
            "# Comentario En Bloque Código\n"
            "```\n"
        )
        hallazgos = revisor.revisar_encabezados_md(texto)
        self.assertEqual(hallazgos, [])


class TestRevisarFrasesLargas(unittest.TestCase):
    def test_detecta_frase_sobre_el_limite(self) -> None:
        frase_larga = " ".join(["palabra"] * 36) + "."
        texto = f"Corta.\n\n{frase_larga}"
        hallazgos = revisor.revisar_frases_largas(texto, max_palabras=35)

        self.assertEqual(len(hallazgos), 1)
        self.assertEqual(hallazgos[0]["linea"], 3)
        self.assertEqual(hallazgos[0]["palabras"], 36)

    def test_no_detecta_frases_cortas_ni_exactamente_en_el_limite(self) -> None:
        frase_exacta = " ".join(["termino"] * 35) + "."
        texto = f"Esta es corta. Otra frase breve.\n\n{frase_exacta}"
        hallazgos = revisor.revisar_frases_largas(texto, max_palabras=35)
        self.assertEqual(hallazgos, [])

    def test_detecta_frase_larga_multilinea_en_su_linea_inicial(self) -> None:
        linea_1 = " ".join(["uno"] * 20)
        linea_2 = " ".join(["dos"] * 16) + "."
        texto = f"Inicio.\n\n{linea_1}\n{linea_2}"
        hallazgos = revisor.revisar_frases_largas(texto, max_palabras=35)

        self.assertEqual(len(hallazgos), 1)
        self.assertEqual(hallazgos[0]["linea"], 3)
        self.assertEqual(hallazgos[0]["palabras"], 36)

    def test_no_divide_decimales_ni_nombres_de_archivo(self) -> None:
        texto = (
            "Usamos versión 3.13 y revisamos archivo.md "
            + " ".join(["dato"] * 30)
            + "."
        )
        hallazgos = revisor.revisar_frases_largas(texto, max_palabras=35)
        self.assertEqual(len(hallazgos), 1)
        self.assertEqual(hallazgos[0]["palabras"], 38)

    def test_max_palabras_invalido(self) -> None:
        with self.assertRaises(ValueError):
            revisor.revisar_frases_largas("Texto.", max_palabras=0)


class TestAuditarArchivoYCli(unittest.TestCase):
    def test_auditar_md_con_hallazgos_y_cli_exitoso(self) -> None:
        contenido = (
            "# Guía Completa Para Revisar Textos\n\n"
            "Nota: Importante validar siempre.\n\n"
            + " ".join(["palabra"] * 36)
            + ".\n"
        )
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "articulo.md"
            ruta.write_text(contenido, encoding="utf-8")

            informe = revisor.auditar_archivo(ruta)
            self.assertIn("Informe de auditoría:", informe)
            self.assertIn("nombre propio", informe)
            self.assertIn("Title Case", informe)
            self.assertIn("36 palabras", informe)

            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = revisor.main([str(ruta)])
            self.assertEqual(codigo, 0)
            self.assertIn("Informe de auditoría:", salida.getvalue())

    def test_auditar_txt_sin_alertas(self) -> None:
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "nota.txt"
            ruta.write_text("Este texto es breve y claro.\n", encoding="utf-8")

            informe = revisor.auditar_archivo(ruta)
            self.assertEqual(informe.count("Sin hallazgos."), 3)
            self.assertIn("Total de alertas detectadas: 0", informe)

    def test_error_archivo_inexistente(self) -> None:
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "no_existe.md"
            with self.assertRaises(FileNotFoundError):
                revisor.auditar_archivo(ruta)

            errores = io.StringIO()
            with contextlib.redirect_stderr(errores):
                codigo = revisor.main([str(ruta)])
            self.assertNotEqual(codigo, 0)
            self.assertIn("no existe", errores.getvalue())

    def test_error_extension_no_admitida(self) -> None:
        with tempfile.TemporaryDirectory() as carpeta:
            ruta_py = Path(carpeta) / "script.py"
            ruta_py.write_text("print('hola')\n", encoding="utf-8")
            ruta_sin_ext = Path(carpeta) / "ARCHIVO"
            ruta_sin_ext.write_text("hola\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                revisor.auditar_archivo(ruta_py)
            with self.assertRaises(ValueError):
                revisor.auditar_archivo(ruta_sin_ext)

            errores = io.StringIO()
            with contextlib.redirect_stderr(errores):
                codigo = revisor.main([str(ruta_py)])
            self.assertNotEqual(codigo, 0)
            self.assertIn("no admitida", errores.getvalue())


if __name__ == "__main__":
    unittest.main()
