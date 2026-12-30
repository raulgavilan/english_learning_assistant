# English Learning Assistant

Aplicación web para practicar inglés con tus propias lecciones. Cargás una lección en un archivo de texto, traducís del español al inglés y la IA corrige tus respuestas con una explicación en español.

La hice para practicar lo que estudio en mi curso de inglés.

![Práctica de oraciones](docs/practica.png)

![Progreso por oración](docs/progreso.png)

## Funciones

- Corrección con IA que acepta cualquier traducción natural, no solo la de la lección
- Reglas por lección, por ejemplo: usar "much" o "many"
- Orden de práctica: primero lo nuevo y después lo que peor te sale
- Notas personales, historial y progreso de cada lección
- Edición de lecciones y ejercicios desde la aplicación

## Cómo corrige

1. Las respuestas se envían a OpenAI en una sola llamada, junto con las reglas de la lección.
2. El resultado llega con un formato fijo, validado con Pydantic.
3. Si la llamada falla o falta una respuesta, no se guarda nada y podés intentar de nuevo.

La nota de cada ejercicio usa los últimos tres intentos, y el más reciente vale más.

## Tecnologías

Python 3.12, Streamlit, SQLAlchemy, PostgreSQL, OpenAI, Pydantic y pytest.

## Instalación

Necesitás Python 3.12, PostgreSQL y una clave de la API de OpenAI, que tiene costo por uso.

```bash
createdb english
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Completá tus datos en `.env` y ejecutá:

```bash
streamlit run app.py
```

Las tablas se crean solas la primera vez. Para probar, cargá `leccion_ejemplo.txt`.

## Formato de una lección

```text
[LESSON]
Much and many

[CONSTRAINTS]
Use "much" or "many".

[VOCABULARY]
Water : Agua

[SENTENCES]
I have many friends. : Tengo muchos amigos.
```

Cada línea va como `inglés : español`. Con ` / ` separás varias respuestas válidas.

## Pruebas

```bash
pytest
```

Usan un cliente simulado, así que no gastan créditos de la API.

## En desarrollo

- Pestañas de preguntas y pronunciación
- Confirmar las respuestas nuevas antes de aceptarlas
- Separar `app.py` en módulos

## Autor

Raúl Gavilán · [GitHub](https://github.com/raulgavilan) · [LinkedIn](https://www.linkedin.com/in/raul-gavilan-13747539a/)
