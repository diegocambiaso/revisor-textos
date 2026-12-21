# Guía para agentes (`revisor-textos`)

## Proyecto
- Auditor CLI en Python para archivos `.md` y `.txt`.
- Usar únicamente la librería estándar de Python (sin dependencias externas).

## Estilo de código
- Escribir funciones pequeñas, claras y con una sola responsabilidad.
- Usar nombres de funciones, variables y mensajes de error en español.

## Pruebas
- Toda funcionalidad nueva debe incluir pruebas unitarias con `unittest` en archivos `test_*.py`.
- Verificar siempre los cambios ejecutando:
  ```bash
  python -m unittest discover -v
  ```

## Seguridad
- No incluir secretos, credenciales, tokens ni archivos `.env` en el repositorio.

## Git
- Respetar estrictamente el alcance solicitado sin modificar archivos fuera de tarea.
- No ejecutar `git commit` ni `git push`.
