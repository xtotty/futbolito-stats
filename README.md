# ⚽ Futbolito Stats

Aplicación web (PWA instalable en el celular) para llevar las estadísticas del
futbolito con tus amigos: goles, asistencias, posiciones, ranking y votación
de MVP por equipo.

## Funciones

- Registro con nombre y PIN de 4 dígitos (cada quien anota lo suyo)
- Posiciones: delantero, mediocampo, defensa, arquero
- Partidos con dos equipos y descripción
- Goles y asistencias por jugador y por partido
- Ranking automático: **2 puntos por gol + 1 punto por asistencia**
- Votación MVP: solo puedes votar por jugadores de tu equipo
- Se puede instalar en el celular como app (PWA)

## Ejecutar en tu PC

```bash
./start.sh
```

Luego abre http://localhost:8000 en el navegador.

Para que tus amigos entren desde sus celulares mientras tu PC está encendida,
averigua tu IP local (`ip addr` o `hostname -I`) y que entren a
`http://TU_IP:8000` (de estar en la misma red wifi).

## Publicar en internet (gratis)

La opción más fácil es [Render.com](https://render.com):

1. Sube este proyecto a GitHub (botón "Add file" → "Upload files" en tu repo).
2. En Render: **New → Web Service → conecta tu repo de GitHub**.
3. Configuración:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `venv/bin/python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
     (o mejor: `pip install -r requirements.txt && uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
     si Render ya crea el entorno)
4. Dale a **Create Web Service** y espera. Te dará una URL tipo
   `https://futbolito-stats.onrender.com` que ya pueden abrir todos.

**Nota:** en el plan gratuito de Render los datos se guardan en un archivo
SQLite que se borra si el servicio se reinicia. Para no perder datos a futuro
se puede migrar a una base de datos gratuita (Neon, Supabase) — pídeselo a tu
programa de confianza. 😄

## Estructura

```
futbol-app/
├── backend/
│   ├── main.py        # API completa (FastAPI + SQLite)
│   └── futbol.db      # base de datos (se crea sola, no subir a GitHub)
├── frontend/
│   ├── index.html     # interfaz
│   ├── app.js         # lógica de la app
│   ├── styles.css     # diseño
│   ├── manifest.webmanifest  # para instalar como PWA
│   ├── sw.js          # service worker (funciona sin internet)
│   └── icons/         # iconos de la app
├── requirements.txt
├── start.sh
└── README.md
```

## API (resumen)

| Método | Ruta | Descripción |
|--------|------|-------------|
| POST | /api/register | Crear cuenta (name, pin, position) |
| POST | /api/login | Entrar (name, pin) |
| GET | /api/me | Mis estadísticas |
| GET | /api/players | Lista de jugadores |
| GET | /api/ranking | Ranking por puntos |
| GET/POST | /api/matches | Listar / crear partidos |
| GET | /api/matches/{id} | Detalle de un partido |
| PUT | /api/matches/{id}/players | Anotar jugador (equipo, goles, asistencias) |
| DELETE | /api/matches/{id}/players/{uid} | Quitar jugador del partido |
| POST | /api/matches/{id}/vote | Votar MVP (solo de tu equipo) |