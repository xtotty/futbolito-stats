import hashlib
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date

from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "futbol.db")
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))

POINTS_GOAL = 2
POINTS_ASSIST = 1

VALID_POSITIONS = {"defensa", "mediocampo", "delantero", "arquero"}


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                pin_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                position TEXT NOT NULL,
                team_id INTEGER REFERENCES teams(id),
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_date TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                team_a TEXT NOT NULL DEFAULT '',
                team_b TEXT NOT NULL DEFAULT '',
                team_a_id INTEGER REFERENCES teams(id),
                team_b_id INTEGER REFERENCES teams(id),
                created_by INTEGER NOT NULL REFERENCES users(id),
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS match_players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                team TEXT NOT NULL CHECK (team IN ('A', 'B')),
                goals INTEGER NOT NULL DEFAULT 0,
                assists INTEGER NOT NULL DEFAULT 0,
                UNIQUE (match_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS mvp_votes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
                voter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                voted_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (match_id, voter_id)
            );
            CREATE TABLE IF NOT EXISTS history_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                goals INTEGER NOT NULL DEFAULT 0,
                assists INTEGER NOT NULL DEFAULT 0,
                mvps INTEGER NOT NULL DEFAULT 0,
                description TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL
            );
            """
        )
        _migrate(db)


def _migrate(db):
    user_cols = {r["name"] for r in db.execute("PRAGMA table_info(users)")}
    if "team_id" not in user_cols:
        db.execute("ALTER TABLE users ADD COLUMN team_id INTEGER REFERENCES teams(id)")
    hist_cols = {r["name"] for r in db.execute("PRAGMA table_info(history_stats)")}
    if "mvps" not in hist_cols:
        db.execute("ALTER TABLE history_stats ADD COLUMN mvps INTEGER NOT NULL DEFAULT 0")
    match_cols = {r["name"] for r in db.execute("PRAGMA table_info(matches)")}
    if "team_a_id" not in match_cols:
        db.execute("ALTER TABLE matches ADD COLUMN team_a_id INTEGER REFERENCES teams(id)")
    if "team_b_id" not in match_cols:
        db.execute("ALTER TABLE matches ADD COLUMN team_b_id INTEGER REFERENCES teams(id)")
    for m in db.execute("SELECT * FROM matches WHERE team_a_id IS NULL").fetchall():
        ta = _team_by_name(db, m["team_a"]) or _create_team(db, m["team_a"], m["created_by"])
        tb = _team_by_name(db, m["team_b"]) or _create_team(db, m["team_b"], m["created_by"])
        db.execute(
            "UPDATE matches SET team_a_id = ?, team_b_id = ? WHERE id = ?",
            (ta["id"], tb["id"], m["id"]),
        )


def _team_by_name(db, name):
    return db.execute(
        "SELECT * FROM teams WHERE name = ? COLLATE NOCASE", (name.strip(),)
    ).fetchone()


def _create_team(db, name, created_by):
    cur = db.execute(
        "INSERT INTO teams (name, created_by, created_at) VALUES (?, ?, ?)",
        (name.strip(), created_by, time.time()),
    )
    return db.execute("SELECT * FROM teams WHERE id = ?", (cur.lastrowid,)).fetchone()


def hash_pin(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 100_000).hex()


def user_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "position": row["position"],
        "team_id": row["team_id"] if "team_id" in row.keys() else None,
    }


def get_current_user(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="No autenticado")
    token = authorization.removeprefix("Bearer ").strip()
    with get_db() as db:
        row = db.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
            (token,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Sesión inválida")
    return dict(row)


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=30)
    pin: str = Field(pattern=r"^\d{4}$")
    position: str


class LoginIn(BaseModel):
    name: str
    pin: str = Field(pattern=r"^\d{4}$")


class TeamIn(BaseModel):
    name: str = Field(min_length=2, max_length=40)


class MyTeamIn(BaseModel):
    team_id: int | None


class MatchIn(BaseModel):
    match_date: str
    description: str = ""
    team_a_id: int
    team_b_id: int


class PlayerIn(BaseModel):
    user_id: int
    team: str
    goals: int = Field(default=0, ge=0, le=99)
    assists: int = Field(default=0, ge=0, le=99)


class VoteIn(BaseModel):
    voted_user_id: int


class HistoryIn(BaseModel):
    user_id: int
    goals: int = Field(default=0, ge=0, le=999)
    assists: int = Field(default=0, ge=0, le=999)
    mvps: int = Field(default=0, ge=0, le=99)
    description: str = ""


app = FastAPI(title="Futbolito Stats")


@app.on_event("startup")
def startup():
    init_db()


def totals_sql(user_col: str = "u.id"):
    return f"""
        SELECT u.id, u.name, u.position, u.team_id, t.name AS team_name,
               COALESCE((SELECT SUM(mp.goals) FROM match_players mp WHERE mp.user_id = {user_col}), 0)
               + COALESCE((SELECT SUM(h.goals) FROM history_stats h WHERE h.user_id = {user_col}), 0) AS goals,
               COALESCE((SELECT SUM(mp.assists) FROM match_players mp WHERE mp.user_id = {user_col}), 0)
               + COALESCE((SELECT SUM(h.assists) FROM history_stats h WHERE h.user_id = {user_col}), 0) AS assists,
               (SELECT COUNT(*) FROM match_players mp WHERE mp.user_id = {user_col}) AS matches_played
        FROM users u
        LEFT JOIN teams t ON t.id = u.team_id
    """


@app.post("/api/register")
def register(data: RegisterIn):
    name = data.name.strip()
    if data.position not in VALID_POSITIONS:
        raise HTTPException(status_code=400, detail="Posición inválida")
    salt = secrets.token_hex(16)
    pin_hash = hash_pin(data.pin, salt)
    try:
        with get_db() as db:
            cur = db.execute(
                "INSERT INTO users (name, pin_hash, salt, position, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, pin_hash, salt, data.position, time.time()),
            )
            user_id = cur.lastrowid
            token = secrets.token_hex(32)
            db.execute(
                "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                (token, user_id, time.time()),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Ese nombre ya existe")
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return {"token": token, "user": user_dict(row)}


@app.post("/api/login")
def login(data: LoginIn):
    name = data.name.strip()
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM users WHERE name = ? COLLATE NOCASE", (name,)
        ).fetchone()
        if row is None or hash_pin(data.pin, row["salt"]) != row["pin_hash"]:
            raise HTTPException(status_code=401, detail="Nombre o PIN incorrectos")
        token = secrets.token_hex(32)
        db.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, row["id"], time.time()),
        )
    return {"token": token, "user": user_dict(row)}


@app.get("/api/me")
def me(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        row = db.execute(
            totals_sql() + " WHERE u.id = ?", (user["id"],)
        ).fetchone()
    points = row["goals"] * POINTS_GOAL + row["assists"] * POINTS_ASSIST
    with get_db() as db:
        mstats = mvp_stats_map(db).get(user["id"], {"mvp_count": 0, "streak": 0, "votes_received": 0})
    return {
        "user": user_dict(row),
        "team_name": row["team_name"],
        "goals": row["goals"],
        "assists": row["assists"],
        "matches_played": row["matches_played"],
        "points": points,
        "mvp_count": mstats["mvp_count"],
        "streak": mstats["streak"],
        "votes_received": mstats["votes_received"],
    }


@app.get("/api/players")
def players(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(totals_sql() + " ORDER BY u.name").fetchall()
    return [dict(r) for r in rows]


@app.get("/api/ranking")
def ranking(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(totals_sql()).fetchall()
    result = []
    for r in rows:
        points = r["goals"] * POINTS_GOAL + r["assists"] * POINTS_ASSIST
        result.append(
            {
                "id": r["id"],
                "name": r["name"],
                "position": r["position"],
                "team_name": r["team_name"],
                "goals": r["goals"],
                "assists": r["assists"],
                "matches_played": r["matches_played"],
                "points": points,
            }
        )
    result.sort(key=lambda p: (-p["points"], -p["goals"], p["name"].lower()))
    for i, p in enumerate(result, start=1):
        p["rank"] = i
    return result


# ---------- Equipos ----------

@app.get("/api/teams")
def list_teams(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(
            """
            SELECT t.id, t.name,
                   (SELECT COUNT(*) FROM users u WHERE u.team_id = t.id) AS member_count
            FROM teams t ORDER BY t.name
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/teams")
def create_team(data: TeamIn, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        if _team_by_name(db, data.name):
            raise HTTPException(status_code=409, detail="Ese equipo ya existe")
        team = _create_team(db, data.name, user["id"])
    return dict(team)


@app.put("/api/me/team")
def set_my_team(data: MyTeamIn, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        if data.team_id is not None:
            team = db.execute(
                "SELECT id FROM teams WHERE id = ?", (data.team_id,)
            ).fetchone()
            if team is None:
                raise HTTPException(status_code=404, detail="Equipo no encontrado")
        db.execute("UPDATE users SET team_id = ? WHERE id = ?", (data.team_id, user["id"]))
        row = db.execute(totals_sql() + " WHERE u.id = ?", (user["id"],)).fetchone()
    return {"user": user_dict(row), "team_name": row["team_name"]}


# ---------- Partidos ----------

@app.post("/api/matches")
def create_match(data: MatchIn, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    try:
        date.fromisoformat(data.match_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Fecha inválida")
    if data.team_a_id == data.team_b_id:
        raise HTTPException(status_code=400, detail="Elige dos equipos diferentes")
    with get_db() as db:
        ta = db.execute("SELECT * FROM teams WHERE id = ?", (data.team_a_id,)).fetchone()
        tb = db.execute("SELECT * FROM teams WHERE id = ?", (data.team_b_id,)).fetchone()
        if ta is None or tb is None:
            raise HTTPException(status_code=404, detail="Equipo no encontrado")
        cur = db.execute(
            """
            INSERT INTO matches (match_date, description, team_a, team_b, team_a_id, team_b_id, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.match_date,
                data.description.strip(),
                ta["name"],
                tb["name"],
                ta["id"],
                tb["id"],
                user["id"],
                time.time(),
            ),
        )
        match_id = cur.lastrowid
    return get_match(match_id, authorization)


def match_names(db, match):
    ta = db.execute("SELECT name FROM teams WHERE id = ?", (match["team_a_id"],)).fetchone() if match["team_a_id"] else None
    tb = db.execute("SELECT name FROM teams WHERE id = ?", (match["team_b_id"],)).fetchone() if match["team_b_id"] else None
    return (ta["name"] if ta else match["team_a"]), (tb["name"] if tb else match["team_b"])


@app.get("/api/matches")
def list_matches(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(
            """
            SELECT m.*,
                   (SELECT COUNT(*) FROM match_players mp WHERE mp.match_id = m.id) AS player_count
            FROM matches m
            ORDER BY m.match_date DESC, m.id DESC
            """
        ).fetchall()
    result = []
    with get_db() as db:
        for m in rows:
            d = dict(m)
            d["team_a_name"], d["team_b_name"] = match_names(db, m)
            result.append(d)
    return result


def match_detail(db: sqlite3.Connection, match_id: int):
    match = db.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if match is None:
        raise HTTPException(status_code=404, detail="Partido no encontrado")
    players = db.execute(
        """
        SELECT mp.user_id, mp.team, mp.goals, mp.assists, u.name, u.position
        FROM match_players mp JOIN users u ON u.id = mp.user_id
        WHERE mp.match_id = ?
        ORDER BY mp.team, u.name
        """,
        (match_id,),
    ).fetchall()
    votes = db.execute(
        """
        SELECT mv.voted_user_id, COUNT(*) AS votes, u.name
        FROM mvp_votes mv JOIN users u ON u.id = mv.voted_user_id
        WHERE mv.match_id = ?
        GROUP BY mv.voted_user_id
        ORDER BY votes DESC
        """,
        (match_id,),
    ).fetchall()
    m = dict(match)
    m["team_a_name"], m["team_b_name"] = match_names(db, match)
    return m, [dict(p) for p in players], [dict(v) for v in votes]


@app.get("/api/matches/{match_id}")
def get_match(match_id: int, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        match, players, votes = match_detail(db, match_id)
        my_vote = db.execute(
            "SELECT voted_user_id FROM mvp_votes WHERE match_id = ? AND voter_id = ?",
            (match_id, user["id"]),
        ).fetchone()
        my_team = db.execute(
            "SELECT team FROM match_players WHERE match_id = ? AND user_id = ?",
            (match_id, user["id"]),
        ).fetchone()
        mvps = compute_mvps(db, match_id)
    return {
        "match": match,
        "players": players,
        "votes": votes,
        "my_vote": my_vote["voted_user_id"] if my_vote else None,
        "my_team": my_team["team"] if my_team else None,
        "mvps": mvps,
    }


@app.put("/api/matches/{match_id}/players")
def upsert_player(match_id: int, data: PlayerIn, authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    if data.team not in ("A", "B"):
        raise HTTPException(status_code=400, detail="Equipo inválido")
    with get_db() as db:
        match = db.execute("SELECT id FROM matches WHERE id = ?", (match_id,)).fetchone()
        if match is None:
            raise HTTPException(status_code=404, detail="Partido no encontrado")
        target = db.execute("SELECT id FROM users WHERE id = ?", (data.user_id,)).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail="Jugador no encontrado")
        db.execute(
            """
            INSERT INTO match_players (match_id, user_id, team, goals, assists)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (match_id, user_id)
            DO UPDATE SET team = excluded.team, goals = excluded.goals, assists = excluded.assists
            """,
            (match_id, data.user_id, data.team, data.goals, data.assists),
        )
        match, players, votes = match_detail(db, match_id)
    return {"match": match, "players": players, "votes": votes}


@app.delete("/api/matches/{match_id}/players/{user_id}")
def remove_player(match_id: int, user_id: int, authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        db.execute(
            "DELETE FROM match_players WHERE match_id = ? AND user_id = ?",
            (match_id, user_id),
        )
        db.execute(
            "DELETE FROM mvp_votes WHERE match_id = ? AND (voter_id = ? OR voted_user_id = ?)",
            (match_id, user_id, user_id),
        )
        match, players, votes = match_detail(db, match_id)
    return {"match": match, "players": players, "votes": votes}


@app.post("/api/matches/{match_id}/vote")
def vote_mvp(match_id: int, data: VoteIn, authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        voter = db.execute(
            "SELECT team FROM match_players WHERE match_id = ? AND user_id = ?",
            (match_id, user["id"]),
        ).fetchone()
        if voter is None:
            raise HTTPException(
                status_code=400, detail="Debes estar anotado en el partido para votar"
            )
        target = db.execute(
            "SELECT team FROM match_players WHERE match_id = ? AND user_id = ?",
            (match_id, data.voted_user_id),
        ).fetchone()
        if target is None:
            raise HTTPException(status_code=400, detail="Ese jugador no está en el partido")
        if target["team"] != voter["team"]:
            raise HTTPException(
                status_code=400, detail="Solo puedes votar por alguien de tu equipo"
            )
        db.execute(
            """
            INSERT INTO mvp_votes (match_id, voter_id, voted_user_id)
            VALUES (?, ?, ?)
            ON CONFLICT (match_id, voter_id)
            DO UPDATE SET voted_user_id = excluded.voted_user_id
            """,
            (match_id, user["id"], data.voted_user_id),
        )
        match, players, votes = match_detail(db, match_id)
        my_vote = db.execute(
            "SELECT voted_user_id FROM mvp_votes WHERE match_id = ? AND voter_id = ?",
            (match_id, user["id"]),
        ).fetchone()
    return {
        "match": match,
        "players": players,
        "votes": votes,
        "my_vote": my_vote["voted_user_id"] if my_vote else None,
    }


# ---------- MVP ----------

def compute_mvps(db: sqlite3.Connection, match_id: int):
    """MVP oficial por equipo: más votos; desempate por goles, asistencias y nombre."""
    rows = db.execute(
        """
        SELECT mp.user_id, mp.team, mp.goals, mp.assists, u.name,
               (SELECT COUNT(*) FROM mvp_votes mv
                WHERE mv.match_id = mp.match_id AND mv.voted_user_id = mp.user_id) AS votes
        FROM match_players mp JOIN users u ON u.id = mp.user_id
        WHERE mp.match_id = ?
        """,
        (match_id,),
    ).fetchall()
    mvps = {}
    for slot in ("A", "B"):
        candidates = [r for r in rows if r["team"] == slot and r["votes"] > 0]
        if not candidates:
            mvps[slot] = None
            continue
        candidates.sort(key=lambda r: (-r["votes"], -r["goals"], -r["assists"], r["name"].lower()))
        mvps[slot] = {"id": candidates[0]["user_id"], "name": candidates[0]["name"]}
    return mvps


def mvp_stats_map(db: sqlite3.Connection):
    """Para cada jugador: veces MVP, racha actual y votos recibidos."""
    users = db.execute("SELECT id FROM users").fetchall()
    stats = {u["id"]: {"mvp_count": 0, "streak": 0, "votes_received": 0} for u in users}
    for r in db.execute(
        "SELECT voted_user_id, COUNT(*) AS c FROM mvp_votes GROUP BY voted_user_id"
    ).fetchall():
        if r["voted_user_id"] in stats:
            stats[r["voted_user_id"]]["votes_received"] = r["c"]
    for r in db.execute(
        "SELECT user_id, COALESCE(SUM(mvps), 0) AS mvps FROM history_stats GROUP BY user_id"
    ).fetchall():
        if r["user_id"] in stats:
            stats[r["user_id"]]["mvp_count"] += r["mvps"]
    matches = db.execute("SELECT id FROM matches ORDER BY match_date, id").fetchall()
    for m in matches:
        mvps = compute_mvps(db, m["id"])
        winners = {v["id"] for v in mvps.values() if v}
        for uid, s in stats.items():
            if uid in winners:
                s["mvp_count"] += 1
                s["streak"] += 1
            else:
                s["streak"] = 0
    return stats


@app.get("/api/mvp-stats")
def mvp_stats(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        stats = mvp_stats_map(db)
        names = {u["id"]: u["name"] for u in db.execute("SELECT id, name FROM users")}
    result = [
        {"user_id": uid, "name": names[uid], **s}
        for uid, s in stats.items()
        if s["mvp_count"] > 0 or s["votes_received"] > 0
    ]
    result.sort(key=lambda x: (-x["mvp_count"], -x["votes_received"], x["name"].lower()))
    return result


@app.get("/api/timeline")
def timeline(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        matches = db.execute("SELECT * FROM matches ORDER BY match_date, id").fetchall()
        out = []
        for m in matches:
            players = db.execute(
                """
                SELECT mp.goals, u.name FROM match_players mp
                JOIN users u ON u.id = mp.user_id WHERE mp.match_id = ?
                """,
                (m["id"],),
            ).fetchall()
            ta = db.execute("SELECT name FROM teams WHERE id = ?", (m["team_a_id"],)).fetchone() if m["team_a_id"] else None
            tb = db.execute("SELECT name FROM teams WHERE id = ?", (m["team_b_id"],)).fetchone() if m["team_b_id"] else None
            top = None
            if players:
                best = sorted(players, key=lambda r: (-r["goals"], r["name"].lower()))[0]
                if best["goals"] > 0:
                    top = {"name": best["name"], "goals": best["goals"]}
            mvps = compute_mvps(db, m["id"])
            out.append(
                {
                    "id": m["id"],
                    "match_date": m["match_date"],
                    "description": m["description"],
                    "team_a_name": ta["name"] if ta else m["team_a"],
                    "team_b_name": tb["name"] if tb else m["team_b"],
                    "player_count": len(players),
                    "top_scorer": top,
                    "mvps": mvps,
                }
            )
    return out


@app.get("/api/me/matches")
def my_matches(authorization: str | None = Header(default=None)):
    user = get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(
            """
            SELECT m.id, m.match_date, m.description, mp.team, mp.goals, mp.assists,
                   ta.name AS team_a_name, tb.name AS team_b_name
            FROM match_players mp
            JOIN matches m ON m.id = mp.match_id
            LEFT JOIN teams ta ON ta.id = m.team_a_id
            LEFT JOIN teams tb ON tb.id = m.team_b_id
            WHERE mp.user_id = ?
            ORDER BY m.match_date DESC, m.id DESC
            """,
            (user["id"],),
        ).fetchall()
        mvps_cache = {}
        out = []
        for r in rows:
            if r["id"] not in mvps_cache:
                mv = compute_mvps(db, r["id"])
                mvps_cache[r["id"]] = {s: (v["id"] if v else None) for s, v in mv.items()}
            d = dict(r)
            d["was_mvp"] = mvps_cache[r["id"]].get(r["team"]) == user["id"]
            out.append(d)
    return out


# ---------- Estadísticas pasadas ----------

@app.get("/api/history")
def list_history(authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        rows = db.execute(
            """
            SELECT h.id, h.user_id, u.name, h.goals, h.assists, h.mvps, h.description
            FROM history_stats h JOIN users u ON u.id = h.user_id
            ORDER BY h.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/history")
def add_history(data: HistoryIn, authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        target = db.execute("SELECT id FROM users WHERE id = ?", (data.user_id,)).fetchone()
        if target is None:
            raise HTTPException(status_code=404, detail="Jugador no encontrado")
        db.execute(
            "INSERT INTO history_stats (user_id, goals, assists, mvps, description, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (data.user_id, data.goals, data.assists, data.mvps, data.description.strip(), time.time()),
        )
    return {"ok": True}


@app.delete("/api/history/{history_id}")
def delete_history(history_id: int, authorization: str | None = Header(default=None)):
    get_current_user(authorization)
    with get_db() as db:
        db.execute("DELETE FROM history_stats WHERE id = ?", (history_id,))
    return {"ok": True}


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)