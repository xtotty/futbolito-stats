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

La app corre en dos modos según la variable de entorno `DATABASE_URL`:

- **Sin `DATABASE_URL`** → usa SQLite local (`backend/futbol.db`), ideal para probar.
- **Con `DATABASE_URL`** → usa PostgreSQL (Neon), ideal para producción.

### Paso 1: Base de datos (Neon)

1. Crea cuenta gratis en [neon.tech](https://neon.tech) (puedes registrarte con GitHub).
2. Crea un proyecto y copia la **cadena de conexión** que empieza con `postgresql://`.

### Paso 2: Hosting (Render)

1. El código ya está en GitHub: `xtotty/futbolito-stats`.
2. En [render.com](https://render.com): **New → Web Service → conecta el repo**.
3. Configuración:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Instance type:** Free
4. En **Environment Variables** agrega:
   - `DATABASE_URL` = la cadena de conexión de Neon
5. **Create Web Service** y espera el deploy. Te dará una URL tipo
   `https://futbolito-stats.onrender.com`.

### Paso 3: Instalar en el celular

- **iPhone:** abre la URL en Safari → botón Compartir → "Agregar a Pantalla de Inicio".
- **Android:** abre la URL en Chrome → menú → "Instalar aplicación" (o el banner de instalación).

**Nota:** en el plan gratuito de Render el servicio "duerme" tras 15 minutos sin
uso; la primera carga después de eso tarda ~30-60 segundos en despertar. Los
datos viven en Neon, así que nunca se pierden.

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